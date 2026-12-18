# Week 10 Writeup: Gateway, Routing and Cost

**Student: Tassnim ghellab — ID 2309115423**

## 1. Routing and fallback config

Implemented in `starter/gateway_app.py`. Models and the timeout come from environment variables. The template is `starter/.env.example` (placeholders only). `.env` is git-ignored.

Config used for the final measured run (set in `starter/.env`, read by `starter/measure.py`):

| Setting | Value | Meaning |
|---|---|---|
| `EASY_MODEL` | `ollama/llama3.2:3b` | Sentiment task (easy). Local Ollama, $0 |
| `HARD_MODEL` | `openai/gpt-4o-mini` | Bug-explanation task (hard). Hosted OpenAI |
| `FALLBACK_MODEL` | `ollama/llama3.2:3b` | Used once if the primary raises an error or times out |
| `GATEWAY_TIMEOUT_S` | `120` | Per-attempt timeout passed to LiteLLM |

Rules:
- `route("easy", ...)` calls `EASY_MODEL`. `route("hard", ...)` calls `HARD_MODEL`. Any other task name raises.
- `call_model_detailed()` tries the requested model once. On any exception (including timeout), it tries `FALLBACK_MODEL` once. The fallback goes through the raw `_complete()` helper, so it is never re-routed or retried. Maximum two attempts per request.
- If primary and fallback are the same model, the error is re-raised without a second attempt.

**Fallback test** (`starter/fallback_test.py`, output in `measurements/fallback_test.txt`): with an invalid primary id, the request was served by the fallback with `used_fallback=True`. With both ids invalid, the call raised after exactly two attempts. **Result: PASSED.**

**Measurement history (kept for transparency):**
- `measurements/results_run1_fallback_only.csv`: the first run, with only `llama3.1:8b` available. The hard route fell back to the local model because the hosted key was missing.
- `measurements/results_run2_fallback_equals_primary.csv`: the second run, with local models only. 6 of 10 hard requests timed out at 120 s. The fallback was the same model as the primary, so the code correctly skipped a same-model retry. That was a configuration error, and the fallback was changed in the next run.
- `measurements/results_run3_ollama_final.csv`: all-local run (easy on `llama3.2:3b`, hard on `llama3.1:8b`). All 20 requests succeeded at $0.
- `measurements/results.csv`: the **final run** (easy on `llama3.2:3b`, hard on `openai/gpt-4o-mini`). All 20 requests succeeded on the primary model, so the fallback was not used.

A misconfigured hosted run also happened. The `.env` file first held only the key, so `EASY_MODEL` fell back to its default (`llama3.1:8b`). The `served_by` column showed this, and that run was discarded. The final run uses the corrected `.env`.

## 2. Measurement results (final run)

Method: `starter/measure.py` ran 10 sentiment reviews (easy) and 10 buggy snippets (hard). Inputs are in `measurements/inputs.json`. Latency is wall-clock time from `time.perf_counter()` around the full gateway call. Cost comes from LiteLLM's cost table. Raw rows are in `measurements/results.csv`.

| Route | Model served | n | OK | Fallback used | Latency mean (s) | Latency median (s) | Latency min-max (s) | Avg prompt tok | Avg completion tok | Cost / request (LiteLLM table) |
|---|---|---|---|---|---|---|---|---|---|---|
| easy | ollama/llama3.2:3b | 10 | 10 | 0/10 | 0.69 | 0.15 | 0.12-5.62 | 50.2 | 2.2 | $0.00 |
| hard | openai/gpt-4o-mini | 10 | 10 | 0/10 | 5.28 | 5.64 | 3.35-6.90 | 52.6 | 307.8 | $0.00019 |

Per-run data (hard route, hosted):

| run | task | served_by | fallback | latency (s) | prompt tok | completion tok | cost (USD) |
|---|---|---|---|---|---|---|---|
| 11 | hard | openai/gpt-4o-mini | False | 4.38 | 35 | 263 | 0.000163 |
| 12 | hard | openai/gpt-4o-mini | False | 5.79 | 71 | 368 | 0.000231 |
| 13 | hard | openai/gpt-4o-mini | False | 3.40 | 60 | 175 | 0.000114 |
| 14 | hard | openai/gpt-4o-mini | False | 6.45 | 39 | 422 | 0.000259 |
| 15 | hard | openai/gpt-4o-mini | False | 6.01 | 52 | 349 | 0.000217 |
| 16 | hard | openai/gpt-4o-mini | False | 6.90 | 51 | 425 | 0.000263 |
| 17 | hard | openai/gpt-4o-mini | False | 5.85 | 65 | 400 | 0.000250 |
| 18 | hard | openai/gpt-4o-mini | False | 5.50 | 48 | 208 | 0.000132 |
| 19 | hard | openai/gpt-4o-mini | False | 5.14 | 55 | 294 | 0.000185 |
| 20 | hard | openai/gpt-4o-mini | False | 3.35 | 50 | 174 | 0.000112 |

The easy route ran on the local 3B model in every run (`served_by` = `ollama/llama3.2:3b`, cost $0). The first easy call (run 1, 5.62 s) includes model warm-up. The other easy calls took 0.12 to 0.18 s.

**Comparison with the all-local run (`results_run3_ollama_final.csv`):** the hard route on the local 8B model took 21 to 67 s (median 42 s) and cost $0. On gpt-4o-mini it took 3.4 to 6.9 s (median 5.6 s) and cost about $0.00019 per request.

## 3. Recommended routing policy and projected savings

**Policy:** send short, single-label tasks (sentiment) to the small local model at $0. Send multi-step reasoning (bug explanation) to the hosted model, which is much faster than the local 8B model in this run. Keep one fallback for errors and timeouts. Log `served_by` and `used_fallback` on every call, so routing and fallback rates are visible. Set the timeout per task.

**Projected savings (estimate):** the comparison is "always use the hosted model for both tasks" vs. this routing. Assumptions:
- Hard cost per request is the measured LiteLLM value from this run: $0.00019257 on average.
- Easy cost on gpt-4o-mini is not measured, because the easy route ran locally. It is estimated from the measured easy token counts (50.2 prompt, 2.4 completion) and the reference price below.
- Reference price for gpt-4o-mini: $0.15 per 1M input tokens and $0.60 per 1M output tokens. This is a list-price reference recalled by the author, **not verified in this run**. Check the provider's current pricing page before relying on it.
- Local requests cost $0 in this table. Hardware and electricity are not counted.

| Workload mix (easy share) | Always-hosted cost per 1,000 req | Routed cost per 1,000 req | Savings |
|---|---|---|---|
| 50% easy / 50% hard | $0.1008 | $0.0963 | 4.5% |
| 80% easy / 20% hard | $0.0457 | $0.0385 | 15.7% |
| 90% easy / 10% hard | $0.0273 | $0.0193 | 29.5% |

Reading: the hosted hard route is the main cost, so savings depend on the easy share. Quality was not measured, so this policy is recommended on cost and latency grounds only. Before moving hard traffic to a cheaper model, run a quality check on the hard inputs.

## 4. NOT DONE

- No quality or accuracy scoring of outputs. Outputs were checked only for whether they were returned.
- The hosted cost comes from LiteLLM's price table, not from the provider's invoice. Check against the OpenAI billing page.
- Easy on gpt-4o-mini was not run, so its cost is an estimate.
- Commit and push of these updated measurements are pending the student's approval.

## 5. What I learned treating model calls as team infrastructure

Putting every model call behind one function made routing and fallback a small change, and it made silent failures visible. Two runs were wrong in ways the code did not report as errors. In the first, the hard route used a local model because the hosted key was missing, and only the `served_by` and `used_fallback` columns showed it. In the second, the `.env` file was missing the easy-route setting, so the easy route used the 8B model without any error. The `served_by` column caught both. A fallback is only useful if it is a different model: with the same model as fallback, six requests timed out and nothing recovered them. Latency is a property of the whole path, not just the model name. The local 8B model took 21 to 67 s on code explanations, while the hosted model took 3 to 7 s. So timeouts and fallbacks have to be set per task. Finally, cost estimates are only as good as the measured token counts behind them, so logging must capture usage on every call.
