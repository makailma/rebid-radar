"""Run log: one folder per run under runs/<run_id>/ with manifest.json and events.jsonl.

Both files are append-only. A run folder is created once and never reused.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def code_commit(root: Path) -> str:
    """The commit of the code that is running. GitHub Actions sets GITHUB_SHA."""
    env = os.environ.get("GITHUB_SHA")
    if env:
        return env
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def append_event(root: Path, run_id: str, step: str, event: str, **detail) -> None:
    """One line at the end of a run's events file. Nothing in it is ever changed."""
    line = {"ts": iso(utc_now()), "run_id": run_id, "step": step, "event": event}
    if detail:
        line["detail"] = detail
    with open(Path(root) / "runs" / run_id / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")


class RunLog:
    """Owns runs/<run_id>/. Refuses to write into a folder that already exists."""

    def __init__(self, root: Path, kind: str, run_id: str | None = None):
        self.root = Path(root)
        self.kind = kind
        self.started = utc_now()
        base = run_id or self.started.strftime("%Y-%m-%dT%H%MZ")
        candidate, n = base, 1
        while (self.root / "runs" / candidate).exists():
            n += 1
            candidate = f"{base}-{n}"
        self.run_id = candidate
        self.dir = self.root / "runs" / self.run_id
        self.dir.mkdir(parents=True, exist_ok=False)
        self.events_path = self.dir / "events.jsonl"
        self.manifest_path = self.dir / "manifest.json"
        self._open_steps: list[str] = []

    def event(self, step: str, event: str, **detail) -> None:
        append_event(self.root, self.run_id, step, event, **detail)

    def start(self, step: str, **detail) -> None:
        self._open_steps.append(step)
        self.event(step, "start", **detail)

    def end(self, step: str, status: str = "ok", **detail) -> None:
        if step in self._open_steps:
            self._open_steps.remove(step)
        self.event(step, "end", status=status, **detail)

    def open_steps(self) -> list[str]:
        return list(self._open_steps)

    def write_manifest(self, body: dict) -> Path:
        if self.manifest_path.exists():
            raise FileExistsError(f"{self.manifest_path} already written; manifests are append-only")
        manifest = {
            "run_id": self.run_id,
            "kind": self.kind,
            "started_at": iso(self.started),
            "ended_at": iso(utc_now()),
            "code_commit": code_commit(self.root),
        }
        manifest.update(body)
        with open(self.manifest_path, "x", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.write("\n")
        return self.manifest_path
