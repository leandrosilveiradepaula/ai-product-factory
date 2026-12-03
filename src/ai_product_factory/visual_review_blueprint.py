"""Freeze planned screen/state coverage without granting browser access.

The planning model proposes affected screens. The verified intake and bound
team plan establish their provenance; a separate fixture authority must still
prove those screens and authorize byte egress on the exact deployment.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json

from .experience_visual_review import ReviewBlocked, ReviewSpecification, SurfaceSpec
from .product_experience import experience_from_team_plan
from .visual_reference_store import parse_reference_inventory

KEY="visual_review_blueprint_v1"


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


def compile_visual_blueprint(output:dict,context:dict,contract:dict)->dict:
    """No new scopes or tasks. Invalid proposals remain explicitly missing."""
    tasks=contract.get("tasks") or []
    base={"version":1,"contract_digest":contract["digest"],"status":"not_applicable",
          "request_id":None,"request_digest":None,"surfaces":[]}
    if not contract.get("required"):
        return {**base,"digest":_digest(base)}
    base["status"]="coverage_missing"
    binding=context.get("journey_binding_v2")
    snap=context.get("journey_request")
    if not isinstance(binding,dict) or not isinstance(snap,dict):
        return {**base,"digest":_digest(base)}
    text=snap.get("text")
    if not isinstance(text,str) or hashlib.sha256(text.encode()).hexdigest()!=snap.get("digest"):
        return {**base,"digest":_digest(base)}
    base.update(request_id=binding.get("request_id"),request_digest=snap["digest"])
    proposals=output.get("experience_surfaces")
    expected={row["task_key"] for row in tasks}
    if not isinstance(proposals,list) or not 1<=len(proposals)<=12:
        return {**base,"digest":_digest(base)}
    rows=[]
    covered=set()
    try:
        for raw in proposals:
            if not isinstance(raw,dict) or set(raw)!={"key","route","state","marker","authenticated","task_keys"}:
                raise ReviewBlocked("invalid visual surface")
            links=raw["task_keys"]
            if (not isinstance(links,list) or not links or not all(isinstance(k,str) for k in links)
                    or len(set(links))!=len(links) or not set(links).issubset(expected)):
                raise ReviewBlocked("unbound visual surface")
            surface=SurfaceSpec(**{k:v for k,v in raw.items() if k!="task_keys"})
            rows.append({**asdict(surface),"task_keys":sorted(links)})
            covered.update(links)
        if (covered!=expected or len({row["key"] for row in rows})!=len(rows)
                or len({(row["route"],row["state"]) for row in rows})!=len(rows)):
            raise ReviewBlocked("incomplete visual coverage")
    except (ValueError,TypeError,KeyError):
        return {**base,"digest":_digest(base)}
    base.update(status="planned",surfaces=rows)
    return {**base,"digest":_digest(base)}


def build_review_specification(*,identity,team_plan:dict,journey:dict)->ReviewSpecification:
    """Derive review scope from the exact plan, never from fixture/model claims."""
    applicability=experience_from_team_plan(team_plan,())
    if not applicability.required or applicability.contract_digest!=identity.contract_digest:
        raise ReviewBlocked("visual_blueprint_contract_mismatch")
    c=team_plan["product_experience"]
    bp=team_plan.get(KEY)
    if (not isinstance(bp,dict) or set(bp)!={"version","contract_digest","status","request_id","request_digest","surfaces","digest"}
            or bp.get("status")!="planned" or bp.get("request_id")!=identity.request_id
            or bp.get("request_digest")!=journey.get("request_digest")
            or bp.get("contract_digest")!=identity.contract_digest
            or bp.get("version")!=1 or bp.get("digest")!=_digest({k:v for k,v in bp.items() if k!="digest"})):
        raise ReviewBlocked("visual_blueprint_missing_or_changed")
    refs=parse_reference_inventory(journey,identity)
    snapshot=journey["request_snapshot"]
    rebuilt=compile_visual_blueprint({"experience_surfaces":bp["surfaces"]},
        {"journey_binding_v2":{"request_id":identity.request_id},"journey_request":snapshot},c)
    if rebuilt!=bp:
        raise ReviewBlocked("visual_blueprint_coverage_mismatch")
    scopes=tuple(sorted({p for task in c["tasks"] for p in task["scope_keys"]}))
    surfaces=tuple(SurfaceSpec(**{k:v for k,v in row.items() if k!="task_keys"}) for row in bp["surfaces"])
    # The brief is the authorized original request. The deterministic
    # contract adds quality obligations, not new business requirements.
    return ReviewSpecification(identity.project_id,identity.request_id,identity.contract_digest,
        snapshot["text"],surfaces,refs,scopes,True)
