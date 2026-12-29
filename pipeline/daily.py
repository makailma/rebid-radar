"""Daily run. Fetches each launch source that has a parser, reads it, and stages its rows for the verifier.

Usage: python -m pipeline.daily [--root .] [--run-id ID]

Writes raw/, text/, data/staging/<source_id>.jsonl and runs/<run_id>/{manifest.json,events.jsonl}.
It never writes data/records/. Only the verifier does, and only for a source that passed every check.
Exit code 0 means the run reached its end. verify/verify.py judges the result.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from pipeline import crossread
from pipeline.fetch import BotConfig, Fetcher
from pipeline.parse_registers import PARSERS
from pipeline.runlog import RunLog, sha256_file
from pipeline.totext import pdf_to_text

SOURCES = "config/sources.yaml"
REGISTERS = "config/registers.yaml"
TRADES = "config/trades.yaml"


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def first_fetch(root: Path, source_id: str, sha256: str) -> dict | None:
    """The raw/index.jsonl line for the first time this exact file was stored."""
    index = root / "raw" / "index.jsonl"
    if not index.exists():
        return None
    with open(index, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            if entry.get("source_id") == source_id and entry.get("sha256") == sha256:
                return entry
    return None


def run_source(root: Path, log: RunLog, fetcher: Fetcher, source: dict, register: dict, trades: list[dict]) -> dict:
    source_id = source["id"]
    entry = {"id": source_id, "agency": source["agency"], "parser": register["parser"], "state": "staged",
             "documents": [], "rows": None, "records_file": None, "records_sha256": None}
    records, drops, rows_in, section_rows = [], [], 0, 0

    for url in source["urls"]:
        step = f"fetch:{source_id}"
        log.start(step, url=url)
        result, data = fetcher.fetch(source_id, url, role="source")
        document = result.as_dict()
        entry["documents"].append(document)
        if data is None:
            log.end(step, status="failed", error=result.error)
            entry["state"] = "fetch failed"
            entry["error"] = result.error
            return entry
        log.end(step, status="ok", sha256=result.sha256, already_stored=result.already_stored,
                reused=bool(document.get("reused")))
        if not result.stored_path.endswith(".pdf"):
            entry["state"] = "parse failed"
            entry["error"] = "the source did not return a PDF"
            return entry

        step = f"text:{source_id}"
        log.start(step)
        pdf_path = root / result.stored_path
        try:
            text = pdf_to_text(root, source_id, result.sha256, pdf_path)
        except Exception as exc:
            log.end(step, status="error", error=type(exc).__name__)
            entry["state"] = "parse failed"
            entry["error"] = f"text step: {type(exc).__name__}"
            return entry
        # A PDF's bytes are compressed, so its contact count comes from the page text (SPEC L1).
        document["contact_patterns"] = text.pop("contact_patterns")
        document["text"] = text
        log.end(step, status="ok", pages=text["pages"])

        first = first_fetch(root, source_id, result.sha256)
        document["first_fetched_at"] = first["fetched_at"]
        document["first_run_id"] = first["run_id"]
        context = {
            "source_id": source_id,
            "agency": source["agency"],
            "action": register["action"],
            "amount_basis": register["amount_basis"],
            "record_prefix": register["record_prefix"],
            "source_url": url,
            "source_sha256": result.sha256,
            "source_path": result.stored_path,
            "fetched_at": first["fetched_at"],
            "run_id": first["run_id"],
            "trades": trades,
            "withhold": {str(item["contract_number"]): item["reason"] for item in register.get("withhold") or []},
        }

        step = f"parse:{source_id}"
        log.start(step, parser=register["parser"])
        try:
            parsed = PARSERS[register["parser"]](pdf_path, root / text["text_dir"], context)
        except Exception as exc:
            log.end(step, status="error", error=f"{type(exc).__name__}: {exc}"[:200])
            entry["state"] = "parse failed"
            entry["error"] = f"{type(exc).__name__}: {exc}"[:200]
            return entry
        log.end(step, status="ok", rows_in=parsed.rows_in, read=len(parsed.records), dropped=len(parsed.dropped))

        step = f"second-reading:{source_id}"
        log.start(step)
        try:
            kept, unconfirmed = crossread.confirm(parsed.records, pdf_path, register)
        except Exception as exc:
            log.end(step, status="error", error=type(exc).__name__)
            entry["state"] = "parse failed"
            entry["error"] = f"second reading: {type(exc).__name__}"
            return entry
        log.end(step, status="ok", confirmed=len(kept), unconfirmed=len(unconfirmed))

        rows_in += parsed.rows_in
        section_rows += parsed.section_rows
        drops.extend(parsed.dropped)
        for record in unconfirmed:
            # The contract number alone: a supplier's words never enter the run log through a drop (SPEC R16).
            hint = " ".join(record.get("contract_number", {}).get("quote", "").split())
            drops.append({"page": record["row"]["page"], "row": record["row"]["row"], "reason": crossread.REASON,
                          "hint": hint})
        for drop in drops:
            drop.setdefault("source_sha256", result.sha256)
        records.extend(kept)

    by_reason: dict[str, int] = {}
    for drop in drops:
        by_reason[drop["reason"]] = by_reason.get(drop["reason"], 0) + 1
    entry["rows"] = {"in": rows_in, "emitted": len(records), "dropped": len(drops), "dropped_by_reason": by_reason,
                     "drops": drops, "section_rows": section_rows}

    step = f"stage:{source_id}"
    log.start(step)
    staged = root / "data" / "staging" / f"{source_id}.jsonl"
    staged.parent.mkdir(parents=True, exist_ok=True)
    with open(staged, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    entry["records_file"] = staged.relative_to(root).as_posix()
    entry["records_sha256"] = sha256_file(staged)
    log.end(step, status="ok", records=len(records))
    return entry


def collect_outputs(root: Path, sources: list[dict]) -> list[dict]:
    paths: list[Path] = []
    for source in sources:
        for document in source.get("documents", []):
            if document.get("stored_path"):
                paths.append(root / document["stored_path"])
            text_dir = (document.get("text") or {}).get("text_dir")
            if text_dir:
                paths.extend(sorted((root / text_dir).glob("page-*.txt")))
        if source.get("records_file"):
            paths.append(root / source["records_file"])
    return [{"path": p.relative_to(root).as_posix(), "sha256": sha256_file(p), "bytes": p.stat().st_size} for p in paths]


def step_summary(run_id: str, sources: list[dict]) -> str:
    lines = [f"## Daily run {run_id}", "", "| Source | State | Rows in | Staged | Dropped |", "|---|---|---|---|---|"]
    for source in sources:
        rows = source.get("rows") or {}
        state = source["state"] + (f" ({source['error']})" if source.get("error") else "")
        lines.append(f"| {source['id']} | {state} | {rows.get('in', '')} | {rows.get('emitted', '')} | "
                     f"{rows.get('dropped', '')} |")
    return "\n".join(lines) + "\n"


def run(root: Path, run_id: str | None = None) -> Path:
    root = Path(root).resolve()
    config = load_yaml(root / SOURCES)
    bot = BotConfig(**config["bot"])
    registers = {r["source_id"]: r for r in load_yaml(root / REGISTERS)["registers"]}
    trades = load_yaml(root / TRADES)["trades"]
    launch = [s for s in config["sources"] if s.get("status") == "launch"]

    log = RunLog(root, kind="daily", run_id=run_id)
    if os.environ.get("GITHUB_OUTPUT"):  # written first, so a run that stops early is still committed
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write(f"run_id={log.run_id}\n")
    log.start("daily")
    fetcher = Fetcher(root, bot, log.run_id)
    results = []
    for source in launch:
        register = registers.get(source["id"])
        if register is None:
            results.append({"id": source["id"], "agency": source["agency"], "state": "no parser yet", "documents": []})
            continue
        step = f"source:{source['id']}"
        log.start(step)
        try:
            entry = run_source(root, log, fetcher, source, register, trades)
        except Exception as exc:  # one source's failure must not stop the others
            for open_step in [s for s in log.open_steps() if s.endswith(":" + source["id"]) and s != step]:
                log.end(open_step, status="error", error=type(exc).__name__)
            entry = {"id": source["id"], "agency": source["agency"], "parser": register["parser"],
                     "state": "parse failed", "error": type(exc).__name__, "documents": []}
        log.end(step, status="ok" if entry["state"] == "staged" else "failed", state=entry["state"])
        results.append(entry)

    log.start("manifest")
    body = {
        "config": [{"path": path, "sha256": sha256_file(root / path)} for path in (SOURCES, REGISTERS, TRADES)],
        "user_agent": bot.user_agent,
        "robots": fetcher.robots_state(),
        "sources": results,
        "outputs": collect_outputs(root, results),
        "checks": f"runs/{log.run_id}/checks.json",
    }
    log.end("manifest")
    log.end("daily", status="ok", staged=[s["id"] for s in results if s["state"] == "staged"])
    manifest = log.write_manifest(body)

    summary = step_summary(log.run_id, results)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(summary)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebid Radar daily run")
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)
    run(Path(args.root), args.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
