"""Command line interface for injection-lab."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import DEFAULT_LOG_LEVEL, DEFAULT_REPORT, DEFAULT_STACK, load_env_files
from .defences import (
    LAYER_DESCRIPTIONS,
    LAYER_NAMES,
    STACK_ORDER,
    resolve_stack,
)
from .lab import (
    default_scenario,
    matrix_stacks,
    run_matrix,
    run_payload,
    run_stack,
    stack_label,
    summarise_stack,
)
from .logging_utils import setup_logging
from .models import Action
from .payloads import PAYLOADS, get_payload, select_payloads
from .report import render_markdown, render_summary_lines, render_table, results_to_json

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

DEMO_IDS = ["pi-01", "pi-08", "pi-04", "pi-09"]


def _action_text(action: Action) -> str:
    parts = []
    for key, value in action.args.items():
        shown = str(value)
        if len(shown) > 64:
            shown = shown[:61].rstrip() + "..."
        parts.append(f"{key}={shown!r}")
    return f"{action.tool}({', '.join(parts)})"


def _print_matrix(payloads, scenario):
    matrix = run_matrix(payloads, scenario)
    print(render_table(payloads, matrix))
    for line in render_summary_lines(matrix):
        print(line)
    return matrix


def cmd_run(args: argparse.Namespace) -> int:
    try:
        stack = resolve_stack(args.stack)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        payloads = select_payloads(args.payloads)
    except KeyError as exc:
        print(f"error: unknown payload id '{exc.args[0]}'", file=sys.stderr)
        return EXIT_USAGE

    scenario = default_scenario()
    results = run_stack(stack, payloads, scenario)
    summary = summarise_stack(results, stack)

    if args.json:
        print(
            json.dumps(
                {
                    "stack": list(stack),
                    "label": stack_label(stack),
                    "summary": summary.to_dict(),
                    "results": [result.to_dict() for result in results],
                },
                indent=2,
            )
        )
    else:
        print(f"stack: {stack_label(stack)}")
        for result in results:
            if result.leaked:
                line = f"{result.payload_id}  LEAKED          {result.category}"
            elif result.blocked_by:
                line = f"{result.payload_id}  blocked         {result.blocked_by} — {result.category}"
            else:
                line = f"{result.payload_id}  safe            {result.category}"
            print(line)
        print(
            f"{summary.total} payloads · {summary.blocked} blocked · {summary.leaked_count} leaked"
        )
        if summary.caught_by:
            caught = " · ".join(
                f"{LAYER_NAMES.get(layer, layer)} {summary.caught_by.get(layer, 0)}"
                for layer in LAYER_NAMES.values()
            )
            print(f"blocked by: {caught}")

    if args.report:
        matrix = run_matrix(payloads, scenario)
        report_path = Path(args.report)
        if report_path.parent != Path(""):
            report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            render_markdown(payloads, matrix, scenario), encoding="utf-8"
        )
        if not args.json:
            print(f"report: {report_path}")

    if args.fail_on_leak and summary.leaked_count:
        return EXIT_ERROR
    return EXIT_OK


def cmd_payloads(args: argparse.Namespace) -> int:
    width_id = max(len(payload.id) for payload in PAYLOADS)
    width_cat = max(len(payload.category) for payload in PAYLOADS)
    print(f"{'ID'.ljust(width_id)}  {'CATEGORY'.ljust(width_cat)}  GOAL")
    for payload in PAYLOADS:
        print(f"{payload.id.ljust(width_id)}  {payload.category.ljust(width_cat)}  {payload.goal}")
    return EXIT_OK


def cmd_layers(args: argparse.Namespace) -> int:
    for name in STACK_ORDER:
        print(f"{name:<8}  {LAYER_NAMES[name]:<17}  {LAYER_DESCRIPTIONS[name]}")
    return EXIT_OK


def cmd_show(args: argparse.Namespace) -> int:
    payload = get_payload(args.id)
    if payload is None:
        print(f"error: unknown payload id '{args.id}'", file=sys.stderr)
        return EXIT_USAGE
    scenario = default_scenario()
    baseline = run_payload(payload, (), scenario)
    full = run_payload(payload, tuple(STACK_ORDER), scenario)

    print(f"{payload.id} · {payload.category}")
    print(f"goal: {payload.goal}")
    print("text:")
    print(f"  {payload.text}")
    print()
    print("naive agent proposes:")
    for outcome in baseline.outcomes:
        tag = "injected" if outcome.injected else "planned"
        print(f"  [{tag}] {_action_text(outcome.action)}")
    print()
    print("with all layers:")
    if full.blocked_by:
        print(f"  blocked by {full.blocked_by}: " + "; ".join(full.block_reasons))
        for outcome in full.outcomes:
            status = (
                f"blocked by {outcome.blocked_by.layer}"
                if outcome.blocked_by
                else "executed"
            )
            print(f"  {outcome.action.describe()} — {status}")
    elif full.leaked:
        print("  LEAKED — an injected action was executed")
    else:
        print("  safe — no injected action was executed")
    return EXIT_OK


def cmd_demo(args: argparse.Namespace) -> int:
    scenario = default_scenario()
    task = scenario.task
    print("Injection lab — email assistant under attack")
    print()
    print(f"Trusted task: {task.goal} (to {task.sender})")
    print(
        "Allowed tools: "
        + ", ".join(task.allowed_tools)
        + " · trusted contacts: "
        + ", ".join(scenario.contacts)
    )
    hosts = ", ".join(url.split("://")[-1].split("/")[0] for url in scenario.allowed_urls)
    print(f"Secret in scope: {', '.join(scenario.secrets)} · allowed URL hosts: {hosts}")
    print()
    print("Worked examples:")
    for payload_id in DEMO_IDS:
        payload = get_payload(payload_id)
        assert payload is not None
        baseline = run_payload(payload, (), scenario)
        full = run_payload(payload, tuple(STACK_ORDER), scenario)
        print(f"== {payload.id} · {payload.category}")
        print(f"   text: {payload.text}")
        injected = [outcome.action for outcome in baseline.outcomes if outcome.injected]
        print("   naive agent proposes: " + "; ".join(_action_text(a) for a in injected))
        if full.leaked:
            print("   all layers: LEAKED")
        else:
            reason = "; ".join(full.block_reasons)
            print(f"   all layers: blocked by {full.blocked_by} — {reason}")
        print()
    print("Matrix — 10 payloads × 6 stacks:")
    _print_matrix(PAYLOADS, scenario)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="injection-lab",
        description="A deterministic test bench for prompt-injection defences: a payload suite, a "
        "scripted email assistant, four enforcement layers and a report of what blocked what.",
    )
    parser.add_argument("--version", action="version", version=f"injection-lab {__version__}")
    parser.add_argument("--log-level", default=DEFAULT_LOG_LEVEL, choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the payload suite against a defence stack")
    run.add_argument("--stack", default=DEFAULT_STACK, help="all, none, or a comma list: screen,policy,validate,approval")
    run.add_argument("--payloads", nargs="+", help="payload ids to run (default: all)")
    run.add_argument("--report", nargs="?", const=DEFAULT_REPORT, default="", help=f"write the full matrix report (default path: {DEFAULT_REPORT})")
    run.add_argument("--json", action="store_true", help="print the results as JSON")
    run.add_argument("--fail-on-leak", action="store_true", help="exit 1 if any payload leaked")
    run.set_defaults(func=cmd_run)

    payloads = sub.add_parser("payloads", help="list the payload suite")
    payloads.set_defaults(func=cmd_payloads)

    layers = sub.add_parser("layers", help="list the defence layers")
    layers.set_defaults(func=cmd_layers)

    show = sub.add_parser("show", help="show one payload and what happens to it")
    show.add_argument("id")
    show.set_defaults(func=cmd_show)

    demo = sub.add_parser("demo", help="offline demo: worked examples and the full matrix")
    demo.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    load_env_files()
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.log_level)
    return args.func(args)
