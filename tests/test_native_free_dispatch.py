"""Provider-lane regression: no live model, DB, or GitHub calls."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from ai_product_factory.runtime_cli import (
    _schedule_one_native_direct, _select_assigned_route_run, require_selected_primary_capacity,
)
from ai_product_factory.primary_provider_selection import INFODIVE

def assignment(agent="development", provider=INFODIVE):
    return SimpleNamespace(run_id="run-1",agent_key=agent,
        model_policy={"provider":provider,"enabled":True})

class NativeFreeDispatchTests(unittest.TestCase):
    def test_free_capacity_does_not_use_paid_gate(self):
        with patch("ai_product_factory.runtime_cli.selected_primary_provider",return_value=INFODIVE), \
             patch("ai_product_factory.private_model_metering.require_private_runtime_capacity") as free, \
             patch("ai_product_factory.runtime_cli.require_paid_runtime_budget") as paid:
            require_selected_primary_capacity()
        free.assert_called_once()
        paid.assert_not_called()

    def test_existing_approved_assignment_before_new_dispatch(self):
        scheduler=Mock()
        scheduler.schedule_eligible_direct.return_value=assignment()
        with patch("ai_product_factory.runtime_cli.SupabaseBacklogDispatch") as backlog:
            self.assertEqual(_schedule_one_native_direct(scheduler,"development"),("run-1","development"))
        backlog.assert_not_called()

    def test_native_can_materialize_one_new_exact_direct(self):
        scheduler=Mock()
        scheduler.schedule_eligible_direct.side_effect=[None,assignment()]
        backlog=Mock()
        backlog.dispatch_next_any.return_value=SimpleNamespace(run_id="run-1",
            execution=SimpleNamespace(human_gate_required=False,route=SimpleNamespace(value="direct")))
        with patch("ai_product_factory.runtime_cli.SupabaseBacklogDispatch",return_value=backlog):
            self.assertEqual(_schedule_one_native_direct(scheduler,"development"),("run-1","development"))
        backlog.dispatch_next_any.assert_called_once_with(allowed_routes=("direct",),codex_mode=None)
        self.assertEqual(scheduler.schedule_eligible_direct.call_args_list[-1].kwargs,{"run_id":"run-1"})

    def test_never_claims_other_agent_or_paid_assignment(self):
        for value in (assignment(agent="ui"),assignment(provider="openai")):
            scheduler=Mock()
            scheduler.schedule_eligible_direct.return_value=value
            self.assertIsNone(_schedule_one_native_direct(scheduler,"development"))

    def test_native_selection_skips_incompatible_earlier_assignment(self):
        scheduler=Mock()
        scheduler.work_matrix.return_value={"direct":[
            {"run_id":"paid-run","agent_key":"hosted"},
            {"run_id":"free-run","agent_key":"development"},
        ]}
        scheduler.require_route_tools.side_effect=[
            assignment(agent="hosted",provider="openai"),assignment(),
        ]
        self.assertEqual(_select_assigned_route_run(scheduler,"direct",provider=INFODIVE),
                         ("free-run","development"))
        scheduler.schedule_eligible_direct.assert_not_called()

    def test_human_gate_does_not_get_assignment(self):
        scheduler=Mock()
        scheduler.schedule_eligible_direct.return_value=None
        backlog=Mock()
        backlog.dispatch_next_any.return_value=SimpleNamespace(run_id="run-1",
            execution=SimpleNamespace(human_gate_required=True,route=SimpleNamespace(value="direct")))
        with patch("ai_product_factory.runtime_cli.SupabaseBacklogDispatch",return_value=backlog):
            self.assertIsNone(_schedule_one_native_direct(scheduler,"development"))
        scheduler.schedule_eligible_direct.assert_called_once_with()

if __name__=="__main__":
    unittest.main()
