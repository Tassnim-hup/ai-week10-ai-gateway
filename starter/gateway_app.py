"""AI-Native Teams — gateway + routing for Week 10.

Two LLM tasks of different difficulty, both routed through ONE gateway function so you
can swap/route models in one place.

Uses LiteLLM (https://docs.litellm.ai) as an OpenAI-compatible gateway across providers.
Models and timeouts come from environment variables (see .env.example). No keys are
stored in this file.

Setup:
    pip install -r requirements.txt
    cp .env.example .env        # fill in only the keys your chosen providers need
    set -a; source .env; set +a
Run:
    python gateway_app.py
"""
import os
import time
from dataclasses import dataclass
from typing import Optional

import litellm

# --- Routing config (override with env vars; see .env.example) ---------------------
EASY_MODEL = os.environ.get("EASY_MODEL", "ollama/llama3.1:8b")        # cheap/fast, local = $0
HARD_MODEL = os.environ.get("HARD_MODEL", "openai/gpt-4o-mini")        # stronger, hosted (needs key)
FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "ollama/llama3.1:8b")  # used once if primary fails
TIMEOUT_S = float(os.environ.get("GATEWAY_TIMEOUT_S", "120"))


@dataclass
class CallResult:
    text: str
    requested_model: str      # model the router asked for
    served_by: str            # model that actually produced the text
    used_fallback: bool       # True if the primary failed and FALLBACK_MODEL answered
    primary_error: Optional[str]
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float           # from LiteLLM's cost table; 0.0 for local Ollama
    latency_s: float          # wall-clock time for the whole call_model() (incl. failed primary)


def _complete(model: str, prompt: str):
    """One raw LiteLLM call. Raises on any error. Returns (text, usage, cost)."""
    resp = litellm.completion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        timeout=TIMEOUT_S,
    )
    text = resp.choices[0].message.content.strip()
    usage = getattr(resp, "usage", None)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    try:
        cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
    except Exception:  # noqa: BLE001 - unknown model in cost table
        cost = 0.0
    return text, prompt_tokens, completion_tokens, cost


def call_model_detailed(model: str, prompt: str) -> CallResult:
    """Single choke point for all model calls. Tries `model` once; on error or timeout,
    tries FALLBACK_MODEL exactly once. The fallback is never itself retried or re-routed,
    so there is no loop: at most two attempts per request."""
    started = time.perf_counter()
    try:
        text, pt, ct, cost = _complete(model, prompt)
        return CallResult(text, model, model, False, None, pt, ct, cost,
                          time.perf_counter() - started)
    except Exception as primary_exc:  # noqa: BLE001 - any provider/timeout error
        primary_error = f"{type(primary_exc).__name__}: {str(primary_exc)[:200]}"
        if not FALLBACK_MODEL or FALLBACK_MODEL == model:
            raise
        try:
            text, pt, ct, cost = _complete(FALLBACK_MODEL, prompt)
        except Exception:
            # Fallback also failed: stop here, do not try anything else.
            raise
        return CallResult(text, model, FALLBACK_MODEL, True, primary_error, pt, ct, cost,
                          time.perf_counter() - started)


def call_model(model: str, prompt: str) -> str:
    return call_model_detailed(model, prompt).text


def route_model(task: str) -> str:
    """Task-aware routing: easy -> EASY_MODEL, hard -> HARD_MODEL."""
    if task == "easy":
        return EASY_MODEL
    if task == "hard":
        return HARD_MODEL
    raise ValueError(f"unknown task: {task!r}")


def run_route(task: str, prompt: str) -> CallResult:
    """Route a task and return full metadata (used by measure.py)."""
    return call_model_detailed(route_model(task), prompt)


def route(task: str, prompt: str) -> str:
    result = run_route(task, prompt)
    print(f"[{task}] requested={result.requested_model} served_by={result.served_by} "
          f"fallback={result.used_fallback} latency={result.latency_s:.2f}s")
    return result.text


# --- The two tasks -----------------------------------------------------------------
def classify_sentiment(review: str) -> str:  # EASY
    return route("easy", f"Reply with one word (positive/negative/neutral): {review}")


def explain_bug(code: str) -> str:  # HARD
    return route("hard", f"Explain the bug in this code and suggest a fix:\n{code}")


if __name__ == "__main__":
    print(classify_sentiment("This product totally changed my morning routine!"))
    print(explain_bug("def avg(xs): return sum(xs) / len(xs)  # crashes on []"))
