import unittest
from ai_product_factory.visual_ci_source_bridge import (
    bind_exact_ci_source,VisualCIBindingBlocked,REPOSITORY,VISUAL,VISUAL_PATH,
    REFRESH,VPS_REFRESH,REFRESH_PATH,REFRESH_WORKFLOW_ID,
)
SHA="a"*40
RID=10002
VID=10003
P="/repos/"+REPOSITORY
def fixture():
    visual=dict(id=VID,name=VISUAL,path=VISUAL_PATH,event="workflow_dispatch",
        head_sha=SHA,head_branch="main",run_attempt=1,status="completed",
        conclusion="success",repository={"full_name":REPOSITORY})
    validate=dict(id=RID,name="validate",path=".github/workflows/validate.yml",
        event="push",head_sha=SHA,head_branch="main",run_attempt=1,
        status="completed",conclusion="success",repository={"full_name":REPOSITORY})
    data={
      P+"/actions/runs/"+str(VID):dict(visual),
      P+"/actions/runs/"+str(RID):validate,
      P+"/actions/runs/"+str(RID)+"/jobs?per_page=100":{
          "total_count":2,"jobs":[
              {"run_id":RID,"head_sha":SHA,"status":"completed","conclusion":"success","name":"test"},
              {"run_id":RID,"head_sha":SHA,"status":"completed","conclusion":"success","name":"factory-acceptance"},
          ]},
      P+"/git/ref/heads/main":{"object":{"sha":SHA}}
    }
    return visual,data
def resolve(visual=None,data=None):
    v,d=fixture()
    return bind_exact_ci_source(repository=REPOSITORY,assessed_commit=SHA,
       actual_event={"workflow_run":v if visual is None else visual},
       validation_run_id=RID,github_get=(lambda p:(d if data is None else data)[p]))
class ExactCIVisualBridgeTests(unittest.TestCase):
    def test_visual_success_derives_real_exact_sha_validation(self):
        result=resolve()
        self.assertEqual(result["workflow_run"]["id"],RID)
        self.assertEqual(result["workflow_run"]["name"],"validate")
    def test_first_attempt_post_merge_push_visual_derives_real_exact_sha_validation(self):
        visual, data = fixture()
        visual["event"] = "push"
        data[P+"/actions/runs/"+str(VID)]["event"] = "push"
        result = resolve(visual, data)
        self.assertEqual(result["workflow_run"]["id"], RID)
        for changes in ({"run_attempt": 2}, {"head_sha": "b"*40}, {"conclusion": "failure"}):
            with self.subTest(changes=changes), self.assertRaises(VisualCIBindingBlocked):
                resolve({**visual,**changes}, data)

    def test_trusted_preflight_refresh_reuses_only_real_exact_main_ci(self):
        visual,data=fixture()
        source={**visual,"name":"Control Plane OIDC preflight",
                "path":".github/workflows/control-plane-oidc-preflight.yml","event":"schedule"}
        data[P+"/actions/runs/"+str(VID)]=source.copy()
        jobs_path=P+"/actions/runs/"+str(VID)+"/jobs?per_page=100"
        data[jobs_path]={"total_count":1,"jobs":[dict(name="preflight",run_id=VID,
            head_sha=SHA,status="completed",conclusion="success")]}
        self.assertEqual(resolve(source,data)["workflow_run"]["id"],RID)
        source["event"]="workflow_dispatch"
        data[P+"/actions/runs/"+str(VID)]["event"]="workflow_dispatch"
        self.assertEqual(resolve(source,data)["workflow_run"]["id"],RID)
        for bad in ({"event":"push"},{"head_sha":"b"*40},{"path":"fake"},
                    {"conclusion":"failure"},{"run_attempt":2}):
            with self.subTest(bad=bad),self.assertRaises(VisualCIBindingBlocked):
                resolve({**source,**bad},data)
        data[jobs_path]["jobs"][0]["conclusion"]="skipped"
        with self.assertRaises(VisualCIBindingBlocked): resolve(source,data)

    def test_actual_vps_run_name_and_list_detail_alias_are_bound_to_official_workflow(self):
        visual,data=fixture()
        source={**visual,"name":VPS_REFRESH,"display_title":VPS_REFRESH,
                "workflow_id":REFRESH_WORKFLOW_ID,"path":REFRESH_PATH,"event":"workflow_dispatch"}
        path=P+"/actions/runs/"+str(VID)
        data[path]=source.copy()
        data[path+"/jobs?per_page=100"]={"total_count":1,"jobs":[dict(name="preflight",
            run_id=VID,head_sha=SHA,status="completed",conclusion="success")]}
        self.assertEqual(resolve(source,data)["workflow_run"]["id"],RID)
        for alias in (REFRESH,VPS_REFRESH):
            event={**source,"name":alias}
            for detail in (REFRESH,VPS_REFRESH):
                data[path]={**source,"name":detail}
                self.assertEqual(resolve(event,data)["workflow_run"]["id"],RID)
        data[path]=source.copy()
        for bad in ({"workflow_id":0},{"path":"fake"},{"event":"schedule"},
                    {"display_title":"Other"},{"run_attempt":2},{"name":"arbitrary"}):
            with self.subTest(bad=bad),self.assertRaises(VisualCIBindingBlocked):
                resolve({**source,**bad},data)
        data[path]["workflow_id"]=0
        with self.assertRaises(VisualCIBindingBlocked):
            resolve(source,data)

    def test_validate_event_never_substituted(self):
        visual,_=fixture()
        self.assertIsNone(resolve({**visual,"name":"validate"}))
    def test_mutated_or_failed_visual_denied(self):
        visual,_=fixture()
        for changes in [{"conclusion":"failure"},{"run_attempt":2},{"head_sha":"b"*40},
                        {"event":"issues"},{"path":"fake"},{"id":-1}]:
            with self.subTest(changes=changes),self.assertRaises(VisualCIBindingBlocked):
                resolve({**visual,**changes})
    def test_untrusted_git_provenance_denied(self):
        visual,data=fixture()
        for path,key,value in [
            (P+"/actions/runs/"+str(RID),"conclusion","failure"),
            (P+"/actions/runs/"+str(RID),"head_sha","b"*40),
            (P+"/actions/runs/"+str(VID),"status","in_progress"),
        ]:
            fake={k:dict(v) for k,v in data.items()}
            fake[path]={**fake[path],key:value}
            with self.subTest(path=path,key=key),self.assertRaises(VisualCIBindingBlocked):
                resolve(visual,fake)
    def test_main_movement_or_missing_jobs_denied(self):
        visual,data=fixture()
        bad={**data,P+"/git/ref/heads/main":{"object":{"sha":"b"*40}}}
        with self.assertRaises(VisualCIBindingBlocked):resolve(visual,bad)
        broken={**data,P+"/actions/runs/"+str(RID)+"/jobs?per_page=100":{"total_count":1,"jobs":[data[P+"/actions/runs/"+str(RID)+"/jobs?per_page=100"]["jobs"][0]]}}
        with self.assertRaises(VisualCIBindingBlocked):resolve(visual,broken)
if __name__=="__main__":unittest.main()
