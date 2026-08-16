from __future__ import annotations

import argparse
from pathlib import Path

from .audit import assert_clean, write_architecture_manifest, write_audit
from .local_archive import execute as archive_execute
from .local_archive import plan as archive_plan
from .local_archive import reconcile_root_devices as archive_reconcile
from .local_archive import restore as archive_restore
from .local_archive import verify as archive_verify


def _json(path: Path):
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ltm")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "verify"):
        command = sub.add_parser(name)
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--offline", action="store_true")
    sub.add_parser("lock")
    command = sub.add_parser("archive-plan")
    command.add_argument("--destination", type=Path, required=True)
    command.add_argument("--min-workspace-mib", type=int, default=100)
    command = sub.add_parser("archive-execute")
    command.add_argument("--plan", type=Path, required=True)
    command = sub.add_parser("archive-verify")
    command.add_argument("--archive", type=Path, required=True)
    command = sub.add_parser("archive-reconcile")
    command.add_argument("--archive", type=Path, required=True)
    command = sub.add_parser("archive-restore")
    command.add_argument("--archive", type=Path, required=True)
    command.add_argument("--item", required=True)
    command = sub.add_parser("compiler-generate")
    command.add_argument("--output", type=Path, required=True)
    command.add_argument("--examples-per-relation", type=int, default=32)
    command.add_argument("--seed", type=int, default=9300)
    command = sub.add_parser("compiler-bootstrap")
    command.add_argument("--encoder-model", type=Path, required=True)
    command.add_argument("--model-manifest-sha256", default="from-model")
    command.add_argument("--output", type=Path, required=True)
    command = sub.add_parser("compiler-root")
    command.add_argument("--root", type=Path, required=True)
    command.add_argument("--checkpoint", type=Path, required=True)
    command.add_argument("--output", type=Path, required=True)
    command = sub.add_parser("compiler-train")
    command.add_argument("--dataset", type=Path, required=True)
    command.add_argument("--root", type=Path, required=True)
    command.add_argument("--encoder-model", type=Path, required=True)
    command.add_argument("--checkpoint", type=Path, required=True)
    command.add_argument("--model-manifest-sha256", default="from-model")
    command.add_argument("--output", type=Path, required=True)
    command.add_argument("--epochs", type=int, default=3)
    command.add_argument("--learning-rate", type=float, default=3e-4)
    command.add_argument("--device", default="cpu")
    args = parser.parse_args(argv)
    if args.command == "lock":
        write_architecture_manifest(Path.cwd())
        return 0
    if args.command == "archive-plan":
        target = archive_plan(Path.cwd(), args.destination, args.min_workspace_mib)
        print(target)
        return 0
    if args.command == "archive-execute":
        print(archive_execute(Path.cwd(), args.plan))
        return 0
    if args.command == "archive-verify":
        print(archive_verify(Path.cwd(), args.archive))
        return 0
    if args.command == "archive-reconcile":
        print(archive_reconcile(Path.cwd(), args.archive))
        return 0
    if args.command == "archive-restore":
        print(archive_restore(Path.cwd(), args.archive, args.item))
        return 0
    if args.command == "compiler-generate":
        from .compiler.training import generate_synthetic

        print(generate_synthetic(args.output, examples_per_relation=args.examples_per_relation, seed=args.seed))
        return 0
    if args.command == "compiler-bootstrap":
        import torch

        from .compiler.model import MiniLMEncoder, RootAttentionModel

        torch.manual_seed(9300)
        encoder = MiniLMEncoder(args.encoder_model, args.model_manifest_sha256)
        model = RootAttentionModel(encoder.dimension)
        print(model.export(args.output, encoder.model_manifest_sha256, {"bootstrap": True, "seed": 9300}))
        return 0
    if args.command == "compiler-root":
        from .compiler.root import compile_root

        result = compile_root(_json(args.root), args.checkpoint, destination=args.output)
        print(result.root_sha256)
        return 0
    if args.command == "compiler-train":
        from .compiler.root import compile_root
        from .compiler.training import train

        root = compile_root(_json(args.root), args.checkpoint)
        print(train(dataset=args.dataset, root_program=root, encoder_model=args.encoder_model, model_manifest_sha256=args.model_manifest_sha256, output=args.output, epochs=args.epochs, learning_rate=args.learning_rate, device=args.device))
        return 0
    result = write_audit(Path.cwd(), args.workspace)
    assert_clean(result)
    return 0
