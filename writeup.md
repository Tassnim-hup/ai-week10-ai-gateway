# Week 10 Writeup: Gateway, Routing and Cost

**Student: Tassnim ghellab — ID 2309115423**

## 1. Routing and fallback config

Implemented in `starter/gateway_app.py`. Models and the timeout come from environment variables. The template is `starter/.env.example` (placeholders only). `.env` is git-ignored.

Config used for the measured run (set as environment variables for `starter/measure.py`):

| Setting | Value | Meaning |
|---|---|---|
| `EASY_MODEL` | `ollama/llama3.2:3b` | Sentiment task (easy). Local Ollama, $0 |
| `HARD_MODEL` | `ollama/llama3.1:8b` | Bug-explanation task (hard). Local Ollama, $0 |
| `FALLBACK_MODEL` | `ollama/llama3.2:3b` | Used once if the primary raises an error or times out |
| `GATEWAY_TIMEOUT_S` | `120` | Per-attempt timeout passed to LiteLLM |

A hosted hard model (`openai/gpt-4o-mini`) is supported by the same code. It needs `OPENAI_API_KEY` in `.env`, and it was **not** measured (see section 4).

Rules:
- `route("easy", ...)` calls `EASY_MODEL`. `route("hard", ...)` calls `HARD_MODEL`. Any other task name raises.
- `call_model_detailed()` tries the requested model once. On any exception (including timeout), it tries `FALLBACK_MODEL` once. The fallback goes through the raw `_complete()` helper, so it is never re-routed or retried. Maximum two attempts per request.
- If primary and fallback are the same model, the error is re-raised without a second attempt.

**Fallback test** (`starter/fallback_test.py`, output in `measurements/fallback_test.txt`): with an invalid primary id, the request was served by the fallback with `used_fallback=True`. With both ids invalid, the call raised after exactly two attempts. **Result: PASSED.**

**Measurement history (kept for transparency):**
- `measurements/results_run1_fallback_only.csv`: the first run, with only `llama3.1:8b` available, so the hard route fell back to the local model.
- `measurements/results_run2_fallback_equals_primary.csv`: the second run, with a second local model. 6 of 10 hard requests timed out at 120 s. The fallback did not help because the fallback was the same model as the primary, and the code correctly skips a same-model retry. That is a configuration error, and it is the reason the fallback was changed in the run below.
- `measurements/results.csv`: the final run, with a different fallback model. All 20 requests succeeded on the primary model, so the fallback was not used. Fallback behaviour is covered by the test above.

## 2. Measurement results (final run)

Method: `starter/measure.py` ran 10 sentiment reviews (easy) and 10 buggy snippets (hard). Inputs are in `measurements/inputs.json`. Latency is wall-clock time from `time.perf_counter()` around the full gateway call. Cost comes from LiteLLM's cost table, which is $0 for local Ollama. Raw rows are in `measurements/results.csv`.

| Route | Model served | n | OK | Fallback used | Latency mean (s) | Latency median (s) | Latency min-max (s) | Avg prompt tok | Avg completion tok | Cost / request (measured) |
|---|---|---|---|---|---|---|---|---|---|---|
| easy | ollama/llama3.2:3b | 10 | 10 | 0/10 | 0.64 | 0.15 | 0.12-5.06 | 50.2 | 2.4 | $0.00 |
| hard | ollama/llama3.1:8b | 10 | 10 | 0/10 | 46.63 | 41.96 | 21.47-67.37 | 59.8 | 384.0 | $0.00 |

Per-run data:

| run | task | served_by | fallback | latency (s) | prompt tok | completion tok | cost (USD) |
|---|---|---|---|---|---|---|---|
| 1 | easy | ollama/llama3.2:3b | False | 5.06 | 47 | 2 | 0.0 |
| 2 | easy | ollama/llama3.2:3b | False | 0.12 | 49 | 2 | 0.0 |
| 3 | easy | ollama/llama3.2:3b | False | 0.15 | 49 | 3 | 0.0 |
| 4 | easy | ollama/llama3.2:3b | False | 0.12 | 49 | 2 | 0.0 |
| 5 | easy | ollama/llama3.2:3b | False | 0.12 | 49 | 2 | 0.0 |
| 6 | easy | ollama/llama3.2:3b | False | 0.12 | 48 | 2 | 0.0 |
| 7 | easy | ollama/llama3.2:3b | False | 0.18 | 52 | 3 | 0.0 |
| 8 | easy | ollama/llama3.2:3b | False | 0.18 | 51 | 3 | 0.0 |
| 9 | easy | ollama/llama3.2:3b | False | 0.15 | 54 | 2 | 0.0 |
| 10 | easy | ollama/llama3.2:3b | False | 0.17 | 54 | 3 | 0.0 |
| 11 | hard | ollama/llama3.1:8b | False | 46.52 | 42 | 261 | 0.0 |
| 12 | hard | ollama/llama3.1:8b | False | 67.37 | 78 | 374 | 0.0 |
| 13 | hard | ollama/llama3.1:8b | False | 56.63 | 68 | 339 | 0.0 |
| 14 | hard | ollama/llama3.1:8b | False | 21.47 | 46 | 293 | 0.0 |
| 15 | hard | ollama/llama3.1:8b | False | 37.39 | 59 | 526 | 0.0 |
| 16 | hard | ollama/llama3.1:8b | False | 37.15 | 58 | 425 | 0.0 |
| 17 | hard | ollama/llama3.1:8b | False | 66.02 | 72 | 467 | 0.0 |
| 18 | hard | ollama/llama3.1:8b | False | 62.29 | 55 | 454 | 0.0 |
| 19 | hard | ollama/llama3.1:8b | False | 35.51 | 62 | 305 | 0.0 |
| 20 | hard | ollama/llama3.1:8b | False | 35.91 | 58 | 396 | 0.0 |

The first easy call (run 1, 5.06 s) includes model warm-up. The other easy calls took 0.12 to 0.18 s.

## 3. Recommended routing policy and projected savings

**Policy:** send short, single-label tasks (sentiment) to the small model. Send multi-step reasoning (bug explanation) to the stronger model. Keep one fallback for errors and timeouts. Log `served_by` and `used_fallback` on every call, so routing and fallback rates are visible. Set the timeout per task. A 120 s limit was too short for the 8B model on some code prompts (run 2), so a longer timeout or a faster hard model is needed for that route.

**Projected savings (estimate, not measured):** the comparison is "always use the strong model" vs. this routing. Assumptions:
- Token counts are the measured averages from this run: easy 50.2 prompt / 2.4 completion; hard 59.8 prompt / 384.0 completion. A hosted model would produce different output lengths.
- Reference price for gpt-4o-mini: $0.15 per 1M input tokens and $0.60 per 1M output tokens. This is a list-price reference recalled by the author, **not verified in this run**. Check the provider's current pricing page before relying on it.
- Local requests cost $0 in this table. Hardware and electricity are not counted.

Per-request costs at the reference prices: easy on gpt-4o-mini = $0.0000090; hard on gpt-4o-mini = $0.0002394.

| Workload mix (easy share) | Always-strong cost per 1,000 req | Routed cost per 1,000 req | Savings |
|---|---|---|---|
| 50% easy / 50% hard | $0.1242 | $0.1197 | 3.6% |
| 80% easy / 20% hard | $0.0550 | $0.0479 | 13.0% |
| 90% easy / 10% hard | $0.0320 | $0.0239 | 25.2% |

Reading: almost all hosted cost sits in the hard route, so savings depend on the easy share. Quality was not measured, so this policy is recommended on cost grounds only. Before moving hard traffic to a cheaper model, run a quality check on the hard inputs.

## 4. NOT DONE

- **Hosted hard-route comparison (gpt-4o-mini) was not measured.** No OpenAI key was available to the agent. The student must add `OPENAI_API_KEY` in `.env` and run `starter/measure.py` with `HARD_MODEL=openai/gpt-4o-mini` to get that comparison. The projection in section 3 is an estimate and uses an unverified reference price.
- No quality or accuracy scoring of outputs. Outputs were checked only for whether they were returned.
- The `writeup.md` and measurements changed after the first push. Commit and push again before submission.

## 5. What I learned treating model calls as team infrastructure

Putting every model call behind one function made routing and fallback a small change, and it made a silent failure visible. The first hard run quietly used a local model because the hosted key was missing, and only the `served_by` and `used_fallback` columns showed it. The second run showed that a fallback is only useful if it is a different model. With the same model as fallback, six requests timed out and nothing recovered them. Latency is a property of the whole path, not just the model name: the 3B model answered in about 0.15 s, and the 8B model took 21 to 67 s on code explanations. So timeouts and fallbacks have to be set per task. Finally, cost estimates are only as good as the measured token counts behind them, so logging must capture usage on every call.
