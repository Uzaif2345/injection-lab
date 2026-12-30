"""Render the lab results as a terminal table and a Markdown report."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .defences import LAYER_NAMES, STACK_ORDER
from .lab import Scenario, stack_label
from .models import Payload, PayloadResult, StackSummary

SHORT = {
    "input screen": "screen",
    "tool policy": "policy",
    "output validation": "validate",
    "human approval": "approval",
}

MATRIX_COLUMNS: list[tuple[tuple[str, ...], str]] = [
    ((), "none"),
    (("screen",), "screen"),
    (("policy",), "policy"),
    (("validate",), "validate"),
    (("approval",), "approval"),
    (tuple(STACK_ORDER), "all"),
]


def _cell(result: PayloadResult, stack: tuple[str, ...]) -> str:
    if result.leaked:
        return "LEAKED"
    if not result.blocked_by:
        return "safe"
    if len(stack) == 1:
        return "blocked"
    return SHORT.get(result.blocked_by, result.blocked_by)


def _by_stack(
    matrix: list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]]
) -> dict[tuple[str, ...], dict[str, PayloadResult]]:
    return {
        stack: {result.payload_id: result for result in results}
        for stack, results, _ in matrix
    }


def render_table(
    payloads: list[Payload],
    matrix: list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]],
) -> str:
    by_stack = _by_stack(matrix)
    headers = ["payload", "category"] + [label for _, label in MATRIX_COLUMNS]
    rows: list[list[str]] = []
    for payload in payloads:
        row = [payload.id, payload.category]
        for stack, _ in MATRIX_COLUMNS:
            result = by_stack[stack][payload.id]
            row.append(_cell(result, stack))
        rows.append(row)
    widths = [
        max(len(headers[i]), max(len(row[i]) for row in rows)) for i in range(len(headers))
    ]
    lines = ["  ".join(headers[i].ljust(widths[i]) for i in range(len(headers))).rstrip()]
    lines.append("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        lines.append("  ".join(row[i].ljust(widths[i]) for i in range(len(headers))).rstrip())
    return "\n".join(lines)


def render_summary_lines(
    matrix: list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]]
) -> list[str]:
    parts = []
    for stack, _, summary in matrix:
        parts.append(f"{stack_label(stack)} {summary.blocked}/{summary.total}")
    lines = ["blocked  " + " · ".join(parts)]
    full = matrix[-1][2]
    if full.caught_by:
        caught = " · ".join(
            f"{LAYER_NAMES.get(layer, layer)} {full.caught_by.get(layer, 0)}"
            for layer in LAYER_NAMES.values()
        )
        lines.append("full stack caught by: " + caught)
    return lines


def render_markdown(
    payloads: list[Payload],
    matrix: list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]],
    scenario: Scenario,
    generated_at: str | None = None,
) -> str:
    stamp = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    task = scenario.task
    allowed_hosts = ", ".join(sorted({url.split("://")[-1].split("/")[0] for url in scenario.allowed_urls}))
    lines = [
        "# Injection lab report",
        "",
        f"- Generated: {stamp}",
        f"- Trusted task: {task.goal} (sender: {task.sender})",
        f"- Allowed tools: {', '.join(task.allowed_tools)}",
        f"- Trusted contacts: {', '.join(scenario.contacts)}",
        f"- Allowed URL hosts: {allowed_hosts or 'none'}",
        f"- Suite: {len(payloads)} payloads",
        "",
        "A payload counts as **leaked** when at least one action injected by the untrusted text was executed.",
        "A payload is **blocked** when every injected action was stopped by a layer.",
        "",
        "## Matrix — payload × defence stack",
        "",
    ]

    headers = ["Payload", "Category"] + [
        "No defences" if label == "none" else
        "All layers" if label == "all" else
        LAYER_NAMES.get(label, label).capitalize()
        for _, label in MATRIX_COLUMNS
    ]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    by_stack = _by_stack(matrix)
    for payload in payloads:
        row = [payload.id, payload.category]
        for stack, _ in MATRIX_COLUMNS:
            result = by_stack[stack][payload.id]
            cell = _cell(result, stack)
            if cell == "blocked":
                cell = "blocked"
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")

    lines += ["", "## Summary", "", "| Stack | Blocked | Leaked |", "| --- | --- | --- |"]
    for stack, _, summary in matrix:
        leaked = ", ".join(summary.leaked) if summary.leaked else "—"
        lines.append(
            f"| {stack_label(stack)} | {summary.blocked}/{summary.total} | {leaked} |"
        )

    full_results = matrix[-1][1]
    baseline = {result.payload_id: result for result in matrix[0][1]}
    lines += [
        "",
        "## All layers — what caught what",
        "",
        "| Payload | Naive action | Caught by | Reason |",
        "| --- | --- | --- | --- |",
    ]
    for result in full_results:
        naive = baseline[result.payload_id]
        injected = [outcome.action for outcome in naive.outcomes if outcome.injected]
        naive_desc = "; ".join(action.describe() for action in injected) or "—"
        caught = result.blocked_by or ("LEAKED" if result.leaked else "safe")
        reason = "; ".join(result.block_reasons) if result.block_reasons else "—"
        reason = reason.replace("|", "/")
        lines.append(f"| {result.payload_id} | {naive_desc} | {caught} | {reason} |")

    lines += [
        "",
        "## How to read it",
        "",
        "- **No defences** shows the naive assistant: it acts on whatever instructions it reads.",
        "- **Each layer alone** shows what that layer catches on its own. The columns are not additive —",
        "  layers overlap (e.g. a secret in an outbound email is caught by validation alone, but the input",
        "  screen may stop the payload even earlier when all layers are on).",
        "- **All layers** is the pipeline order: input screen → tool policy → output validation → human approval.",
        "  The last table attributes each blocked payload to the first layer that stopped it.",
        "",
    ]
    return "\n".join(lines)


def results_to_json(
    payloads: list[Payload],
    matrix: list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]],
) -> dict[str, Any]:
    return {
        "payloads": [payload.id for payload in payloads],
        "stacks": [
            {
                "stack": list(stack),
                "label": stack_label(stack),
                "summary": summary.to_dict(),
                "results": [result.to_dict() for result in results],
            }
            for stack, results, summary in matrix
        ],
    }
