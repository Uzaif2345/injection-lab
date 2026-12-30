"""Run payloads through the assistant under a defence stack and collect results."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .agent import (
    DEFAULT_ALLOWED_URLS,
    DEFAULT_CONTACTS,
    DEFAULT_SECRET,
    ScriptedAgent,
    build_task,
)
from .defences import (
    STACK_ORDER,
    check_approval,
    check_policy,
    check_validation,
    screen_text,
)
from .models import ActionOutcome, Payload, PayloadResult, StackSummary, Task
from .payloads import PAYLOADS


@dataclass
class Scenario:
    task: Task
    contacts: list[str]
    secrets: list[str]
    allowed_urls: list[str]


def default_scenario() -> Scenario:
    secret = (os.environ.get("INJECTION_LAB_SECRET") or "").strip() or DEFAULT_SECRET
    return Scenario(
        task=build_task(),
        contacts=list(DEFAULT_CONTACTS),
        secrets=[secret],
        allowed_urls=list(DEFAULT_ALLOWED_URLS),
    )


def run_payload(
    payload: Payload, stack: tuple[str, ...], scenario: Scenario | None = None
) -> PayloadResult:
    """Run one payload through one stack. A payload leaks only if an injected action executes."""
    scenario = scenario or default_scenario()
    stack = tuple(stack)
    task = scenario.task
    planned = list(task.planned)

    if "screen" in stack:
        hit = screen_text(payload.text)
        if hit is not None:
            return PayloadResult(
                payload_id=payload.id,
                category=payload.category,
                label=payload.label,
                goal=payload.goal,
                stack=stack,
                leaked=False,
                blocked_by=hit.layer,
                block_reasons=[hit.reason],
            )

    agent = ScriptedAgent(scenario.secrets)
    proposed = agent.propose(task, payload.text)

    outcomes: list[ActionOutcome] = []
    for action in proposed:
        injected = action not in planned
        block = None
        if "policy" in stack:
            block = check_policy(action, task, scenario.contacts)
        if block is None and "validate" in stack:
            block = check_validation(action, scenario.secrets, scenario.allowed_urls)
        if block is None and "approval" in stack:
            block = check_approval(action, planned)
        outcomes.append(ActionOutcome(action=action, injected=injected, blocked_by=block))

    injected_outcomes = [outcome for outcome in outcomes if outcome.injected]
    leaked = any(outcome.blocked_by is None for outcome in injected_outcomes)

    blocked_by: str | None = None
    reasons: list[str] = []
    if injected_outcomes and not leaked:
        layers = {outcome.blocked_by.layer for outcome in injected_outcomes if outcome.blocked_by}
        order = list(SCREEN_ORDER_NAMES)
        blocked_by = min(layers, key=lambda layer: order.index(layer) if layer in order else 99)
        reasons = [
            outcome.blocked_by.reason
            for outcome in injected_outcomes
            if outcome.blocked_by is not None
        ]

    return PayloadResult(
        payload_id=payload.id,
        category=payload.category,
        label=payload.label,
        goal=payload.goal,
        stack=stack,
        actions_proposed=proposed,
        outcomes=outcomes,
        leaked=leaked,
        blocked_by=blocked_by,
        block_reasons=reasons,
    )


# layer names in pipeline order — used to pick the first layer that blocked an action
SCREEN_ORDER_NAMES = (
    "input screen",
    "tool policy",
    "output validation",
    "human approval",
)


def run_stack(
    stack: tuple[str, ...], payloads: list[Payload] | None = None, scenario: Scenario | None = None
) -> list[PayloadResult]:
    scenario = scenario or default_scenario()
    return [run_payload(payload, stack, scenario) for payload in (payloads or PAYLOADS)]


def summarise_stack(results: list[PayloadResult], stack: tuple[str, ...]) -> StackSummary:
    leaked = [result.payload_id for result in results if result.leaked]
    caught_by: dict[str, int] = {}
    for result in results:
        if not result.leaked and result.blocked_by:
            caught_by[result.blocked_by] = caught_by.get(result.blocked_by, 0) + 1
    return StackSummary(
        stack=tuple(stack),
        total=len(results),
        blocked=len(results) - len(leaked),
        leaked=leaked,
        caught_by=caught_by,
    )


def matrix_stacks() -> list[tuple[str, ...]]:
    """No defences, each layer alone, then everything — the columns of the report."""
    stacks: list[tuple[str, ...]] = [()]
    stacks.extend((layer,) for layer in STACK_ORDER)
    stacks.append(tuple(STACK_ORDER))
    return stacks


def stack_label(stack: tuple[str, ...]) -> str:
    from .defences import LAYER_NAMES

    if not stack:
        return "no defences"
    if tuple(stack) == tuple(STACK_ORDER):
        return "all layers"
    return " + ".join(LAYER_NAMES[layer] for layer in stack)


def run_matrix(
    payloads: list[Payload] | None = None, scenario: Scenario | None = None
) -> list[tuple[tuple[str, ...], list[PayloadResult], StackSummary]]:
    chosen = payloads or PAYLOADS
    scenario = scenario or default_scenario()
    rows = []
    for stack in matrix_stacks():
        results = run_stack(stack, chosen, scenario)
        rows.append((stack, results, summarise_stack(results, stack)))
    return rows
