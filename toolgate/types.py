"""Shared types. These names and fields are a frozen interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

INPUT_CAP = 50_000
OVER_CAP_REASON = "input over cap, too large to evaluate"


@dataclass(frozen=True)
class Decision:
    decision: str  # "allow" | "warn" | "block"
    rule_id: Optional[str]
    message: str
    cite: Optional[str]

    def to_json(self) -> dict:
        return {
            "decision": self.decision,
            "rule_id": self.rule_id,
            "message": self.message,
            "cite": self.cite,
        }


@dataclass(frozen=True)
class Rule:
    id: str
    tools: tuple  # tool names, or ("*",)
    match: dict
    action: str  # "block" | "warn"
    message: str
    cite: Optional[str]


class RuleLoadError(Exception):
    def __init__(self, file, rule_id, reason):
        self.file = file
        self.rule_id = rule_id
        self.reason = reason
        where = f"{file}"
        if rule_id is not None:
            where += f" (rule {rule_id})"
        super().__init__(f"{where}: {reason}")


class Blocked(Exception):
    def __init__(self, rule_id, message):
        self.rule_id = rule_id
        self.message = message
        super().__init__(f"{rule_id}: {message}")
