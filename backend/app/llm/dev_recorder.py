import hashlib
import json
import logging
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from app.config import Settings

logger = logging.getLogger("pb.dev_recorder")


class BudgetExceededError(RuntimeError):
    """Raised when a per-run API call cap is reached."""


class RunCallBudget:
    """Thread-safe per-run call counter & hard cap enforcer."""

    def __init__(self, *, max_tavily: int, max_firecrawl: int, max_llm: int) -> None:
        self._lock = threading.Lock()
        self.max_tavily = max_tavily
        self.max_firecrawl = max_firecrawl
        self.max_llm = max_llm
        self.tavily_calls = 0
        self.firecrawl_calls = 0
        self.llm_calls = 0
        self.grounded_calls = 0
        self.embedding_calls = 0

    def reserve(self, kind: str) -> None:
        with self._lock:
            if kind == "tavily":
                if self.tavily_calls >= self.max_tavily:
                    raise BudgetExceededError(
                        f"Per-run Tavily cap reached ({self.max_tavily})"
                    )
                self.tavily_calls += 1
            elif kind == "firecrawl":
                if self.firecrawl_calls >= self.max_firecrawl:
                    raise BudgetExceededError(
                        f"Per-run Firecrawl cap reached ({self.max_firecrawl})"
                    )
                self.firecrawl_calls += 1
            elif kind in ("llm", "grounded"):
                if self.llm_calls >= self.max_llm:
                    raise BudgetExceededError(
                        f"Per-run LLM cap reached ({self.max_llm})"
                    )
                self.llm_calls += 1
                if kind == "grounded":
                    self.grounded_calls += 1
            elif kind == "embedding":
                if self.llm_calls >= self.max_llm:
                    raise BudgetExceededError(
                        f"Per-run LLM/embedding cap reached ({self.max_llm})"
                    )
                self.embedding_calls += 1

    def summary(self) -> dict[str, int]:
        with self._lock:
            return {
                "tavily_calls": self.tavily_calls,
                "firecrawl_calls": self.firecrawl_calls,
                "llm_calls": self.llm_calls,
                "grounded_calls": self.grounded_calls,
                "embedding_calls": self.embedding_calls,
            }


_budget_local = threading.local()
_active_budget_lock = threading.Lock()


def get_run_budget() -> RunCallBudget | None:
    return getattr(_budget_local, "budget", None)


@contextmanager
def use_run_budget(budget: RunCallBudget | None):
    """Temporarily bind an existing RunCallBudget (e.g. inside a worker thread)."""
    prev = getattr(_budget_local, "budget", None)
    _budget_local.budget = budget
    try:
        yield
    finally:
        _budget_local.budget = prev


@contextmanager
def run_budget_context(settings: Settings):
    """Attach a RunCallBudget to the current thread (and log usage on exit)."""
    budget = RunCallBudget(
        max_tavily=max(0, settings.max_tavily_calls_per_run),
        max_firecrawl=max(0, settings.max_firecrawl_calls_per_run),
        max_llm=max(0, settings.max_llm_calls_per_run),
    )
    prev = getattr(_budget_local, "budget", None)
    _budget_local.budget = budget
    try:
        yield budget
    finally:
        _budget_local.budget = prev
        logger.info("Run credits/calls used: %s", budget.summary())


def _recordings_root(settings: Settings) -> Path:
    p = Path(settings.dev_recordings_dir)
    if p.is_absolute():
        return p
    backend_dir = Path(__file__).resolve().parents[2]
    return backend_dir / p


def compute_request_hash(kind: str, request_spec: dict[str, Any]) -> str:
    """Deterministic SHA-256 hash of request_spec (no API keys, no PII in filename)."""
    canonical = json.dumps({"kind": kind, "spec": request_spec}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def record_or_replay(
    *,
    kind: str,
    request_spec: dict[str, Any],
    settings: Settings,
    live_fn: Callable[[], Any],
    on_missing_error: type[Exception] = RuntimeError,
) -> Any:
    """
    Wrap an external API call according to DEV_API_MODE (live | record | replay | off).
    - Checks per-run RunCallBudget if active on the current thread.
    - In 'replay' mode, never calls live_fn; raises on_missing_error if fixture is absent.
    - In 'record' mode, calls live_fn and stores only the response under a hash filename.
    """
    budget = get_run_budget()
    if budget is not None:
        try:
            budget.reserve(kind)
        except BudgetExceededError as exc:
            raise on_missing_error(str(exc)) from exc

    mode = (settings.dev_api_mode or "off").strip().lower()
    if mode in ("off", "live"):
        return live_fn()

    digest = compute_request_hash(kind, request_spec)
    rec_dir = _recordings_root(settings)
    rec_file = rec_dir / f"{kind}_{digest}.json"

    if mode == "replay":
        if not rec_file.exists():
            raise on_missing_error(
                f"DEV_API_MODE=replay: missing recording for {kind} ({digest})"
            )
        payload = json.loads(rec_file.read_text(encoding="utf-8"))
        return payload["response"]

    if mode == "record":
        result = live_fn()
        rec_dir.mkdir(parents=True, exist_ok=True)
        rec_file.write_text(
            json.dumps({"kind": kind, "response": result}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return result

    return live_fn()
