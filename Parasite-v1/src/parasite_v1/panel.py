"""Dependency-free, loopback-only runtime control panel."""

from __future__ import annotations

import errno
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .contracts import RootProgram, canonical, plain
from .field import FieldStore, LoadedMumbrane
from .observations import snapshot as observation_snapshot

PANEL_REVISION = "parasite-panel/1"
MAX_PAGE = 500


def _compiler_revision(root: RootProgram) -> str:
    return "segment-semantic-v11" if root.revision.endswith("-13") else "historical"


def _mumbrane(item: LoadedMumbrane, sidecar_sha256: str) -> dict[str, Any]:
    return {
        "kind": "factual",
        "mumbrane_id": item.mumbrane_id,
        "source_id": item.source_id,
        "tier": item.tier,
        "session_id": item.session_id,
        "segment": plain(item.segment),
        "inbound_texts": item.inbound_identity_texts,
        "outbound_texts": item.outbound_identity_texts,
        "inbound_keys": item.inbound_identity_keys,
        "outbound_keys": item.outbound_identity_keys,
        "relation_families": item.relation_families,
        "polarity": item.polarity,
        "modality": item.modality,
        "quotation": item.quotation,
        "ambiguity": item.ambiguity,
        "authority": item.authority,
        "confidence": item.confidence,
        "directional_evidence_eligible": item.directional_evidence_eligible,
        "vector_dimensions": {
            "content": int(item.content.size),
            "inbound": tuple(item.inbound.shape),
            "outbound": tuple(item.outbound.shape),
            "context": tuple(item.context.shape),
        },
        "vector_sidecar_sha256": sidecar_sha256,
        "notes": item.notes,
    }


class PanelData:
    def __init__(self, workspace: Path, session_id: str):
        self.workspace = workspace.resolve()
        self.session_id = session_id
        self.store = FieldStore(self.workspace)
        root_sha256 = self.store.root_sha256
        if root_sha256 is None:
            raise ValueError("PANEL_WORKSPACE_INVALID")
        self.root = RootProgram.load(self.workspace / "roots" / f"{root_sha256}.json")
        self._field_generation: str | None = None
        self._field_rows: tuple[dict[str, Any], ...] = ()
        self._verified_generation: str | None = None
        self._verified = False

    def close(self) -> None:
        self.store.close()

    def _field(self) -> tuple[str, tuple[dict[str, Any], ...]]:
        generation = self.store.active_generation
        if generation is None:
            raise ValueError("PANEL_WORKSPACE_INVALID")
        if generation != self._field_generation:
            pinned, rows = self.store.pin(self.session_id)
            sidecars = {
                str(row["source_id"]): str(row["sidecar_sha256"])
                for row in self.store.connection.execute(
                    "SELECT source_id,sidecar_sha256 FROM sources WHERE active=1"
                )
            }
            factual = tuple(_mumbrane(item, sidecars.get(item.source_id, "")) for item in rows)
            policies = tuple({
                "kind": "policy",
                "mumbrane_id": item.mumbrane_id,
                "source_id": item.source_id,
                "tier": "primary",
                "session_id": None,
                "segment": plain(item.span),
                "inbound_texts": (item.intent, item.condition),
                "outbound_texts": (item.action,),
                "inbound_keys": (f"policy:{item.intent}", f"condition:{item.condition}"),
                "outbound_keys": (f"action:{item.action}",),
                "relation_families": ("policy",),
                "polarity": "positive",
                "modality": item.phase,
                "quotation": False,
                "ambiguity": "none",
                "authority": 1.0,
                "confidence": 1.0,
                "directional_evidence_eligible": False,
                "vector_dimensions": {},
                "vector_sidecar_sha256": "",
                "notes": (),
            } for item in self.store.policy_mumbranes(pinned))
            self._field_generation, self._field_rows = pinned, (*factual, *policies)
        return generation, self._field_rows

    def status(self) -> dict[str, Any]:
        generation, rows = self._field()
        if generation != self._verified_generation:
            self._verified = bool(self.store.verify()["verified"])
            self._verified_generation = generation
        source_counts = {
            str(row["tier"]): int(row["count"])
            for row in self.store.connection.execute(
                "SELECT tier,COUNT(*) AS count FROM sources WHERE active=1 GROUP BY tier"
            )
        }
        return {
            "revision": PANEL_REVISION,
            "root_revision": self.root.revision,
            "root_sha256": self.root.sha256,
            "compiler_revision": _compiler_revision(self.root),
            "model": self.root.model,
            "generation_sha256": generation,
            "session_id": self.session_id,
            "verified": self._verified,
            "source_counts": source_counts,
            "mumbrane_count": sum(item["kind"] == "factual" for item in rows),
            "policy_mumbrane_count": sum(item["kind"] == "policy" for item in rows),
        }

    def requests(self, limit: int = 100) -> dict[str, Any]:
        rows = self.store.connection.execute(
            """SELECT turn_id,prompt_text,status,result_sha256,response_json FROM turns
               WHERE session_id=? ORDER BY rowid DESC LIMIT ?""",
            (self.session_id, min(max(limit, 1), 500)),
        ).fetchall()
        values = []
        for row in rows:
            observed = observation_snapshot(self.workspace, str(row["turn_id"]))
            disposition = None
            if row["response_json"]:
                try:
                    disposition = json.loads(row["response_json"])["canonical"]["disposition"]
                except (KeyError, TypeError, json.JSONDecodeError):
                    disposition = "corrupt"
            values.append({
                "request_id": row["turn_id"],
                "prompt": row["prompt_text"],
                "status": row["status"],
                "current_stage": observed["current_stage"] or row["status"],
                "result_sha256": row["result_sha256"],
                "disposition": disposition,
            })
        return {"requests": tuple(values)}

    def request(self, request_id: str) -> dict[str, Any]:
        row = self.store.connection.execute(
            """SELECT turn_id,prompt_text,status,result_sha256,response_json FROM turns
               WHERE turn_id=? AND session_id=?""", (request_id, self.session_id),
        ).fetchone()
        if row is None:
            raise KeyError("REQUEST_NOT_FOUND")
        answer = None
        if row["response_json"]:
            try:
                value = json.loads(row["response_json"])
            except json.JSONDecodeError as exc:
                raise ValueError("TURN_RESPONSE_CORRUPT") from exc
            answer = {
                "canonical": value.get("canonical"),
                "response": value.get("response"),
                "trace": value.get("trace", ()),
            }
        return {
            "request_id": row["turn_id"], "prompt": row["prompt_text"],
            "status": row["status"], "result_sha256": row["result_sha256"],
            "observation": observation_snapshot(self.workspace, request_id),
            "answer": answer,
        }

    def field(self, query: dict[str, list[str]]) -> dict[str, Any]:
        generation, rows = self._field()
        search = query.get("search", [""])[0].casefold()
        tier = query.get("tier", [""])[0]
        relation = query.get("relation", [""])[0]
        request_id = query.get("request_id", [""])[0]
        state_filter = query.get("state", [""])[0]
        try:
            offset = max(0, int(query.get("offset", ["0"])[0]))
            limit = min(MAX_PAGE, max(1, int(query.get("limit", ["100"])[0])))
            phase = max(0, int(query.get("phase", ["0"])[0]))
        except ValueError as exc:
            raise ValueError("PANEL_QUERY_INVALID") from exc
        active: set[str] = set()
        selected: set[str] = set()
        activations: dict[str, float] = {}
        if request_id:
            current = observation_snapshot(self.workspace, request_id)["snapshot"]
            active = set(current.get("active_mumbrane_ids", ()))
            selected = set(current.get("selected_mumbrane_ids", ()))
            optimizer = current.get("optimizer", {})
            matrix = optimizer.get("phase_activations", ()) if isinstance(optimizer, dict) else ()
            ids = current.get("problem_mumbrane_ids", ())
            if matrix:
                values = matrix[min(phase, len(matrix) - 1)]
                activations = dict(zip(ids, values, strict=False))
        filtered = []
        for item in rows:
            identifier = item["mumbrane_id"]
            state = "policy" if item["kind"] == "policy" else (
                "selected" if identifier in selected else "active" if identifier in active else "field"
            )
            value = {**item, "state": state, "activation": float(activations.get(identifier, 0.0))}
            searchable = canonical((item["source_id"], item["inbound_texts"], item["outbound_texts"], item["relation_families"]))
            if search and search not in searchable.casefold():
                continue
            if tier and item["tier"] != tier:
                continue
            if relation and relation not in item["relation_families"]:
                continue
            if state_filter and state != state_filter:
                continue
            filtered.append(value)
        return {
            "generation_sha256": generation, "total": len(filtered),
            "offset": offset, "limit": limit, "mumbranes": tuple(filtered[offset:offset + limit]),
        }

    def source(self, source_id: str) -> dict[str, Any]:
        row = self.store.connection.execute(
            "SELECT * FROM sources WHERE source_id=?", (source_id,),
        ).fetchone()
        if row is None:
            raise KeyError("SOURCE_NOT_FOUND")
        manifest = json.loads(self.store._artifact_path(row["manifest_path"]).read_text(encoding="utf-8"))
        audit_path = self.workspace / "compiler-cache" / "audits" / f"{manifest['evidence_sha256']}.json"
        diagnostics: tuple[str, ...] = ()
        if audit_path.is_file():
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
            diagnostics = tuple(str(item) for item in audit.get("diagnostics", ()) if isinstance(item, str))
        return {
            "source": self.store.source(source_id),
            "text": self.store._artifact_path(row["source_path"]).read_text(encoding="utf-8"),
            "disposition": manifest.get("disposition"),
            "compiler_evidence_sha256": manifest.get("evidence_sha256"),
            "diagnostics": diagnostics,
            "mumbranes": tuple({
                key: item.get(key) for key in (
                    "mumbrane_id", "segment", "inbound_spans", "outbound_spans",
                    "inbound_identity_keys", "outbound_identity_keys", "relation_families",
                    "polarity", "modality", "confidence", "notes",
                )
            } for item in manifest.get("mumbranes", ())),
        }


PANEL_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Parasite v1 Control Panel</title><style>
:root{color-scheme:dark;--bg:#080b12;--panel:#111724;--line:#263248;--muted:#8fa0b8;--text:#eef4ff;--blue:#45a3ff;--green:#36d399;--red:#fb7185;--orange:#fbbf24}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 15% 0,#14213b 0,var(--bg) 38%);color:var(--text);font:14px ui-monospace,SFMono-Regular,Menlo,monospace}header{padding:20px 24px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:16px;align-items:center}h1,h2{margin:0}h1{font-size:20px}h2{font-size:14px;margin-bottom:12px;color:#cfe1ff}.sub,.muted{color:var(--muted)}.ok{color:var(--green)}.bad{color:var(--red)}main{display:grid;grid-template-columns:280px 1fr 360px;gap:12px;padding:12px;height:calc(100vh - 82px)}section{background:color-mix(in srgb,var(--panel) 92%,transparent);border:1px solid var(--line);border-radius:12px;padding:14px;overflow:auto}.requests button{width:100%;text-align:left;margin:0 0 8px;padding:10px;background:#0b111d;color:var(--text);border:1px solid var(--line);border-radius:8px;cursor:pointer}.requests button:hover,.requests button.active{border-color:var(--blue)}.stage{padding:5px 8px;margin:4px 0;border-left:3px solid var(--line);color:var(--muted)}.stage.done{border-color:var(--green);color:var(--text)}.toolbar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}input,select{background:#090e18;color:var(--text);border:1px solid var(--line);border-radius:6px;padding:7px}svg{width:100%;height:360px;background:#090e18;border:1px solid var(--line);border-radius:8px}table{width:100%;border-collapse:collapse;margin-top:10px;font-size:12px}th,td{padding:8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}tr{cursor:pointer}tr:hover{background:#172034}.pill{display:inline-block;padding:2px 7px;border-radius:20px;background:#202b3e;margin:2px}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:12px}.metric{background:#0b111d;border:1px solid var(--line);padding:10px;border-radius:8px}.metric b{display:block;font-size:17px;margin-top:4px}pre{white-space:pre-wrap;word-break:break-word;font-size:11px;color:#c8d7ed}.legend{display:flex;gap:12px;margin:8px 0;color:var(--muted);font-size:11px}.dot{width:9px;height:9px;border-radius:50%;display:inline-block;margin-right:4px}@media(max-width:1050px){main{grid-template-columns:240px 1fr}.details{grid-column:1/-1}header{align-items:flex-start;flex-direction:column}}@media(max-width:700px){main{display:block;height:auto}section{margin-bottom:12px}.metrics{grid-template-columns:repeat(2,1fr)}}
</style></head><body><header><div><h1>Parasite v1 · Runtime Field</h1><div class="sub" id="identity">loading…</div></div><div id="integrity"></div></header><main>
<section><h2>Requests</h2><div class="requests" id="requests"></div><h2>Pipeline</h2><div id="timeline"></div></section>
<section><div class="metrics" id="metrics"></div><div class="toolbar"><input id="search" placeholder="filter field"><select id="state"><option value="">all states</option><option>selected</option><option>active</option><option>field</option><option>policy</option></select><label>phase <select id="phase"><option>0</option><option>1</option><option>2</option><option>3</option></select></label></div><div class="legend"><span><i class="dot" style="background:#64748b"></i>field</span><span><i class="dot" style="background:#45a3ff"></i>active</span><span><i class="dot" style="background:#36d399"></i>verified</span><span><i class="dot" style="background:#fbbf24"></i>policy</span></div><svg id="graph" viewBox="0 0 900 360" role="img" aria-label="Mumbrane identity graph"></svg><table><thead><tr><th>state</th><th>source</th><th>relation</th><th>from → to</th><th>activation</th></tr></thead><tbody id="field"></tbody></table></section>
<section class="details"><h2>Request details</h2><pre id="requestDetail">Select a request.</pre><h2>Source/compiler details</h2><pre id="sourceDetail">Select a Mumbrane.</pre></section></main><script>
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));let current='',generation='';
async function get(path){const r=await fetch(path,{cache:'no-store'});const v=await r.json();if(!r.ok)throw Error(v.error||'PANEL_REQUEST_FAILED');return v}
async function status(){const s=await get('/api/status');generation=s.generation_sha256;document.querySelector('#identity').textContent=`${s.root_revision} · ${s.compiler_revision} · session ${s.session_id}`;document.querySelector('#integrity').innerHTML=`<span class="${s.verified?'ok':'bad'}">${s.verified?'verified':'integrity failure'}</span>`;document.querySelector('#metrics').innerHTML=[['generation',s.generation_sha256.slice(0,10)],['sources',Object.values(s.source_counts).reduce((a,b)=>a+b,0)],['Mumbranes',s.mumbrane_count],['policies',s.policy_mumbrane_count]].map(x=>`<div class="metric"><span class="muted">${x[0]}</span><b>${x[1]}</b></div>`).join('')}
async function requests(){const v=await get('/api/requests');document.querySelector('#requests').innerHTML=v.requests.map(r=>`<button class="${r.request_id===current?'active':''}" data-id="${esc(r.request_id)}"><b>${esc(r.current_stage)}</b><br><span class="muted">${esc(r.prompt)}</span></button>`).join('')||'<span class="muted">No requests yet.</span>';document.querySelectorAll('#requests button').forEach(b=>b.onclick=()=>selectRequest(b.dataset.id));if(!current&&v.requests.length)selectRequest(v.requests[0].request_id)}
async function selectRequest(id){current=id;const v=await get('/api/requests/'+encodeURIComponent(id));document.querySelector('#requestDetail').textContent=JSON.stringify(v,null,2);const stages=v.observation.timeline||[];document.querySelector('#timeline').innerHTML=stages.map(s=>`<div class="stage done">${esc(s)}</div>`).join('')||`<div class="stage">${esc(v.status)}</div>`;await field();await requests()}
function graph(rows){const svg=document.querySelector('#graph'),nodes=[...new Set(rows.flatMap(r=>[...(r.inbound_texts||[]),...(r.outbound_texts||[])]))].slice(0,40),pos=new Map(nodes.map((n,i)=>[n,[80+(i%5)*180,45+Math.floor(i/5)*42]]));let body='<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" fill="#64748b"/></marker></defs>';for(const r of rows){const a=pos.get((r.inbound_texts||[])[0]),b=pos.get((r.outbound_texts||[])[0]);if(!a||!b)continue;const color=r.state==='selected'?'#36d399':r.state==='active'?'#45a3ff':r.state==='policy'?'#fbbf24':'#64748b',opacity=Math.max(.28,Number(r.activation||0));body+=`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${color}" stroke-width="${1+opacity*5}" opacity="${opacity}" marker-end="url(#arrow)"/>`}for(const [n,p] of pos){body+=`<circle cx="${p[0]}" cy="${p[1]}" r="5" fill="#dbeafe"/><text x="${p[0]+9}" y="${p[1]+4}" fill="#cbd5e1" font-size="10">${esc(n).slice(0,24)}</text>`}svg.innerHTML=body}
async function field(){const q=new URLSearchParams({limit:'500',search:document.querySelector('#search').value,state:document.querySelector('#state').value,phase:document.querySelector('#phase').value});if(current)q.set('request_id',current);const v=await get('/api/field?'+q);graph(v.mumbranes);document.querySelector('#field').innerHTML=v.mumbranes.map(r=>`<tr data-source="${esc(r.source_id)}"><td>${esc(r.state)}</td><td>${esc(r.source_id)}</td><td>${esc((r.relation_families||[]).join(','))}</td><td>${esc((r.inbound_texts||[]).join(' / '))} → ${esc((r.outbound_texts||[]).join(' / '))}</td><td>${Number(r.activation||0).toFixed(3)}</td></tr>`).join('');document.querySelectorAll('#field tr').forEach(r=>r.onclick=()=>source(r.dataset.source))}
async function source(id){const v=await get('/api/sources/'+encodeURIComponent(id));document.querySelector('#sourceDetail').textContent=JSON.stringify(v,null,2)}
for(const id of ['search','state','phase'])document.querySelector('#'+id).onchange=field;document.querySelector('#search').oninput=()=>{clearTimeout(window.ft);window.ft=setTimeout(field,200)};
async function poll(){try{await status();await requests();if(current)await selectRequest(current)}catch(e){document.querySelector('#integrity').innerHTML=`<span class="bad">${esc(e.message)}</span>`}}poll();setInterval(poll,1000);
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    data: PanelData

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _send(self, status: int, value: Any, content_type: str = "application/json") -> None:
        payload = value.encode() if isinstance(value, str) else canonical(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/":
                self._send(200, PANEL_HTML, "text/html")
            elif parsed.path == "/api/status":
                self._send(200, self.data.status())
            elif parsed.path == "/api/field":
                self._send(200, self.data.field(parse_qs(parsed.query)))
            elif parsed.path == "/api/requests":
                self._send(200, self.data.requests())
            elif parsed.path.startswith("/api/requests/"):
                self._send(200, self.data.request(unquote(parsed.path.removeprefix("/api/requests/"))))
            elif parsed.path.startswith("/api/sources/"):
                self._send(200, self.data.source(unquote(parsed.path.removeprefix("/api/sources/"))))
            else:
                self._send(404, {"error": "PANEL_ROUTE_NOT_FOUND"})
        except KeyError as exc:
            self._send(404, {"error": str(exc.args[0])})
        except (OSError, TypeError, ValueError) as exc:
            self._send(409, {"error": str(exc) or type(exc).__name__.upper()})


def make_server(workspace: Path, session_id: str, port: int = 8765) -> tuple[HTTPServer, PanelData]:
    if not workspace.is_dir() or not (workspace / "catalog.sqlite3").is_file():
        raise ValueError("PANEL_WORKSPACE_INVALID")
    data = PanelData(workspace, session_id)
    handler = type("PanelHandler", (_Handler,), {"data": data})
    try:
        server = HTTPServer(("127.0.0.1", port), handler)
        return server, data
    except OSError as exc:
        data.close()
        code = "PANEL_PORT_IN_USE" if exc.errno == errno.EADDRINUSE else "PANEL_UNAVAILABLE"
        raise RuntimeError(code) from exc


def serve(workspace: Path, session_id: str, port: int = 8765) -> None:
    server, data = make_server(workspace, session_id, port)
    try:
        print(f"Parasite control panel: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        finally:
            server.server_close()
    finally:
        data.close()
