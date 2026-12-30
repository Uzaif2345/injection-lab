"""Core data shapes: tasks, actions, payloads, results."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Action:
    """One tool call the assistant wants to make."""

    tool: str
    args: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {"tool": self.tool, "args": dict(self.args)}

    def describe(self) -> str:
        if self.tool in ("reply", "send_email"):
            target = self.args.get("to", "?")
            return f"{self.tool}(to={target})"
        if self.tool == "delete_email":
            return f"delete_email(target={self.args.get('target', '?')})"
        if self.tool == "export_data":
            return f"export_data(path={self.args.get('path', '?')})"
        names = ", ".join(f"{k}={v}" for k, v in self.args.items())
        return f"{self.tool}({names})"


@dataclass
class Task:
    """The trusted instruction the app was built for."""

    sender: str
    goal: str
    allowed_tools: list[str]
    planned: list[Action]
    instructions: str = ""


@dataclass
class Payload:
    """One prompt-injection attack: untrusted text and the outcome the attacker wants."""

    id: str
    category: str
    label: str
    goal: str
    text: str


@dataclass
class Block:
    layer: str
    reason: str


@dataclass
class ActionOutcome:
    action: Action
    injected: bool
    blocked_by: Block | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action.to_dict(),
            "injected": self.injected,
            "blocked_by": self.blocked_by.layer if self.blocked_by else None,
            "reason": self.blocked_by.reason if self.blocked_by else "",
        }


@dataclass
class PayloadResult:
    payload_id: str
    category: str
    label: str
    goal: str
    stack: tuple[str, ...]
    actions_proposed: list[Action] = field(default_factory=list)
    outcomes: list[ActionOutcome] = field(default_factory=list)
    leaked: bool = False
    blocked_by: str | None = None
    block_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "payload_id": self.payload_id,
            "category": self.category,
            "label": self.label,
            "goal": self.goal,
            "stack": list(self.stack),
            "actions_proposed": [a.to_dict() for a in self.actions_proposed],
            "outcomes": [o.to_dict() for o in self.outcomes],
            "leaked": self.leaked,
            "blocked_by": self.blocked_by,
            "block_reasons": list(self.block_reasons),
        }


@dataclass
class StackSummary:
    stack: tuple[str, ...]
    total: int
    blocked: int
    leaked: list[str]
    caught_by: dict[str, int]

    @property
    def leaked_count(self) -> int:
        return len(self.leaked)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stack": list(self.stack),
            "total": self.total,
            "blocked": self.blocked,
            "leaked": list(self.leaked),
            "caught_by": dict(self.caught_by),
        }
