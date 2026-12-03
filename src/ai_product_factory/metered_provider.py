from __future__ import annotations

from decimal import Decimal
from typing import Protocol

from .model_executor import ModelProvider, ModelRequest, ModelResult
from .openai_costs import estimate_openai_text_cost_usd
from .openai_provider import OpenAICreditBalanceRejected
from .runtime_auth import RuntimeAuthResolver
from .supabase_store import SupabaseControlPlaneStore


class UsageStore(Protocol):
    def record_tool_usage(self, *, run_id: str, tool_family: str, operation: str | None = None, usage_units: float | None = None, estimated_cost: float | None = None, metadata: dict | None = None): ...
    def update_tool_usage(self, usage_id: str | int, *, operation: str | None = None, usage_units: float | None = None, estimated_cost: float | None = None, metadata: dict | None = None): ...


class MeteredPrimaryProvider:
    """Wraps a paid primary provider with a conservative pre-call reservation.

    The reservation is persisted before the provider call. If the call or final
    ledger update fails, the reservation remains as known spend, which is safer
    than silently losing paid usage from the Control Plane.
    """

    def __init__(
        self,
        provider: ModelProvider,
        *,
        store: UsageStore | None = None,
        reserve_usd: Decimal | None = None,
    ) -> None:
        self.provider = provider
        self.store = store
        self.reserve_usd = reserve_usd

    def execute(self, request: ModelRequest) -> ModelResult:
        if not request.run_id:
            raise ValueError("paid primary request requires run_id for cost ledger")
        store = self.store or SupabaseControlPlaneStore()
        if self.reserve_usd is not None:
            # Only the explicitly injected unit-test adapter bypasses the
            # network policy reader. Production constructs with no override.
            reserve_usd = self.reserve_usd
        else:
            from .primary_cost_config import require_primary_cost_capacity
            reserve_usd = require_primary_cost_capacity().reserve_usd
        if reserve_usd <= 0:
            raise ValueError("primary cost policy reservation must be positive")
        if request.visual_images:
            # GPT-5.6 Terra high-detail images: at most 2500 patches times
            # 1.2, priced at the documented input-token rate. UTF-8 bytes are
            # a conservative upper bound on prompt tokens; include schema.
            import json
            from .openai_provider import OpenAIResponsesProvider
            from .visual_image_input import MAX_VISUAL_PROMPT_BYTES
            from .models import Complexity
            if (not isinstance(self.provider, OpenAIResponsesProvider)
                    or self.provider.visual_review_enabled is not True
                    or self.provider.api_url != "https://api.openai.com/v1/responses"
                    or self.provider.policy.model_for(Complexity.MEDIUM) != "gpt-5.6-terra"
                    or request.output_schema is None or request.max_output_tokens is None):
                raise PermissionError("visual review provider/cost policy unavailable")
            text_bound = len(self.provider._render_prompt(request).encode()) + len(json.dumps(request.output_schema).encode()) + 2048
            if text_bound > MAX_VISUAL_PROMPT_BYTES:
                raise PermissionError("visual review prompt and schema exceed cost bound")
            input_bound = text_bound + len(request.visual_images) * 3000
            upper_cost = estimate_openai_text_cost_usd(model="gpt-5.6-terra", usage={
                "input_tokens": input_bound, "output_tokens": request.max_output_tokens,
            })
            if upper_cost > reserve_usd:
                raise PermissionError("visual review estimated upper cost exceeds persisted reservation")
        auth = RuntimeAuthResolver().resolve_primary_api()
        reservation = store.record_tool_usage(
            run_id=request.run_id,
            tool_family="openai",
            operation="model_call_reserved",
            usage_units=0,
            estimated_cost=float(reserve_usd),
            metadata={
                "status": "reserved",
                "auth_kind": auth.kind.value,
                "reserve_usd": str(reserve_usd),
            },
        )
        try:
            result = self.provider.execute(request)
        except OpenAICreditBalanceRejected as exc:
            # An exact, structured 429 credit denial contains no Responses
            # object or token usage. Preserve the refusal receipt alongside
            # a known-zero pre-response operation in the *same* usage record.
            # All ambiguous failures still remain cost_unknown/fail-closed.
            store.update_tool_usage(
                reservation.id,
                operation="model_call_rejected_credit_exhausted",
                usage_units=0,
                estimated_cost=0.0,
                metadata={
                    "status": "provider_rejected_before_response",
                    "provider": "openai",
                    "auth_kind": auth.kind.value,
                    "http_status": exc.http_status,
                    "error_code": exc.error_code,
                    "request_id": exc.request_id,
                    "reserve_usd": str(reserve_usd),
                    "usage_observed": False,
                    "cost_basis": "structured_http_429_without_responses_object",
                },
            )
            raise
        except Exception as exc:
            store.update_tool_usage(
                reservation.id,
                operation="model_call_cost_unknown",
                usage_units=0,
                estimated_cost=None,
                metadata={
                    "status": "cost_unknown",
                    "auth_kind": auth.kind.value,
                    "reserve_usd": str(reserve_usd),
                    "failure_type": type(exc).__name__,
                },
            )
            raise

        usage = result.usage or {}
        if not result.model or "input_tokens" not in usage or "output_tokens" not in usage:
            store.update_tool_usage(
                reservation.id,
                operation="model_call_cost_unknown",
                usage_units=float(usage.get("total_tokens", 0)),
                estimated_cost=None,
                metadata={
                    "status": "cost_unknown",
                    "provider": "openai",
                    "model": result.model,
                    "auth_kind": auth.kind.value,
                    "provider_ref": result.provider_ref,
                    "reserve_usd": str(reserve_usd),
                    "reason": "missing model identity or token usage",
                },
            )
            raise RuntimeError("paid provider result cannot be priced safely")

        try:
            cost = estimate_openai_text_cost_usd(model=result.model, usage=usage)
        except Exception as exc:
            store.update_tool_usage(
                reservation.id,
                operation="model_call_cost_unknown",
                usage_units=float(usage.get("total_tokens", 0)),
                estimated_cost=None,
                metadata={
                    "status": "cost_unknown",
                    "provider": "openai",
                    "model": result.model,
                    "auth_kind": auth.kind.value,
                    "provider_ref": result.provider_ref,
                    "reserve_usd": str(reserve_usd),
                    "failure_type": type(exc).__name__,
                },
            )
            raise

        total_tokens = float(usage.get("total_tokens", 0))
        metadata = {
            "provider": "openai",
            "model": result.model,
            "auth_kind": auth.kind.value,
            "provider_ref": result.provider_ref,
            "input_tokens": int(usage.get("input_tokens", 0)),
            "cached_input_tokens": int(usage.get("cached_input_tokens", 0)),
            "output_tokens": int(usage.get("output_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
            "reserve_usd": str(reserve_usd),
            "actual_cost_usd": str(cost),
        }
        if cost > reserve_usd:
            store.update_tool_usage(
                reservation.id,
                operation="model_call_over_reserve",
                usage_units=total_tokens,
                estimated_cost=float(cost),
                metadata={**metadata, "status": "over_reserve"},
            )
            raise RuntimeError(
                f"actual provider cost exceeded reserved cost: {cost} > {reserve_usd}"
            )

        store.update_tool_usage(
            reservation.id,
            operation="model_call",
            usage_units=total_tokens,
            estimated_cost=float(cost),
            metadata={**metadata, "status": "completed"},
        )
        return result
