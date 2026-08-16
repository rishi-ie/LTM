"""Canonical JSON command line and terminal chat for Parasite v1."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shlex
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, TextIO

from .contracts import QueryRequest, SourceEnvelope, canonical
from .runtime import ParasiteRuntime

EXIT_OK = 0
EXIT_ABSTAIN = 2
EXIT_USAGE = 64
EXIT_INTEGRITY = 65
EXIT_UNAVAILABLE = 69
PACKAGE_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = PACKAGE_ROOT.parent
DEFAULT_WORKSPACE = REPOSITORY_ROOT / "workspaces/parasite-v1-r19"
BOOTSTRAP_ROOT = PACKAGE_ROOT / "config/root-v19.json"
BOOTSTRAP_REASONING_POLICY = PACKAGE_ROOT / "config/reasoning-policy-v1.txt"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="parasite-v1")
    parser.add_argument("--workspace", required=True, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)

    initialize = commands.add_parser("init")
    initialize.add_argument("--root", required=True, type=Path)
    initialize.add_argument("--primary", type=Path)

    ingest = commands.add_parser("ingest")
    ingest.add_argument("--tier", required=True, choices=("primary", "weight", "secondary"))
    ingest.add_argument(
        "--kind", choices=("factual", "behavioral-policy", "reasoning-policy"),
        default="factual",
    )
    ingest.add_argument("--source-id", required=True)
    ingest.add_argument("--file", required=True, type=Path)
    ingest.add_argument("--session")
    ingest.add_argument("--scope", default="global")
    ingest.add_argument("--document-anchor")
    ingest.add_argument("--idempotency-key")
    ingest.add_argument("--format", choices=("auto", "text", "field-ndjson"), default="auto")
    ingest.add_argument("--compiler", choices=("none", "minimax"), default="none")
    ingest.add_argument("--strict-language", action="store_true")
    ingest.add_argument("--compiler-report", type=Path)

    ask = commands.add_parser("ask")
    ask.add_argument("--session", required=True)
    ask.add_argument("--request-id", required=True)
    ask_input = ask.add_mutually_exclusive_group(required=True)
    ask_input.add_argument("--text")
    ask_input.add_argument("--request-file", type=Path)
    ask.add_argument("--compiler", choices=("none", "minimax"), default="none")

    chat = commands.add_parser("chat")
    chat.add_argument("--session", required=True)
    chat.add_argument("--compiler", choices=("none", "minimax"), default="none")

    panel = commands.add_parser("panel")
    panel.add_argument("--session", default="main")
    panel.add_argument("--port", type=int, default=8765)

    checkpoint = commands.add_parser("checkpoint")
    checkpoint_commands = checkpoint.add_subparsers(dest="checkpoint_command", required=True)
    checkpoint_export = checkpoint_commands.add_parser("export")
    checkpoint_export.add_argument("output", type=Path)

    inspect = commands.add_parser("inspect")
    inspect.add_argument("--session")

    verify = commands.add_parser("verify")
    verify.add_argument("--generation")

    replay = commands.add_parser("replay")
    replay.add_argument("--result", required=True)
    replay.add_argument("--offline", action="store_true")

    certificate = commands.add_parser("certificate")
    certificate.add_argument("--result", required=True)

    commands.add_parser("qualify-bea")
    language_qualify = commands.add_parser("qualify-bea-language")
    language_qualify.add_argument("--authorize-cost", action="store_true")
    language_qualify.add_argument(
        "--panel", choices=("frozen", "python-document"), default="frozen",
    )
    language_qualify.add_argument("--repeats", type=int, default=3)
    language_qualify.add_argument("--artifact-dir", type=Path)

    retract = commands.add_parser("retract")
    retract.add_argument("--source-id", required=True)
    retract.add_argument("--idempotency-key", required=True)

    clear = commands.add_parser("clear-session")
    clear.add_argument("--session", required=True)
    clear.add_argument("--idempotency-key", required=True)
    return parser


def _write(value: Any, output: TextIO | None = None) -> None:
    if output is None:
        output = sys.stdout
    output.write(canonical(value) + "\n")
    output.flush()


def _failure_code(exc: BaseException) -> str:
    match = re.search(r"\b[A-Z][A-Z0-9_]{2,}\b", str(exc))
    return match.group(0) if match else type(exc).__name__.upper()


def _social_response(text: str) -> str | None:
    normalized = " ".join(text.lower().strip().rstrip("!?.").split())
    if normalized in {"hi", "hello", "hey", "good morning", "good evening"}:
        return "Hello. What would you like to reason about?"
    if normalized in {"thanks", "thank you", "thank you very much", "thx"}:
        return "You're welcome."
    if normalized in {"who are you", "what are you", "what is your name"}:
        return "I'm Parasite v1, a grounded reasoning runtime."
    if normalized in {"what can you do", "what do you do", "help"}:
        return (
            "I answer from explicitly ingested evidence, independently verify the selected "
            "field state, and abstain when support is insufficient. Use /help for commands."
        )
    return None


def _bootstrap(workspace: Path) -> None:
    """Create a missing default workspace, publishing only after verification."""
    if workspace.exists():
        legacy_ready = (workspace / "catalog.sqlite3").is_file() and any(
            (workspace / "roots").glob("*.json")
        )
        bea_ready = (workspace / "bea" / "root.json").is_file() and (
            workspace / "bea" / "active.json"
        ).is_file()
        if not legacy_ready and not bea_ready:
            raise ValueError("WORKSPACE_PARTIAL_INITIALIZATION")
        return
    workspace.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{workspace.name}.", dir=workspace.parent))
    try:
        runtime = ParasiteRuntime.open(temporary)
        try:
            runtime.init(BOOTSTRAP_ROOT)
            if not runtime.verify()["verified"]:
                raise ValueError("BOOTSTRAP_VERIFICATION_FAILED")
        finally:
            runtime.close()
        os.replace(temporary, workspace)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def _source(runtime: ParasiteRuntime, args: argparse.Namespace) -> SourceEnvelope:
    if runtime.root is None:
        raise ValueError("ROOT_NOT_INITIALIZED")
    if args.tier == "secondary" and not args.session:
        raise ValueError("SECONDARY_SESSION_REQUIRED")
    if args.tier != "secondary" and args.session:
        raise ValueError("PERSISTENT_SESSION_FORBIDDEN")
    if args.kind == "behavioral-policy" and args.tier != "primary":
        raise ValueError("POLICY_SOURCE_PRIMARY_REQUIRED")
    payload = args.file.read_bytes()
    selected_format = args.format
    if selected_format == "auto":
        selected_format = (
            "text" if getattr(args, "compiler", "none") == "minimax" else
            "field-ndjson" if runtime.root.revision == "parasite-root/bea-19" else "text"
        )
    media_type = ("application/x-parasite-field-ndjson"
                  if selected_format == "field-ndjson" else "text/plain; charset=utf-8")
    return SourceEnvelope(
        tenant_id=runtime.root.tenant_id, reality_id=runtime.root.reality_id,
        source_id=args.source_id, tier=args.tier, source_bytes=payload,
        source_sha256=hashlib.sha256(payload).hexdigest(),
        media_type=media_type, authority=runtime.root.prior(args.tier), scope_id=args.scope,
        session_id=args.session, kind=args.kind.replace("behavioral-policy", "behavioral_policy"),
        document_anchor_text=args.document_anchor,
    )


def _ask(
    runtime: ParasiteRuntime, *, session: str, request_id: str, text: str
) -> tuple[Any, int]:
    if runtime.root is None:
        raise ValueError("ROOT_NOT_INITIALIZED")
    answer = runtime.ask(QueryRequest(
        runtime.root.tenant_id, runtime.root.reality_id, session, request_id, text,
    ))
    code = EXIT_ABSTAIN if answer.canonical.disposition in {
        "abstain", "clarification_required",
    } else EXIT_OK
    return answer, code


def _chat_command(
    runtime: ParasiteRuntime, session: str, parts: list[str], output: TextIO,
    diagnostics: TextIO,
) -> bool:
    command = parts[0]
    if command == "/exit":
        return True
    if command == "/help":
        diagnostics.write(
            "/inspect /verify /field /evidence /source ID /ingest TIER ID FILE "
            "/ingest-policy ID FILE "
            "/retract ID /clear /exit\n"
        )
    elif command == "/inspect":
        _write(runtime.inspect(session), output)
    elif command == "/verify":
        _write(runtime.verify(), output)
    elif command == "/field":
        if runtime.root.revision == "parasite-root/bea-19":
            _write(runtime.inspect(session), output)
        else:
            generation, rows = runtime.store.pin(session)
            _write({
                "generation_sha256": generation,
                "mumbranes": tuple(item.mumbrane_id for item in rows),
                "reasoning_policy_mumbranes": tuple(
                    item.mumbrane_id for item in runtime.store.reasoning_policy_mumbranes(generation)
                ),
            }, output)
    elif command == "/evidence":
        _write(runtime.evidence(session), output)
    elif command == "/source" and len(parts) == 2:
        _write(runtime.source(parts[1]), output)
    elif command == "/ingest" and len(parts) == 4:
        if runtime.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        tier, source_id, filename = parts[1:]
        if tier not in {"primary", "weight", "secondary"}:
            raise ValueError("TIER_INVALID")
        payload = Path(filename).read_bytes()
        envelope = SourceEnvelope(
            runtime.root.tenant_id, runtime.root.reality_id, source_id, tier,
            payload, hashlib.sha256(payload).hexdigest(),
            media_type=(
                "text/plain; charset=utf-8"
                if runtime.root.revision == "parasite-root/bea-19"
                and runtime._bea is not None and runtime._bea.document_bridge is not None
                else "application/x-parasite-field-ndjson"
                if runtime.root.revision == "parasite-root/bea-19"
                else "text/plain; charset=utf-8"
            ),
            authority=runtime.root.prior(tier),
            session_id=session if tier == "secondary" else None,
        )
        _write(runtime.ingest(
            envelope, idempotency_key=f"chat-ingest:{source_id}:{envelope.source_sha256}",
        ), output)
    elif command == "/ingest-policy" and len(parts) == 3:
        if runtime.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        source_id, filename = parts[1:]
        payload = Path(filename).read_bytes()
        envelope = SourceEnvelope(
            runtime.root.tenant_id, runtime.root.reality_id, source_id, "primary",
            payload, hashlib.sha256(payload).hexdigest(),
            authority=runtime.root.prior("primary"), kind="reasoning_policy",
        )
        _write(runtime.ingest(
            envelope, idempotency_key=f"chat-policy:{source_id}:{envelope.source_sha256}",
        ), output)
    elif command == "/retract" and len(parts) == 2:
        _write(runtime.retract(
            parts[1], idempotency_key=f"chat-retract:{parts[1]}:{uuid.uuid4().hex}",
        ), output)
    elif command == "/clear":
        _write(runtime.clear_session(
            session, idempotency_key=f"chat-clear:{session}:{uuid.uuid4().hex}",
        ), output)
    else:
        diagnostics.write("Invalid chat command. Use /help.\n")
    diagnostics.flush()
    return False


def chat(
    runtime: ParasiteRuntime,
    session: str,
    *,
    input_fn: Any = input,
    output: TextIO = sys.stdout,
    diagnostics: TextIO = sys.stderr,
) -> int:
    """Run an inspectable terminal conversation without granting transcript authority."""
    revision = runtime.root.revision if runtime.root is not None else "uninitialized"
    diagnostics.write(f"Parasite v1 — {revision}. Use /help for commands.\n")
    diagnostics.flush()
    counter = 0
    while True:
        try:
            line = input_fn("you> ").strip()
        except EOFError:
            return EXIT_OK
        if not line:
            continue
        if not line.startswith("/"):
            social = _social_response(line)
            if social is not None:
                output.write(f"Parasite> {social}\n")
                output.flush()
                continue
            counter += 1
            try:
                answer, _ = _ask(
                    runtime, session=session,
                    request_id=f"chat:{session}:{counter}:{uuid.uuid4().hex[:12]}", text=line,
                )
                output.write(f"Parasite> {answer.response.response_text}\n")
                output.flush()
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                output.write(
                    f"Parasite> I couldn't complete that turn. [{_failure_code(exc)}]\n"
                )
                output.flush()
            continue
        try:
            if _chat_command(runtime, session, shlex.split(line), output, diagnostics):
                return EXIT_OK
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            output.write(f"Parasite> Command failed. [{_failure_code(exc)}]\n")
            output.flush()


def _execute(args: argparse.Namespace) -> int:
    if args.command == "qualify-bea":
        from .bea.qualify import run

        value = run()
        _write(value)
        return EXIT_OK if value["status"] == "passed" else EXIT_INTEGRITY
    if args.command == "qualify-bea-language":
        from .bea.language_qualify import run

        value = run(
            authorize_cost=args.authorize_cost,
            panel=args.panel,
            repeats=args.repeats,
            artifact_dir=args.artifact_dir,
        )
        _write(value)
        return EXIT_OK if value["status"] in {"passed", "not_run"} else EXIT_INTEGRITY
    if args.command == "checkpoint":
        from .checkpoint import export_checkpoint

        _write(export_checkpoint(args.workspace, args.output))
        return EXIT_OK
    if args.command == "panel":
        from .panel import serve

        serve(args.workspace, args.session, args.port)
        return EXIT_OK
    if args.command == "chat":
        _bootstrap(args.workspace)
    bridge = None
    if getattr(args, "compiler", "none") == "minimax":
        from .bea.language import MiniMaxBEACompilerBridge
        from .environment import load_local_environment

        load_local_environment()
        bridge = MiniMaxBEACompilerBridge(args.workspace)
    runtime = (
        ParasiteRuntime.open(args.workspace)
        if bridge is None
        else ParasiteRuntime.open(
            args.workspace, document_bridge=bridge, request_bridge=bridge,
        )
    )
    try:
        if args.command == "init":
            _write(runtime.init(args.root, args.primary))
        elif args.command == "ingest":
            source = _source(runtime, args)
            key = args.idempotency_key or f"ingest:{source.source_id}:{source.source_sha256}"
            _write(runtime.ingest(
                source, idempotency_key=key, strict_language=args.strict_language,
            ))
            if args.compiler_report is not None:
                args.compiler_report.write_text(
                    canonical(runtime.compilation_report(source.source_id)) + "\n", encoding="utf-8"
                )
        elif args.command == "ask":
            if args.request_file is not None:
                program = runtime.prepare_request(
                    args.request_file, request_id=args.request_id, session_id=args.session,
                )
                answer = runtime.ask_program(program)
                code = EXIT_ABSTAIN if answer.canonical.disposition not in {"answer", "tension", "alternatives"} else EXIT_OK
            else:
                answer, code = _ask(
                    runtime, session=args.session, request_id=args.request_id, text=args.text,
                )
            _write(answer)
            for item in answer.response.diagnostics:
                print(item, file=sys.stderr)
            return code
        elif args.command == "chat":
            return chat(runtime, args.session)
        elif args.command == "inspect":
            _write(runtime.inspect(args.session))
        elif args.command == "verify":
            value = runtime.verify(args.generation)
            _write(value)
            return EXIT_OK if value["verified"] else EXIT_INTEGRITY
        elif args.command == "replay":
            _write(runtime.replay(args.result))
        elif args.command == "certificate":
            _write(runtime.certificate(args.result))
        elif args.command == "retract":
            _write(runtime.retract(args.source_id, idempotency_key=args.idempotency_key))
        elif args.command == "clear-session":
            _write(runtime.clear_session(
                args.session, idempotency_key=args.idempotency_key,
            ))
        return EXIT_OK
    finally:
        runtime.close()


def main(argv: list[str] | None = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if not effective_argv:
        effective_argv = [
            "--workspace", str(Path.cwd() / DEFAULT_WORKSPACE), "chat", "--session", "main",
        ]
    elif effective_argv[0] in {"panel", "checkpoint", "qualify-bea", "qualify-bea-language"}:
        effective_argv = ["--workspace", str(DEFAULT_WORKSPACE), *effective_argv]
    parser = _parser()
    try:
        try:
            args = parser.parse_args(effective_argv)
        except SystemExit as exc:
            return EXIT_OK if exc.code == 0 else EXIT_USAGE
        return _execute(args)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        code = str(exc)
        print(code, file=sys.stderr)
        if code in {"SEALED_ARTIFACT_MISSING", "REPLAY_HASH_MISMATCH",
                    "GENERATION_HASH_MISMATCH", "ROOT_HASH_MISMATCH",
                    "CHECKPOINT_SOURCE_INVALID", "CHECKPOINT_VERIFICATION_FAILED",
                    "CHECKPOINT_REPLAY_FAILED", "CHECKPOINT_MANIFEST_CORRUPT"}:
            return EXIT_INTEGRITY
        if code in {"COMPILER_UNAVAILABLE", "DECODER_UNAVAILABLE"}:
            return EXIT_UNAVAILABLE
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
