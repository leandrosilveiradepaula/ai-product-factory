from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from .models import ExecutionRoute
from .visual_image_input import VisualImageInput, require_image_batch, MAX_VISUAL_OUTPUT_TOKENS, MAX_VISUAL_PROMPT_BYTES


class ModelRole(StrEnum):
    PRIMARY = "primary"
    CODEX = "codex"


@dataclass(frozen=True)
class ModelRequest:
    task_id: str
    objective: str
    context: str
    run_id: str | None = None
    acceptance_criteria: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    output_schema: dict | None = None
    max_output_tokens: int | None = None
    visual_images: tuple[VisualImageInput, ...] = field(default=(), repr=False)

    def __post_init__(self):
        limit = self.max_output_tokens
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("model request output limit must be a positive integer")
        if self.visual_images:
            require_image_batch(self.visual_images)
            if (limit is None or limit > MAX_VISUAL_OUTPUT_TOKENS
                    or len((self.objective + self.context).encode()) > MAX_VISUAL_PROMPT_BYTES):
                raise ValueError("visual review request exceeds bounded token policy")


@dataclass(frozen=True)
class ModelResult:
    role: ModelRole
    output: str
    provider_ref: str | None = None
    usage: dict[str, float] | None = None
    model: str | None = None
    output_limit_reached: bool = False
    output_truncated: bool = False


class ModelProvider(Protocol):
    def execute(self, request: ModelRequest) -> ModelResult: ...


@dataclass(frozen=True)
class ModelBudget:
    max_primary_calls_per_task: int = 6
    max_codex_calls_per_task: int = 1


class ModelExecutor:
    """Provider-neutral model routing with explicit per-task call budgets."""

    def __init__(
        self,
        *,
        primary: ModelProvider,
        codex: ModelProvider | None = None,
        budget: ModelBudget | None = None,
    ) -> None:
        self.primary = primary
        self.codex = codex
        self._uses_default_budget = budget is None
        self.budget = budget or ModelBudget()
        self._calls: dict[tuple[str, ModelRole], int] = {}

    def _consume(self, task_id: str, role: ModelRole) -> None:
        key = (task_id, role)
        used = self._calls.get(key, 0)
        limit = (
            self.budget.max_codex_calls_per_task
            if role == ModelRole.CODEX
            else self.budget.max_primary_calls_per_task
        )
        if used >= limit:
            raise RuntimeError(f"{role.value} call budget exhausted for task {task_id}")
        self._calls[key] = used + 1

    def execute(self, route: ExecutionRoute, request: ModelRequest) -> ModelResult:
        if route == ExecutionRoute.CODEX:
            if self.codex is None:
                raise RuntimeError("Codex provider is not configured")
            self._consume(request.task_id, ModelRole.CODEX)
            result = self.codex.execute(request)
            if result.role != ModelRole.CODEX:
                raise ValueError("Codex provider returned wrong role")
            return result

        self._consume(request.task_id, ModelRole.PRIMARY)
        result = self.primary.execute(request)
        if result.role != ModelRole.PRIMARY:
            raise ValueError("primary provider returned wrong role")
        return result

    @property
    def uses_default_budget(self) -> bool:
        return self._uses_default_budget

    @property
    def has_started(self) -> bool:
        return bool(self._calls)

    def calls_used(self, task_id: str, role: ModelRole) -> int:
        return self._calls.get((task_id, role), 0)
