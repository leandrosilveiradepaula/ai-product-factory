from __future__ import annotations

import os
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch

from ai_product_factory.metered_provider import MeteredPrimaryProvider
from ai_product_factory.model_executor import ModelRequest, ModelResult, ModelRole
from ai_product_factory.openai_costs import estimate_openai_text_cost_usd
from ai_product_factory.openai_provider import OpenAICreditBalanceRejected


class _UsageRow:
    id = "77"


class _Store:
    def __init__(self):
        self.recorded = []
        self.updated = []

    def record_tool_usage(self, **kwargs):
        self.recorded.append(kwargs)
        return _UsageRow()

    def update_tool_usage(self, usage_id, **kwargs):
        self.updated.append((usage_id, kwargs))
        return _UsageRow()


class _Provider:
    def execute(self, request):
        return ModelResult(
            role=ModelRole.PRIMARY,
            output="ok",
            provider_ref="resp_test",
            usage={
                "input_tokens": 1000.0,
                "cached_input_tokens": 100.0,
                "output_tokens": 100.0,
                "total_tokens": 1100.0,
            },
            model="gpt-5.6-luna",
        )


class _FailingProvider:
    def execute(self, request):
        raise RuntimeError("provider failed")


class _CreditRejectedProvider:
    def execute(self, request):
        raise OpenAICreditBalanceRejected(
            "OpenAI request failed: HTTP 429; code=credit_balance_exhausted",
            "req_c83153187db74f209bf372a1f42d4f5b",
        )


class OpenAICostLedgerTests(unittest.TestCase):
    def test_short_context_cost_handles_cached_input(self):
        cost = estimate_openai_text_cost_usd(
            model="gpt-5.6-luna",
            usage={"input_tokens": 1000, "cached_input_tokens": 100, "output_tokens": 100},
        )
        self.assertEqual(cost, Decimal("0.000302"))

    def test_long_context_uses_long_context_rates(self):
        cost = estimate_openai_text_cost_usd(
            model="gpt-5.6-luna",
            usage={"input_tokens": 300000, "cached_input_tokens": 0, "output_tokens": 1000},
        )
        self.assertEqual(cost, Decimal("0.1218"))

    def test_unknown_model_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "no approved pricing"):
            estimate_openai_text_cost_usd(
                model="unknown-model",
                usage={"input_tokens": 1, "output_tokens": 1},
            )

    def test_metered_provider_reserves_then_records_actual(self):
        store = _Store()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            metered = MeteredPrimaryProvider(
                _Provider(),
                store=store,
                reserve_usd=Decimal("0.01"),
            )
            result = metered.execute(
                ModelRequest(task_id="task", objective="x", context="", run_id="run-1")
            )
        self.assertEqual(result.output, "ok")
        self.assertEqual(store.recorded[0]["operation"], "model_call_reserved")
        self.assertEqual(store.recorded[0]["estimated_cost"], 0.01)
        usage_id, update = store.updated[0]
        self.assertEqual(usage_id, "77")
        self.assertEqual(update["operation"], "model_call")
        self.assertEqual(update["estimated_cost"], 0.000302)
        self.assertEqual(update["metadata"]["input_tokens"], 1000)
        self.assertEqual(update["metadata"]["cached_input_tokens"], 100)

    def test_structured_credit_denial_is_recorded_as_pre_response_rejection(self):
        store = _Store()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            metered = MeteredPrimaryProvider(
                _CreditRejectedProvider(), store=store,
                reserve_usd=Decimal("0.50"),
            )
            with self.assertRaises(OpenAICreditBalanceRejected):
                metered.execute(ModelRequest(task_id="task", objective="x", context="", run_id="run-1"))
        self.assertEqual(len(store.recorded), 1)
        self.assertEqual(len(store.updated), 1)
        self.assertEqual(store.recorded[0]["operation"], "model_call_reserved")
        self.assertEqual(store.recorded[0]["estimated_cost"], 0.5)
        usage_id, update = store.updated[0]
        self.assertEqual(usage_id, "77")
        self.assertEqual(update["operation"], "model_call_rejected_credit_exhausted")
        self.assertEqual(update["estimated_cost"], 0.0)
        self.assertEqual(update["metadata"]["status"], "provider_rejected_before_response")
        self.assertEqual(update["metadata"]["http_status"], 429)
        self.assertEqual(update["metadata"]["error_code"], "credit_balance_exhausted")
        self.assertEqual(update["metadata"]["usage_observed"], False)

    def test_failed_provider_marks_cost_unknown(self):
        store = _Store()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            metered = MeteredPrimaryProvider(
                _FailingProvider(),
                store=store,
                reserve_usd=Decimal("0.01"),
            )
            with self.assertRaisesRegex(RuntimeError, "provider failed"):
                metered.execute(
                    ModelRequest(task_id="task", objective="x", context="", run_id="run-1")
                )
        self.assertEqual(len(store.recorded), 1)
        self.assertEqual(len(store.updated), 1)
        _, update = store.updated[0]
        self.assertEqual(update["operation"], "model_call_cost_unknown")
        self.assertIsNone(update["estimated_cost"])
        self.assertEqual(update["metadata"]["status"], "cost_unknown")

    def test_over_reserve_persists_actual_cost_before_failing(self):
        store = _Store()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            metered = MeteredPrimaryProvider(
                _Provider(),
                store=store,
                reserve_usd=Decimal("0.0001"),
            )
            with self.assertRaisesRegex(RuntimeError, "exceeded reserved cost"):
                metered.execute(
                    ModelRequest(task_id="task", objective="x", context="", run_id="run-1")
                )
        _, update = store.updated[0]
        self.assertEqual(update["operation"], "model_call_over_reserve")
        self.assertEqual(update["estimated_cost"], 0.000302)
        self.assertEqual(update["metadata"]["status"], "over_reserve")

    def test_missing_usage_marks_cost_unknown(self):
        class MissingUsageProvider:
            def execute(self, request):
                return ModelResult(
                    role=ModelRole.PRIMARY,
                    output="ok",
                    provider_ref="resp_missing",
                    usage={},
                    model="gpt-5.6-luna",
                )
        store = _Store()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            metered = MeteredPrimaryProvider(
                MissingUsageProvider(),
                store=store,
                reserve_usd=Decimal("0.01"),
            )
            with self.assertRaisesRegex(RuntimeError, "cannot be priced safely"):
                metered.execute(
                    ModelRequest(task_id="task", objective="x", context="", run_id="run-1")
                )
        _, update = store.updated[0]
        self.assertIsNone(update["estimated_cost"])
        self.assertEqual(update["metadata"]["status"], "cost_unknown")

    def test_failed_cost_admission_never_reserves_or_contacts_provider(self):
        store = _Store()
        provider = MagicMock()
        with patch("ai_product_factory.primary_cost_config.require_primary_cost_capacity",
                   side_effect=TimeoutError("verified preprovider ledger timeout")):
            with self.assertRaisesRegex(TimeoutError,"preprovider ledger timeout"):
                MeteredPrimaryProvider(provider,store=store).execute(
                    ModelRequest(task_id="task",objective="repair",context="",run_id="run-1")
                )
        self.assertEqual(store.recorded,[])
        self.assertEqual(store.updated,[])
        provider.execute.assert_not_called()

    def test_paid_request_requires_run_id(self):
        store = _Store()
        metered = MeteredPrimaryProvider(
            _Provider(),
            store=store,
            reserve_usd=Decimal("0.01"),
        )
        with self.assertRaisesRegex(ValueError, "requires run_id"):
            metered.execute(ModelRequest(task_id="task", objective="x", context=""))


if __name__ == "__main__":
    unittest.main()
