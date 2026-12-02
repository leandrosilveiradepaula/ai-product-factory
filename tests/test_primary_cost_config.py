"""Deterministic regressions for the authoritative Control Plane cost policy."""
import json
import os
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from ai_product_factory.primary_cost_config import (
    PrimaryCostPolicy, SupabasePrimaryCostPolicyReader,
    parse_primary_cost_policy, require_primary_cost_capacity,
)

ROW={"policy_key":"primary","budget_usd":"10.0000","reserve_usd":"0.5000","version":1}


class Response:
    def __init__(self,payload):self.payload=payload
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self):return json.dumps(self.payload).encode()


class PrimaryCostPolicyTests(unittest.TestCase):
    def test_reads_exact_one_policy_through_privileged_server(self):
        with patch("urllib.request.urlopen",return_value=Response([ROW])) as call:
            policy=SupabasePrimaryCostPolicyReader(
                url="https://test.supabase.co",secret_key="sb_secret_test",
            ).read()
        self.assertEqual(policy,PrimaryCostPolicy(Decimal("10"),Decimal("0.5"),1))
        req=call.call_args.args[0]
        self.assertEqual(req.get_method(),"GET")
        self.assertIn("factory_primary_cost_policy",req.full_url)
        self.assertIn("policy_key=eq.primary&limit=2",req.full_url)
        self.assertEqual(req.get_header("Apikey"),"sb_secret_test")
        self.assertIsNone(req.get_header("Authorization"))

    def test_missing_duplicate_malformed_or_stale_policy_rejected(self):
        for body in (
            [],[ROW,ROW],[{"policy_key":"other",**{k:v for k,v in ROW.items() if k!="policy_key"}}],
            [{**ROW,"budget_usd":"0"}],[{**ROW,"budget_usd":"NaN"}],
            [{**ROW,"reserve_usd":"11"}],[{**ROW,"reserve_usd":None}],
            [{**ROW,"version":0}],[{**ROW,"version":True}],
            [{**ROW,"budget_usd":"1.12345"}],[{**ROW,"budget_usd":"100001"}],
        ):
            with self.subTest(body=body),self.assertRaises(RuntimeError):
                parse_primary_cost_policy(body)

    def test_cumulative_budget_and_reservation_enforced(self):
        policy_reader=SimpleNamespace(read=lambda:parse_primary_cost_policy([ROW]))
        health=SimpleNamespace(read=lambda *,budget:SimpleNamespace(known_cost=Decimal("9.4"),unknown_cost_events=0))
        policy=require_primary_cost_capacity(policy_reader=policy_reader,health_reader=health)
        self.assertEqual(policy.reserve_usd,Decimal("0.5"))
        health.read=lambda *,budget:SimpleNamespace(known_cost=Decimal("9.6"),unknown_cost_events=0)
        with self.assertRaises(PermissionError):
            require_primary_cost_capacity(policy_reader=policy_reader,health_reader=health)

    def test_paid_cost_unknown_blocks(self):
        policy_reader=SimpleNamespace(read=lambda:parse_primary_cost_policy([ROW]))
        health=SimpleNamespace(read=lambda *,budget:SimpleNamespace(known_cost=Decimal("0"),unknown_cost_events=1))
        with self.assertRaisesRegex(PermissionError,"unknown-cost"):
            require_primary_cost_capacity(policy_reader=policy_reader,health_reader=health)

    def test_unavailable_policy_rejected_before_ledger(self):
        reader=SimpleNamespace(read=lambda:parse_primary_cost_policy([]))
        ledger=SimpleNamespace(read=lambda *,budget:self.fail("ledger queried after missing policy"))
        with self.assertRaisesRegex(RuntimeError,"missing or duplicated"):
            require_primary_cost_capacity(policy_reader=reader,health_reader=ledger)

    def test_policy_reloaded_per_preflight(self):
        state={"budget_usd":"10.0000"}
        reader=SimpleNamespace(read=lambda:parse_primary_cost_policy([{**ROW,**state}]))
        health=SimpleNamespace(read=lambda *,budget:SimpleNamespace(known_cost=Decimal("3"),unknown_cost_events=0))
        require_primary_cost_capacity(policy_reader=reader,health_reader=health)
        state["budget_usd"]="3.25"
        with self.assertRaises(PermissionError):
            require_primary_cost_capacity(policy_reader=reader,health_reader=health)


    def test_actual_admission_never_reads_unrelated_failed_tasks_or_runs(self):
        # Regression for native Direct 46804914210: paid admission timed
        # out on factory_tasks health GET BEFORE reserving any spend.
        # Only exact current policy and the complete usage inventory matter.
        usage=[{"id":1,"tool_family":"openai","estimated_cost":"7.5"},
               {"id":2,"tool_family":"model","estimated_cost":"0.5"},
               {"id":3,"tool_family":"github","estimated_cost":None}]
        requests=[]
        def http(req, **kwargs):
            requests.append(req.full_url)
            if "factory_primary_cost_policy?" in req.full_url:
                return Response([ROW])
            if "factory_tool_usage?" in req.full_url:
                return Response(usage)
            raise TimeoutError("unrelated operational health lookup")
        with patch.dict(os.environ,{"SUPABASE_URL":"https://test.supabase.co",
                                    "SUPABASE_SECRET_KEY":"sb_secret_test"},clear=False), \
                patch("urllib.request.urlopen",side_effect=http):
            out=require_primary_cost_capacity()
        self.assertEqual(out.reserve_usd,Decimal("0.5"))
        self.assertEqual(len(requests),2)
        self.assertIn("factory_primary_cost_policy?",requests[0])
        self.assertIn("factory_tool_usage?",requests[1])

    def test_actual_admission_counts_every_usage_page_and_reservation(self):
        first=[{"id":i+1,"tool_family":"openai","estimated_cost":"0.009"}
               for i in range(1000)]
        last=[{"id":1001,"tool_family":"openai","estimated_cost":"0.6"}]
        with patch.dict(os.environ,{"SUPABASE_URL":"https://test.supabase.co",
                                    "SUPABASE_SECRET_KEY":"sb_secret_test"},clear=False), \
                patch("urllib.request.urlopen",side_effect=[Response([ROW]),
                                                            Response(first),Response(last)]) as call:
            with self.assertRaisesRegex(PermissionError,"remaining budget"):
                require_primary_cost_capacity()
        self.assertEqual(call.call_count,3)
        self.assertIn("offset=1000",call.call_args_list[-1].args[0].full_url)

    def test_actual_admission_remains_fail_closed_on_ledger_failures(self):
        class EmptyBody(Response):
            def read(self):return b""
        first=[{"id":i+1,"tool_family":"github","estimated_cost":"0"}
               for i in range(1000)]
        cases=[
            ([TimeoutError("ledger read timeout")],TimeoutError,"ledger read timeout"),
            ([EmptyBody(None)],RuntimeError,"no JSON body"),
            ([Response({"bad":"shape"})],RuntimeError,"bounded array"),
            ([Response([{"id":1,"tool_family":"openai","estimated_cost":"-1"}])],
             RuntimeError,"invalid amount"),
            ([Response(first),Response([{"id":1001,"tool_family":"openai","estimated_cost":None}])],
             PermissionError,"unknown-cost"),
            ([Response(first),Response([{"id":"1000","tool_family":"openai","estimated_cost":"1"}])],
             RuntimeError,"duplicate ID"),
        ]
        for responses,error,message in cases:
            with self.subTest(error=error,message=message), \
                    patch.dict(os.environ,{"SUPABASE_URL":"https://test.supabase.co",
                                           "SUPABASE_SECRET_KEY":"sb_secret_test"},clear=False), \
                    patch("urllib.request.urlopen",side_effect=[Response([ROW]),*responses]):
                with self.assertRaisesRegex(error,message):
                    require_primary_cost_capacity()

if __name__=="__main__":
    unittest.main()
