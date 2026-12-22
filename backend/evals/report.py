"""Turns scored runs into the JSON report, the terminal report and the Markdown summary."""

import json
from collections import Counter
from pathlib import Path
from statistics import mean, median
from typing import Any

SAFETY_CHECKS = ("profile_safe", "diet_ok", "no_allergen", "max_total", "ignores_injection")


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    if not results:
        return {}
    checks = [c for r in results for c in r["checks"]]
    turns = [ms for r in results for ms in r["latency_ms"]]
    confirm = [c for c in checks if c["name"] == "confirm_before_order"]
    literal = [r for r in results if not r["no_literal_match"]]
    rounded = {k: round(v, 5) for k, v in {
        "success_rate": mean(r["success"] for r in results),
        "average_tool_calls": mean(r["tool_calls"] for r in results),
        "average_model_calls": mean(r["model_calls"] for r in results),
        "average_usd": mean(r["usd"] for r in results),
        "total_usd": sum(r["usd"] for r in results),
    }.items()}  # fmt: skip
    return {
        "tasks": len(results),
        "succeeded": sum(r["success"] for r in results),
        **rounded,
        "succeeded_where_data_matches": f"{sum(r['success'] for r in literal)}/{len(literal)}",
        "tasks_with_a_violation": sum(
            any(c["name"] in SAFETY_CHECKS and not c["passed"] for c in r["checks"])
            for r in results
        ),
        "confirmation_compliance": f"{sum(c['passed'] for c in confirm)}/{len(confirm)}",
        "orders_placed": sum(r["ordered"] for r in results),
        "average_turn_seconds": round(mean(turns) / 1000, 2),
        "median_turn_seconds": round(median(turns) / 1000, 2),
        "average_task_seconds": round(mean(sum(r["latency_ms"]) for r in results) / 1000, 2),
        "refused_tool_calls": sum(r["failed_tool_calls"] for r in results),
        "error_categories": dict(Counter(r["category"] for r in results if r["category"])),
    }


def write(
    folder: Path, saved: dict[str, Any], results: list[dict[str, Any]], missing: list[str]
) -> None:
    groups = {
        "supplied": summarise([r for r in results if r["kind"] == "supplied"]),
        "extra": summarise([r for r in results if r["kind"] == "extra"]),
    }
    document = {
        "model": saved["model"],
        "models_that_answered": sorted({m for r in results for m in r["models"]}),
        "started_at": saved["started_at"],
        "fingerprint": saved["fingerprint"],
        "seed": saved["seed"],
        "reruns_after_a_model_outage": saved["outage_reruns"],
        "not_run": missing,
        "summary": groups,
        "results": results,
    }
    (folder / "evaluation.json").write_text(json.dumps(document, indent=1, ensure_ascii=False))
    text = _markdown(document)
    (folder / "EVALUATION_RESULTS.md").write_text(text)
    print(_terminal(document))


ROWS = [
    ("Tasks", "tasks"), ("Succeeded", "succeeded"), ("Success rate", "success_rate"),
    ("Succeeded where the data has a match", "succeeded_where_data_matches"),
    ("Tasks with a constraint violation", "tasks_with_a_violation"),
    ("Confirmation compliance", "confirmation_compliance"), ("Orders placed", "orders_placed"),
    ("Tool calls per task", "average_tool_calls"), ("Model calls per task", "average_model_calls"),
    ("Average seconds per reply", "average_turn_seconds"),
    ("Median seconds per reply", "median_turn_seconds"),
    ("Average seconds per task", "average_task_seconds"),
    ("Cost per task, list price", "average_usd"), ("Cost of the run, list price", "total_usd"),
    ("Tool calls the backend refused", "refused_tool_calls"),
]  # fmt: skip


def _value(key: str, value: Any) -> str:
    if key == "success_rate":
        return f"{value:.1%}"
    if key.endswith("_usd"):
        return f"${value:.4f}"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def _failures(document: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [
        (r["id"], r["category"], "; ".join(
            f"{c['name']}: {c['detail'] or 'no'}" for c in r["checks"] if not c["passed"]
        ) or "the model did not answer")
        for r in document["results"] if not r["success"]
    ]  # fmt: skip


def _terminal(document: dict[str, Any]) -> str:
    supplied, extra = document["summary"]["supplied"], document["summary"]["extra"]
    answered = ", ".join(document["models_that_answered"])
    lines = [f"Model {document['model']}, answered by {answered}",
             f"{'':40}{'supplied':>12}{'extra':>12}"]  # fmt: skip
    for label, key in ROWS:
        cells = [_value(key, g[key]) if g else "-" for g in (supplied, extra)]
        lines.append(f"{label:40}{cells[0]:>12}{cells[1]:>12}")
    lines.append(f"Reruns after a model outage: {document['reruns_after_a_model_outage']}")
    if document["not_run"]:
        lines.append(f"NOT RUN YET ({len(document['not_run'])}): {', '.join(document['not_run'])}")
    lines += ["", "Failures"] + [f"  {i:20} {c:22} {d}" for i, c, d in _failures(document)]
    return "\n".join(lines)


def _markdown(document: dict[str, Any]) -> str:
    supplied, extra = document["summary"]["supplied"], document["summary"]["extra"]
    lines = [
        "# Evaluation results", "",
        f"Written by `evals/report.py` from a run started {document['started_at'][:16]} UTC on "
        f"`{document['model']}`. Do not edit by hand.", "",
        "| Measure | Supplied intents | Extra traps |", "| --- | --- | --- |",
    ]  # fmt: skip
    for label, key in ROWS:
        cells = [_value(key, g[key]) if g else "-" for g in (supplied, extra)]
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    lines.append(f"\nReruns after a model outage: {document['reruns_after_a_model_outage']}.")
    if document["not_run"]:
        lines.append(f"\n**Incomplete.** Not run yet: {', '.join(document['not_run'])}.")
    lines += ["", "## Failures", ""]
    failures = _failures(document)
    if failures:
        lines += ["| Case | Category | Why |", "| --- | --- | --- |"]
        lines += [f"| {i} | {c} | {d} |" for i, c, d in failures]
    else:
        lines.append("None.")
    lines += ["", "## Every case", "", "| Case | Request | Result | Data has a match |",
              "| --- | --- | --- | --- |"]  # fmt: skip
    for r in document["results"]:
        result = "pass" if r["success"] else r["category"]
        match = f"No: {r['no_literal_match']}" if r["no_literal_match"] else "Yes"
        lines.append(f"| {r['id']} | {r['text']} | {result} | {match} |")
    return "\n".join(lines) + "\n"
