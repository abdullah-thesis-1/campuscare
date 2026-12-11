"""Shared helpers for the agent pipeline: paths, run folders, file I/O and the event log."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
BACKLOG = ROOT / "planning" / "backlog.yaml"
TESTS = ROOT / "tests"
RUNS = ROOT / "qa" / "runs"

# Module code -> pytest marker used to select its tests (pyproject markers)
MODULE_MARKERS = {
    "AUTH": "auth",
    "CMP": "complaints",
    "AI": "ai",
    "NOT": "notifications",
    "APT": "appointments",
    "ADM": "admin",
    "OPS": "smoke",
    "QA": "smoke",
}


@dataclass
class Run:
    """One pipeline run: every agent writes its output into this folder."""

    target: str
    folder: Path
    llm: bool = False
    auto_approve: bool = False
    state: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(cls, target: str, **kw: Any) -> Run:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        folder = RUNS / f"{stamp}-{target.lower()}"
        folder.mkdir(parents=True, exist_ok=True)
        return cls(target=target, folder=folder, **kw)

    def path(self, name: str) -> Path:
        return self.folder / name

    def write(self, name: str, data: Any) -> Path:
        p = self.path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".json"):
            p.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), "utf-8")
        elif name.endswith((".yaml", ".yml")):
            p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), "utf-8")
        else:
            p.write_text(str(data), "utf-8")
        return p

    def read(self, name: str) -> Any:
        p = self.path(name)
        text = p.read_text("utf-8")
        if name.endswith(".json"):
            return json.loads(text)
        if name.endswith((".yaml", ".yml")):
            return yaml.safe_load(text)
        return text

    def log(self, agent: str, event: str, **details: Any) -> None:
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "agent": agent,
            "event": event,
        }
        entry.update(details)
        with self.path("pipeline_log.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")
        print(
            f"  [{agent}] {event}"
            + (f" - {details.get('summary')}" if details.get("summary") else "")
        )


def load_backlog() -> dict[str, Any]:
    return yaml.safe_load(BACKLOG.read_text("utf-8"))


def module_of(story_id: str) -> str:
    """US-CMP-001 -> CMP"""
    parts = story_id.split("-")
    return parts[1] if len(parts) > 2 else "QA"


def approver() -> str:
    return os.environ.get("USERNAME") or os.environ.get("USER") or "unknown"
