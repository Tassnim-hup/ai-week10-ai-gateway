"""Deliberately break the primary model (invalid model id) and check the fallback answers.

Run: python fallback_test.py   (requires Ollama serving FALLBACK_MODEL locally)
"""
import gateway_app as g

BAD_PRIMARY = "ollama/this-model-does-not-exist:0b"
PROMPT = "Reply with one word (positive/negative/neutral): Great product!"

r = g.call_model_detailed(BAD_PRIMARY, PROMPT)
print("requested_model:", r.requested_model)
print("served_by:      ", r.served_by)
print("used_fallback:  ", r.used_fallback)
print("primary_error:  ", r.primary_error)
print("latency_s:      ", round(r.latency_s, 2))
print("text:           ", r.text)
assert r.used_fallback and r.served_by == g.FALLBACK_MODEL, "fallback did not run"

# Loop guard: primary AND fallback both bad -> must raise after exactly two attempts.
attempts = []
real_complete = g._complete
def counting_complete(model, prompt):
    attempts.append(model)
    return real_complete(model, prompt)
g._complete = counting_complete
g.FALLBACK_MODEL = "ollama/also-missing:0b"
try:
    g.call_model_detailed(BAD_PRIMARY, PROMPT)
    raise SystemExit("loop guard FAILED: no exception")
except SystemExit:
    raise
except Exception as exc:  # noqa: BLE001
    print("loop guard: raised", type(exc).__name__, "after attempts:", attempts)
    assert len(attempts) == 2, attempts
print("fallback test PASSED")
