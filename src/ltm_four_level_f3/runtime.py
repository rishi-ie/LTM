"""Persistent generation lifecycle for the F3 bootstrap experiment."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ltm_r2.codec import digest, unpack_program

from .core import BootstrapProfile, compile_primary, compile_root, execute


class BootstrapRuntime:
    def __init__(self, workspace: str | Path):
        self.workspace=Path(workspace); self.state_path=self.workspace/"state.json"
        self.data=json.loads(self.state_path.read_text()) if self.state_path.exists() else {"tenant_id":None,"reality_id":None,"active_root":None,"active_primary":None,"roots":{},"primaries":{}}

    def _write(self):
        self.workspace.mkdir(parents=True,exist_ok=True); tmp=self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data,sort_keys=True,separators=(",",":"))); tmp.replace(self.state_path)

    def bootstrap(self,template: dict[str,Any]):
        tenant,reality=template.get("tenant_id"),template.get("reality_id")
        if self.data["tenant_id"] is not None and (tenant,reality)!=(self.data["tenant_id"],self.data["reality_id"]): raise ValueError("REALITY_OR_TENANT_ISOLATION")
        candidate=self.workspace/"roots"/"candidate"; profile,program=compile_root(template,candidate)
        generation=profile.root_hash; destination=self.workspace/"roots"/generation
        if not destination.exists():
            candidate.rename(destination)
        elif candidate.exists():
            import shutil; shutil.rmtree(candidate)
        self.data["tenant_id"],self.data["reality_id"]=tenant,reality
        self.data["roots"].setdefault(generation,{"template":template,"program_hash":program.substrate_sha256,"compiler_contract_hash":profile.compiler_contract_hash,"optimizer_hash":profile.optimizer_hash})
        self.data["active_root"],self.data["active_primary"]=generation,self.data["primaries"].get(generation,{}).get("generation")
        self._write(); return {"root_generation":generation,"compiler_contract_hash":profile.compiler_contract_hash}

    def _profile(self):
        generation=self.data["active_root"]
        if generation is None: raise ValueError("ROOT_NOT_ACTIVE")
        profile,_program=compile_root(self.data["roots"][generation]["template"])
        if profile.root_hash!=generation: raise ValueError("ROOT_GENERATION_CORRUPT")
        return profile

    def compile_primary(self,source: dict[str,Any]):
        profile=self._profile(); candidate=self.workspace/"primaries"/"candidate"
        program,meta=compile_primary(profile,source,tenant=self.data["tenant_id"],reality=self.data["reality_id"],destination=candidate)
        generation=meta["primary_generation"]; destination=self.workspace/"primaries"/generation
        if not destination.exists(): candidate.rename(destination)
        elif candidate.exists():
            import shutil; shutil.rmtree(candidate)
        self.data["primaries"][profile.root_hash]={"generation":generation,"source":source,"program_hash":program.substrate_sha256,"meta":meta}
        self.data["active_primary"]=generation; self._write(); return meta

    def ask(self,request):
        profile=self._profile(); record=self.data["primaries"].get(profile.root_hash)
        if not record or record["generation"]!=self.data["active_primary"]: raise ValueError("PRIMARY_NOT_ACTIVE")
        if request.get("tenant_id")!=self.data["tenant_id"] or request.get("reality_id")!=self.data["reality_id"]: raise ValueError("REALITY_OR_TENANT_ISOLATION")
        return execute(profile,unpack_program(self.workspace/"primaries"/record["generation"]),request)

    def activate_generation(self,generation: str):
        if generation not in self.data["roots"]: raise ValueError("ROOT_GENERATION_UNKNOWN")
        self.data["active_root"]=generation; record=self.data["primaries"].get(generation); self.data["active_primary"]=record["generation"] if record else None; self._write()

    def inspect(self):
        profile=self._profile(); primary=self.data["primaries"].get(profile.root_hash)
        return {"active_root":profile.root_hash,"active_primary":self.data["active_primary"],"primitive_bank":profile.primitive_bank,
            "compiler_contract_hash":profile.compiler_contract_hash,"optimizer_hash":profile.optimizer_hash,"dimensions":profile.dimensions,"kinds":profile.kinds,
            "operator":profile.operator,"input_role":profile.input_role,"output_role":profile.output_role,"optimizer":profile.optimizer,
            "primary_source_hash":None if not primary else primary["meta"]["source_hash"],"primary_program_hash":None if not primary else primary["program_hash"],"root_generations":sorted(self.data["roots"])}

    def verify(self):
        profile=self._profile(); root_record=self.data["roots"][profile.root_hash]; root=unpack_program(self.workspace/"roots"/profile.root_hash)
        ok=root.substrate_sha256==root_record["program_hash"]
        primary=self.data["primaries"].get(profile.root_hash)
        if primary: ok=ok and unpack_program(self.workspace/"primaries"/primary["generation"]).substrate_sha256==primary["program_hash"]
        return {"verified":ok,"active_root":profile.root_hash,"active_primary":self.data["active_primary"],"state_hash":digest(self.data)}
