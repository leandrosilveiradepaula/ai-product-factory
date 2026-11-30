from __future__ import annotations
from .browser_evidence import BrowserEvidence,require_browser_evidence

class BrowserEvidenceRecorder:
 def __init__(self,store,*,candidate_commit:str|None=None)->None:
  self.store=store;self.candidate_commit=candidate_commit
 def record(self,*,run_id:str,evidence:BrowserEvidence)->BrowserEvidence:
  payload={"preview_url":evidence.preview_url,"checks":list(evidence.checks),"detail":evidence.detail}
  if self.candidate_commit is not None:
   if not isinstance(self.candidate_commit,str) or len(self.candidate_commit)!=40 or any(c not in "0123456789abcdef" for c in self.candidate_commit):
    raise ValueError("browser evidence candidate SHA is invalid")
   payload["candidate_commit"]=self.candidate_commit
  self.store.record_evaluation(run_id=run_id,eval_type="browser_e2e",status=evidence.status,baseline_ref=evidence.preview_url,result=payload)
  self.store.record_audit_event(run_id=run_id,event_type="preview.browser_evidence_recorded",payload={"status":evidence.status,**payload},actor_ref="browser-evidence")
  return require_browser_evidence(evidence)
