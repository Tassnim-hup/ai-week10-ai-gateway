# Week 10 Writeup: Gateway, Routing and Cost

**Student: Tassnim ghellab — ID 2309115423**

## 1. Routing and fallback config

Implemented in `starter/gateway_app.py`. All models and the timeout come from environment variables (template: `starter/.env.example`, which holds placeholders only; `.env` is git-ignored). No keys are stored in code or in this writeup.

| Setting | Value used in this run | Meaning |
|---|---|---|
| `EASY_MODEL` | `ollama/llama3.1:8b` | Sentiment task (easy). Local Ollama, $0 |
| `HARD_MODEL` | `openai/gpt-4o-mini` (env) | Bug-explanation task (hard). Hosted; needs `OPENAI_API_KEY`, which was not available here |
| `FALLBACK_MODEL` | `ollama/llama3.1:8b` | Used once if the primary raises an error or times out |
| `GATEWAY_TIMEOUT_S` | `120` | Per-attempt timeout passed to LiteLLM |

Rules:
- `route("easy", ...)` calls `EASY_MODEL`; `route("hard", ...)` calls `HARD_MODEL`; any other task name raises.
- `call_model_detailed()` tries the requested model once. On any exception (including timeout), it tries `FALLBACK_MODEL` once. The fallback is called through the raw `_complete()` helper, so it is never re-routed or retried. Maximum two attempts per request.
- If primary and fallback are the same model, the error is re-raised without a second attempt.

**Fallback test** (`starter/fallback_test.py`, output in `measurements/fallback_test.txt`): the primary was set to the invalid id `ollama/this-model-does-not-exist:0b`. The request was served by `ollama/llama3.1:8b` with `used_fallback=True` (primary error: `NotFoundError`). A second check set both primary and fallback to invalid ids: the call raised after exactly two attempts, so there is no loop. **Result: PASSED.**

**Honesty note on the hard route.** Only one model exists locally (`ollama list` shows `llama3.1:8b`). The hard route could not use a different model here. The HARD_MODEL call failed immediately with `Missing credentials` (no OpenAI key), so every hard request in the measurement was served by the local fallback. The hard-route rows below therefore measure the fallback path on llama3.1:8b, **not** gpt-4o-mini. No hard-model numbers were invented.

## 2. Measurement results

Method: `starter/measure.py` ran 10 sentiment reviews (easy) and 10 buggy snippets (hard), inputs in `measurements/inputs.json`. Latency was measured with `time.perf_counter()` around the full gateway call (including the failed primary attempt, which took about 0.3 s, so it is negligible). Cost comes from LiteLLM's cost table, which is $0 for local Ollama. Raw rows are in `measurements/results.csv`. The Ollama server was already running and the model was resident in memory for the measured runs; the first-ever smoke call took more than 60 s and timed out, which is why the timeout is set to 120 s.

Summary per route:

| Route | Requested model | Served by | Fallback used | n | Latency mean (s) | Latency median (s) | Latency min-max (s) | Avg prompt tok | Avg completion tok | Cost / request (measured, local) |
|---|---|---|---|---|---|---|---|---|---|---|
| easy | ollama/llama3.1:8b (EASY_MODEL) | ollama/llama3.1:8b | 0/10 | 10 | 2.00 | 0.73 | 0.46-8.88 | 35.2 | 2.3 | $0.00 |
| hard | openai/gpt-4o-mini (HARD_MODEL, no key) | ollama/llama3.1:8b | 10/10 | 10 | 48.65 | 42.11 | 25.94-91.14 | 59.8 | 374.5 | $0.00 |

Per-run raw data (from measurements/results.csv):

| run | task | served_by | fallback | latency (s) | prompt tok | completion tok | cost (USD) |
|---|---|---|---|---|---|---|---|
| 1 | easy | ollama/llama3.1:8b | False | 8.883 | 32 | 2 | 0.0 |
| 2 | easy | ollama/llama3.1:8b | False | 2.827 | 34 | 2 | 0.0 |
| 3 | easy | ollama/llama3.1:8b | False | 3.504 | 34 | 2 | 0.0 |
| 4 | easy | ollama/llama3.1:8b | False | 0.946 | 34 | 3 | 0.0 |
| 5 | easy | ollama/llama3.1:8b | False | 0.656 | 34 | 3 | 0.0 |
| 6 | easy | ollama/llama3.1:8b | False | 0.459 | 33 | 2 | 0.0 |
| 7 | easy | ollama/llama3.1:8b | False | 0.737 | 37 | 2 | 0.0 |
| 8 | easy | ollama/llama3.1:8b | False | 0.659 | 36 | 2 | 0.0 |
| 9 | easy | ollama/llama3.1:8b | False | 0.632 | 39 | 3 | 0.0 |
| 10 | easy | ollama/llama3.1:8b | False | 0.724 | 39 | 2 | 0.0 |
| 11 | hard | ollama/llama3.1:8b | True | 76.864 | 42 | 288 | 0.0 |
| 12 | hard | ollama/llama3.1:8b | True | 91.136 | 78 | 335 | 0.0 |
| 13 | hard | ollama/llama3.1:8b | True | 43.533 | 68 | 338 | 0.0 |
| 14 | hard | ollama/llama3.1:8b | True | 36.333 | 46 | 394 | 0.0 |
| 15 | hard | ollama/llama3.1:8b | True | 51.443 | 59 | 598 | 0.0 |
| 16 | hard | ollama/llama3.1:8b | True | 25.937 | 58 | 280 | 0.0 |
| 17 | hard | ollama/llama3.1:8b | True | 37.31 | 72 | 386 | 0.0 |
| 18 | hard | ollama/llama3.1:8b | True | 40.69 | 55 | 379 | 0.0 |
| 19 | hard | ollama/llama3.1:8b | True | 38.949 | 62 | 364 | 0.0 |
| 20 | hard | ollama/llama3.1:8b | True | 44.292 | 58 | 383 | 0.0 |


Note: the hard-route latency column includes a failed OpenAI attempt (about 0.3 s), so it reflects the local fallback model only.

## 3. Recommended routing policy and projected savings

**Policy:** send sentiment-style, short, single-label tasks to the small local model (`EASY_MODEL`). Send multi-step reasoning such as bug explanation to the stronger hosted model (`HARD_MODEL`). Keep one local fallback for outages, and log `served_by` and `used_fallback` on every call so fallback rates are visible.

**Projected savings (estimate, not measured):** the comparison is "always use the strong hosted model" vs. this routing. Assumptions:
- Token counts are the measured averages from this run: easy 35.2 prompt / 2.3 completion; hard 59.8 prompt / 374.5 completion. A hosted model would produce different output lengths, so this is an assumption.
- Reference hosted price for gpt-4o-mini: $0.15 per 1M input tokens and $0.60 per 1M output tokens. This is a list-price reference recalled by the author, **not verified in this run and not measured**. Check the provider's current pricing page before relying on it.
- Easy requests routed to local Ollama cost $0. The local model's own cost is not counted here (it is electricity and hardware).

Per-request costs at the reference prices: easy on gpt-4o-mini = $0.0000067; hard on gpt-4o-mini = $0.0002337.

| Workload mix (easy share) | Always-strong cost per 1,000 req | Routed cost per 1,000 req | Savings |
|---|---|---|---|
| 50% easy / 50% hard | $0.1202 | $0.1168 | 2.8% |
| 80% easy / 20% hard | $0.0521 | $0.0467 | 10.2% |
| 90% easy / 10% hard | $0.0294 | $0.0234 | 20.4% |

Reading: with these token counts, almost all of the hosted cost is in the hard route, so savings depend mostly on how much traffic is easy. The projection shows that routing easy traffic to a local model saves little per request in absolute terms, but the percentage grows with easy share. Quality was not measured, so this policy is recommended on cost grounds only. Before cutting hard traffic to a cheaper hosted model, run a quality check on the hard inputs.

## 4. NOT DONE

- **Hard-route comparison against a hosted model was not measured.** No provider key was available to the agent, so `gpt-4o-mini` was never called. The hard rows above are the local fallback, and the projection in section 3 uses an unverified reference price. The student must add their own `OPENAI_API_KEY` in `.env` and rerun `starter/measure.py` to get a real hosted comparison.
- No quality or accuracy scoring of outputs was done. The outputs were only inspected for whether they were returned.
- The GitHub push and repository link were not done. Nothing was pushed.
- No larger models were pulled. Only `llama3.1:8b` is available locally.

## 5. What I learned treating model calls as team infrastructure

Putting every model call behind one function made the fallback and routing a one-line change, and it made a silent failure visible: the "hard" route quietly ran on the local model because the hosted key was missing, and only the `served_by` and `used_fallback` columns revealed it. Latency is a property of the whole path, not the model name: the local 8B model had a median of 0.73 s on short sentiment prompts (first call 8.9 s) but 26 to 91 s on code explanations, so a timeout and a fallback policy have to be set per task. Cost estimates are only as good as the measured token counts behind them, so the logging has to capture usage on every call. Finally, a fallback is only safe if it is bounded: one retry and a re-raise stop an outage from becoming a loop.
