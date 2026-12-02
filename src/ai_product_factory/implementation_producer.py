from __future__ import annotations
import json
from .work_unit_context import enforce_write_scopes
from .required_contract_context import verify_paid_context_contract
from .pinned_line_edits import compact_line_context, change_schema, materialize_change, RANGE_INSTRUCTIONS
from .execution_worker import DirectExecutionItem,ImplementationArtifact
from .model_executor import ModelExecutor,ModelRequest
from .models import ExecutionRoute

def _exact_file_slots(item:DirectExecutionItem,packet:dict)->tuple[str,...]:
 """Enumerate only literal targets proven by the frozen work-unit packet.

 A directory scope or an incomplete source inventory keeps the existing
 array contract; it must never be mistaken for a single authorized file.
 """
 repo=packet.get("repository");snapshot=packet.get("repository_snapshot")
 if not isinstance(repo,dict) or not isinstance(snapshot,dict):return ()
 scopes=repo.get("write_scopes");new_paths=repo.get("verified_new_file_paths",[])
 if not isinstance(scopes,list) or not 1<=len(scopes)<=32 or not isinstance(new_paths,list):return ()
 frozen=getattr(item,"write_scopes",None)
 if not isinstance(frozen,(tuple,list)) or tuple(scopes)!=tuple(frozen):return ()
 if any(not isinstance(path,str) or not path or len(path)>450
        or path!=path.strip() or any(c in path for c in ("\\","*","?"))
        or any(ord(c)<32 or ord(c)==127 for c in path)
        or any(part in ("",".","..") for part in path.split("/"))
        for path in scopes):return ()
 if len(set(scopes))!=len(scopes):return ()
 for path in scopes:
  if path in snapshot:
   value=snapshot[path]
   if (not isinstance(value,str) or path in new_paths
       or any(marker in value for marker in ("[CONTEXT_EXCERPT","[REDACTED_SECRET]","[REDACTED_SUPABASE_SECRET_PREFIX]"))):
    return ()
  elif path not in new_paths:return ()
 return tuple(scopes)


class ModelImplementationProducer:
 """Produces a bounded structured patch through the primary model route only."""
 def __init__(self,executor:ModelExecutor)->None:self.executor=executor
 def produce(self,item:DirectExecutionItem)->ImplementationArtifact:
  objective=("Implement the task as a minimal repository patch. Return JSON only with "
             "plan_markdown, files (in the supplied schema), commit_message, "
             "pr_title, pr_body, blocked_reason. AGENTS.md remains authoritative ONLY when its complete exact-SHA contents are supplied in repository_snapshot. For a greenfield (repository.project_kind=greenfield), AGENTS.md may legitimately be absent; do not invent its content or block solely on its absence. Use provided README, explicit approved write scopes, constraints and human decisions. For existing/platform projects, missing mandatory governance is never permission to proceed. Reconcile task-specific "
             "repository governance with durable human_decisions from the context packet: a newer explicit "
             "human decision may authorize or clarify the current task when an older CURRENT_TASK is stale, "
             "but it never broadens repository.write_scopes or overrides security, sandbox, data-loss, cost, "
             "or production constraints. If CURRENT_TASK explicitly accepts a successor repinned "
             "after exact native CI, repository.delivery_repin_evidence supplies the independently "
             "audited Control Plane proof for that exact SHA and CI run. Use it only when it agrees "
             "with repository.exact_base_commit and the task permits successors; never infer a "
             "repin from the SHA alone. For a native CI repair, repository.ci_repair_candidate_evidence "
             "proves the live PR candidate head distinct from the original imported Preview SHA. "
             "It authorizes ONLY the recorded CI repair inside the same Change Set and exact write_scopes, "
             "not a project repin, new product requirement, or merge/release. "
             "If and only if exact-SHA AGENTS.md or CURRENT_TASK contains a human-decision " 
             "restriction material to the blocked task, quote it verbatim in decision_needed " 
             "as decision_kind=material_requirement_change, question, why_needed, " 
             "governance_path, governance_quote. Otherwise decision_needed=null. " 
             "A proposed decision does not authorize code or change scopes. "
             "If the applicable context still does not authorize the task, return "
             "no changed files and a concise blocked_reason; otherwise blocked_reason must be empty and at least one file must change.")
  packet=getattr(item,"context_packet",None)
  if getattr(item,"change_set_id",None) and not isinstance(packet,dict):
   raise RuntimeError("Change Set implementation requires a durable context packet")
  context=packet if isinstance(packet,dict) else {"project_key":item.project_key,"repository":item.repository,"title":item.title,"description":item.description,"impact":getattr(item,"impact_context",None)}
  bounded=isinstance(packet,dict) and bool(getattr(item,"change_set_id",None))
  strict_sources=verify_paid_context_contract(packet) if bounded else False
  slots=_exact_file_slots(item,packet) if bounded else ()
  if strict_sources and not slots:
   raise PermissionError("required complete contract or exact shell source needs pinned file slots; narrow the work unit")
  if slots:
   snapshot=packet["repository_snapshot"]
   context=compact_line_context(packet,slots)
   objective += (" The files object has one required key for EVERY exact authorized file path. "
                 "For an unchanged file return null. For an existing file return only an edits object; "
                 "for a verified new file return only a content object with complete initial content. "
                 "These are different schema types, never combine them. "
                 "Do not repeat a key, add a path property, omit a key, or add an unauthorized key. "
                 "For a blocked task set every slot to null. " + RANGE_INSTRUCTIONS)
   if len(json.dumps(context,ensure_ascii=False).encode("utf-8"))>200_000:
    raise ValueError("exact line source context exceeds safe implementation budget")
  else:
   objective += (" Return files as an array of objects with path and content, "
                 "at most ONE entry per exact file path. For a blocked task return files=[].")
  if bounded and not slots:
   objective += (" For Change Set files already present in repository_snapshot, prefer compact "
                 "exact-anchor edits rather than repeating entire files. Each anchor must be a "
                 "nonempty verbatim substring occurring exactly once in the original file; "
                 "provide replacement text. Multiple edits must be nonoverlapping in the original "
                 "file. New files use complete content with edits=[]. Never edit a read-only "
                 "source or a path outside the work unit. Complete the scoped wave, not the whole "
                 "journey. A truncated response is not an implementation.")
  schema={
   "type":"object",
   "properties":{
    "plan_markdown":{"type":"string"},
    "files":{
     "type":"array",
     "items":{
      "type":"object",
      "properties":{"path":{"type":"string"},"content":{"type":"string"}},
      "required":["path","content"],
      "additionalProperties":False,
     },
    },
    "commit_message":{"type":"string"},
    "pr_title":{"type":"string"},
    "pr_body":{"type":"string"},
    "blocked_reason":{"type":"string"},
    "decision_needed":{
      "type":["object","null"],
      "properties":{
        "decision_kind":{"type":"string","enum":["material_requirement_change"]},
        "question":{"type":"string"},
        "why_needed":{"type":"string"},
        "governance_path":{"type":"string","enum":["AGENTS.md","docs/codex/CURRENT_TASK.md"]},
        "governance_quote":{"type":"string"},
      },
      "required":["decision_kind","question","why_needed","governance_path","governance_quote"],
      "additionalProperties":False,
    },
   },
   "required":["plan_markdown","files","commit_message","pr_title","pr_body","blocked_reason","decision_needed"],
   "additionalProperties":False,
  }
  if bounded:
   shape=schema["properties"]["files"]["items"]
   shape["properties"]["edits"]={"type":"array","items":{
    "type":"object","properties":{"anchor":{"type":"string"},"replacement":{"type":"string"}},
    "required":["anchor","replacement"],"additionalProperties":False}}
   shape["required"].append("edits")
   if slots:
    # JSON Schema's array items cannot enforce uniqueness by a nested path
    # field. One required nullable slot per pinned file makes uniqueness a
    # structural property, rather than a hope that the model deduplicates.
    schema["properties"]["files"]={"type":"object",
                                  "properties":{path:change_schema(existing=path in snapshot)
                                                for path in slots},
                                  "required":list(slots),"additionalProperties":False}
  request=ModelRequest(task_id=item.task_id,objective=objective,context=json.dumps(context,ensure_ascii=False),run_id=item.run_id,constraints=("Do not include secrets or .env files.","Do not use absolute paths or .. paths.",("Use only the pinned line boundaries on existing exact slots and full content on verified new slots." if slots else ("Use exact nonoverlapping anchor edits on complete existing sources, full content for new files." if bounded else "Return complete file contents, not diffs.")),"Write only inside repository.write_scopes from the context packet.","Keep the change narrowly scoped to the task.","Honor AGENTS.md when actually supplied at the exact SHA. Do not hallucinate absent governance or treat missing AGENTS.md alone as a blocker in greenfield; keep explicit scopes, approved constraints and safety gates authoritative.","Do not invent authorization that repository governance or durable human decisions do not grant."),output_schema=schema)
  result=self.executor.execute(ExecutionRoute.DIRECT,request)
  if result.output_truncated or result.output_limit_reached:
   raise ValueError("implementation output reached provider limit; no partial artifact accepted")
  def unique_pairs(pairs):
   obj={}
   for key,value in pairs:
    if key in obj:raise ValueError("duplicate key in implementation output")
    obj[key]=value
   return obj
  def reject_constant(value):
   raise ValueError("nonfinite value in implementation output")
  raw=result.output.strip()
  if raw.startswith("```json\n") and raw.endswith("\n```"):
   raw=raw[len("```json\n"):-len("\n```")]
  try:data=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=reject_constant)
  except json.JSONDecodeError as exc:raise ValueError("implementation producer returned invalid JSON") from exc
  if not isinstance(data,dict):raise ValueError("implementation output must be a JSON object")
  raw_files=data.get("files")
  if slots:
   if set(data)!=set(schema["required"]) or not isinstance(data["blocked_reason"],str):
    raise ValueError("invalid exact implementation envelope")
   if not isinstance(raw_files,dict) or set(raw_files)!=set(slots):
    raise ValueError("implementation output must contain exactly the authorized file slots")
   entries=[]
   for path in slots:
    value=raw_files[path]
    if value is None:continue
    content=materialize_change(path,snapshot.get(path),value)
    entries.append({"path":path,"content":content,"edits":[]})
   if sum(len(entry["content"].encode("utf-8")) for entry in entries)>200_000:
    raise ValueError("exact implementation exceeds total byte budget")
   raw_files=entries
  elif not isinstance(raw_files,list):raise ValueError("implementation output files must be an array")
  blocked_reason=str(data.get("blocked_reason") or "").strip()
  if not raw_files and not blocked_reason:raise ValueError("implementation output requires non-empty files or blocked_reason")
  if raw_files and blocked_reason:raise ValueError("implementation output cannot contain files and blocked_reason together")
  files={}
  for entry in raw_files:
   if not isinstance(entry,dict):raise ValueError("implementation files must be structured entries")
   path=entry.get("path");content=entry.get("content")
   if not isinstance(path,str) or not path.strip() or not isinstance(content,str):
    raise ValueError("implementation files require path and content")
   if path in files:raise ValueError("implementation output contains duplicate file path")
   if bounded:
    repo=packet.get("repository")
    if not isinstance(repo,dict) or not isinstance(repo.get("write_scopes"),list):
     raise PermissionError("implementation packet missing exact write scopes")
    enforce_write_scopes([path],repo["write_scopes"])
    snapshot=packet.get("repository_snapshot")
    if not isinstance(snapshot,dict):
     raise ValueError("implementation packet missing pinned source snapshot")
    edits=entry.get("edits",[])
    if not isinstance(edits,list) or len(edits)>64:
     raise ValueError("invalid bounded implementation edits")
    if edits:
     original=snapshot.get(path)
     if content or not isinstance(original,str):
      raise ValueError("anchor edits require existing complete source and empty full content")
     spans=[]
     for edit in edits:
      if not isinstance(edit,dict) or set(edit)!={"anchor","replacement"}:
       raise ValueError("invalid exact-anchor edit")
      anchor,replacement=edit["anchor"],edit["replacement"]
      if (not isinstance(anchor,str) or not anchor or not isinstance(replacement,str)
          or anchor==replacement or original.count(anchor)!=1):
       raise ValueError("exact-anchor edit is missing, ambiguous or unchanged")
      start=original.index(anchor)
      spans.append((start,start+len(anchor),replacement))
     spans.sort()
     if any(a[1]>b[0] for a,b in zip(spans,spans[1:])):
      raise ValueError("exact-anchor edits overlap")
     content=original
     for start,end,replacement in reversed(spans):
      content=content[:start]+replacement+content[end:]
    if not content or content==snapshot.get(path):
     raise ValueError("implementation file is empty or unchanged")
   files[path]=content
  if not isinstance(data.get("plan_markdown"),str) or not data["plan_markdown"].strip():
   raise ValueError("implementation output is missing required text fields")
  if not blocked_reason:
   required=("commit_message","pr_title","pr_body")
   if any(not isinstance(data.get(k),str) or not data[k].strip() for k in required):
    raise ValueError("implementation output is missing required text fields")
  decision=data.get("decision_needed")
  if decision is not None:
   if not isinstance(decision,dict) or set(decision)!={"decision_kind","question","why_needed","governance_path","governance_quote"}:
    raise ValueError("invalid structured material decision")
   if not blocked_reason or files:
    raise ValueError("material decision cannot accompany implementation files")
  return ImplementationArtifact(data["plan_markdown"],files,data["commit_message"],data["pr_title"],data["pr_body"],blocked_reason or None,decision)
