"""Run 10 easy + 10 hard inputs through the router and record latency and cost per request.

Writes ../measurements/results.csv (one row per request). Latency is wall-clock time
measured with time.perf_counter() around the full gateway call (including a failed
primary attempt, if any). Cost comes from LiteLLM's cost table: 0.0 for local Ollama.
No hosted price is applied here; hosted reference prices live only in writeup.md.
"""
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gateway_app as g  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "measurements" / "inputs.json"
OUT = ROOT / "measurements" / "results.csv"

PROMPTS = {
    "easy": lambda x: f"Reply with one word (positive/negative/neutral): {x}",
    "hard": lambda x: f"Explain the bug in this code and suggest a fix:\n{x}",
}

FIELDS = ["run_id", "task", "requested_model", "served_by", "used_fallback", "primary_error",
          "latency_s", "prompt_tokens", "completion_tokens", "cost_usd", "cost_basis",
          "status", "output_preview"]


def main():
    data = json.loads(INPUTS.read_text())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    run_id = 0
    for task in ("easy", "hard"):
        for item in data[task]:
            run_id += 1
            status, row = "ok", {}
            try:
                r = g.run_route(task, PROMPTS[task](item))
                row = dict(requested_model=r.requested_model, served_by=r.served_by,
                           used_fallback=r.used_fallback, primary_error=r.primary_error or "",
                           latency_s=round(r.latency_s, 3), prompt_tokens=r.prompt_tokens,
                           completion_tokens=r.completion_tokens, cost_usd=round(r.cost_usd, 8),
                           output_preview=r.text[:60].replace("\n", " "))
            except Exception as exc:  # noqa: BLE001
                status = f"error: {type(exc).__name__}"
                row = dict(requested_model=g.route_model(task), served_by="none",
                           used_fallback=False, primary_error=str(exc)[:200], latency_s="",
                           prompt_tokens="", completion_tokens="", cost_usd="", output_preview="")
            row.update(run_id=run_id, task=task, status=status,
                       cost_basis="local ollama = $0 (LiteLLM table)" if str(row.get("served_by", "")).startswith("ollama") else "hosted: LiteLLM table (not used in this run)")
            rows.append(row)
            print(f"run {run_id:02d} {task} served_by={row['served_by']} "
                  f"fallback={row['used_fallback']} latency={row['latency_s']}s status={status}",
                  flush=True)
            # write incrementally so partial results survive an interruption
            with OUT.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS)
                w.writeheader()
                for rr in rows:
                    w.writerow({k: rr.get(k, "") for k in FIELDS})
    print("wrote", OUT)


if __name__ == "__main__":
    main()
