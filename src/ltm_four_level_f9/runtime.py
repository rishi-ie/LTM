"""Thin persisted F9 composition over the qualified F4--F8 stack."""
from __future__ import annotations
import hashlib, json
from copy import deepcopy
from pathlib import Path
from ltm_four_level_f61.runtime import CalibratedNaturalRuntime
from ltm_four_level_f7.runtime import ToolAgencyRuntime
from ltm_four_level_f8.runtime import PlanningRuntime
from .templates import primary_source, root_template

def _digest(value): return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
def _atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(path.suffix + ".tmp")
    candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)); candidate.replace(path)

class IntegratedRuntime:
    def __init__(self, workspace, *, snapshot=None, advisor=None):
        self.workspace = Path(workspace); self.state_path = self.workspace / "f9.json"
        self.data = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"revision":"f9-runtime/1","root":None,"root_generation":None,"active_generation":None,"generations":{},"events":[]}
        self.f8 = PlanningRuntime(self.workspace / "f8", snapshot=snapshot, advisor=advisor, tool_runtime_cls=ToolAgencyRuntime, tool_runtime_kwargs={"natural_runtime_cls": CalibratedNaturalRuntime})
    def _write(self): _atomic(self.state_path, self.data)
    def _lineage(self):
        f7, f6, f5, f4 = self.f8.f7, self.f8.f7.f6, self.f8.f7.f6.f5, self.f8.f7.f6.f5.f4
        return {"f8_generation":self.f8.data["active_generation"],"f7_generation":f7.data["active_generation"],"f61_generation":f6.data["active_generation"],"f5_ledger_hash":f5.verify()["ledger_hash"],"f4_state":f4.data["active_state"],"f4_root":f4.data["active_root"]}
    def init(self, action_root, root=None, primary=None, *, verify_weights=True):
        if self.data["active_generation"] is not None: raise ValueError("ALREADY_INITIALIZED")
        root=deepcopy(root or root_template()); contract=root.pop("integration_contract",None)
        expected={"revision":"f9-root/1","safe_disagreement":"clarify_without_mutation","activation":"compatible_whole_stack_only"}
        if contract != expected: raise ValueError("F9_ROOT_INVALID")
        info=self.f8.init(action_root,root,primary or primary_source(),verify_weights=verify_weights)
        self.data.update(root=root,root_generation=_digest(root),integration_contract=contract); self._publish("init")
        return {**info,"f9_generation":self.data["active_generation"],"f9_root_generation":self.data["root_generation"]}
    def _publish(self,event):
        parent=self.data["active_generation"]; lineage=self._lineage(); generation=_digest(("f9-generation/1",parent,self.data["root_generation"],lineage,event))
        self.data["generations"][generation]={"parent":parent,"event":event,"lineage":lineage}; self.data["active_generation"]=generation; self.data["events"].append({"generation":generation,"event":event}); self._write()
    def _changed(self,before,event):
        if before != self._lineage(): self._publish(event)
    def record_external_change(self,event):
        """Record a qualified lower-layer operation invoked through F9."""
        self._publish(event)
    def turn(self,turn):
        before=self._lineage(); result=self.f8.turn(turn); self._changed(before,"turn:"+turn["turn_id"]); return result
    def controlled_turn(self,turn):
        before=self._lineage(); result=self.f8.f7.f6.f5.turn(turn); self._changed(before,"controlled-turn:"+turn["turn_id"]); return result
    def clear_session(self,session_id):
        turn={"turn_revision":"controlled-conversation/1","turn_id":"f9-clear:"+session_id,"tenant_id":self.f8.data["tenant_id"],"reality_id":self.f8.data["reality_id"],"session_id":session_id,"text":"Clear this session."}
        return self.controlled_turn(turn)
    def preview_plan(self,request):
        before=self._lineage(); result=self.f8.preview_plan(request); self._changed(before,"plan-preview:"+request["request_id"]); return result
    def confirm_plan(self,token,**context):
        before=self._lineage(); result=self.f8.confirm_plan(token,**context); self._changed(before,"plan-confirm"); return result
    def confirm_plan_write(self,token,**context):
        before=self._lineage(); result=self.f8.confirm_plan_write(token,**context); self._changed(before,"plan-write"); return result
    def preview_action(self,request):
        before=self._lineage(); result=self.f8.f7.preview(request); self._changed(before,"action-preview:"+request["request_id"]); return result
    def confirm_action(self,token,**context):
        before=self._lineage(); result=self.f8.f7.confirm(token,**context); self._changed(before,"action-confirm"); return result
    def inspect(self,session=None): return {"f9_generation":self.data["active_generation"],"f9_root_generation":self.data["root_generation"],"lineage":self._lineage(),"f8":self.f8.inspect(session),"verification":self.verify()}
    def explain(self,kind,identifier):
        if kind=="plan": return self.f8.explain(identifier)
        if kind=="action": return self.f8.f7.explain(identifier)
        if kind=="turn": return self.f8.f7.f6.explain(identifier)
        if kind=="query": return self.f8.f7.f6.f5.f4.explain(identifier)
        raise ValueError("F9_EXPLANATION_KIND_UNKNOWN")
    def activate_generation(self,generation):
        row=self.data["generations"].get(generation)
        if row is None: raise ValueError("F9_GENERATION_UNKNOWN")
        if row["lineage"] != self._lineage(): raise ValueError("F9_GENERATION_EXTERNAL_STATE_MISMATCH")
        self.data["active_generation"]=generation; self._write()
    def verify(self):
        f8=self.f8.verify(); current=self.data.get("generations",{}).get(self.data.get("active_generation"),{})
        root_ok=self.data.get("root_generation")==_digest(self.data.get("root")); lineage_ok=current.get("lineage")==self._lineage()
        return {"verified":bool(self.data.get("revision")=="f9-runtime/1" and root_ok and lineage_ok and f8["verified"]),"f9_generation":self.data.get("active_generation"),"root_verified":root_ok,"lineage_verified":lineage_ok,"f8":f8,"state_hash":_digest(self.data)}
