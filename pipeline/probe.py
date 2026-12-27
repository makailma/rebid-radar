"""M0 probe. Fetches every candidate source from the runner and stores hashed samples.

Usage: python -m pipeline.probe [--root .] [--config config/sources.yaml] [--run-id ID]

Writes raw/, text/ and runs/<run_id>/{manifest.json,events.jsonl}. Exit code 0 means the probe
ran to the end, whatever each source returned. Gate G0 is judged from the manifest, not here.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from pipeline.fetch import BotConfig, Fetcher, extract_links
from pipeline.runlog import RunLog, sha256_file
from pipeline.totext import pdf_to_text

DOC_LINK_RE = re.compile(r"(?i)\.(pdf|xlsx?|csv|docx?)(\?|$)|DocumentCenter/View|legistar|agenda")
MAX_LINKS_LISTED = 150


def load_config(path: Path) -> tuple[BotConfig, list[dict]]:
    with open(path, encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    bot = BotConfig(**config["bot"])
    sources = [s for s in config["sources"] if s.get("status", "candidate") != "paused"]
    ids = [s["id"] for s in sources]
    if len(ids) != len(set(ids)):
        raise ValueError("config/sources.yaml has a repeated source id")
    return bot, sources


def probe_source(fetcher: Fetcher, root: Path, source: dict) -> dict:
    entry = {"id": source["id"], "agency": source["agency"], "kind": source.get("kind"), "requests": []}
    follow = source.get("follow") or {}
    follow_re = re.compile(follow["match"]) if follow.get("match") else None
    follow_max = int(follow.get("max", 0))
    followed: list[str] = []

    def handle(url: str, role: str) -> None:
        result, data = fetcher.fetch(source["id"], url, role=role)
        record = result.as_dict()
        if data is not None and result.stored_path.endswith(".pdf"):
            try:
                record["text"] = pdf_to_text(root, source["id"], result.sha256, root / result.stored_path)
                # A PDF's bytes are compressed, so its contact count comes from the page text.
                record["contact_patterns"] = record["text"].pop("contact_patterns")
            except Exception as exc:  # a broken PDF is a finding, not a crash
                record["text"] = {"error": f"{type(exc).__name__}"}
        if data is not None and result.stored_path.endswith(".html"):
            links = extract_links(data, result.final_url or url)
            docs = [link for link in links if DOC_LINK_RE.search(link["url"])]
            record["links_total"] = len(links)
            record["document_links"] = docs[:MAX_LINKS_LISTED]
            if role == "source" and follow_re is not None:
                host = urlsplit(result.final_url or url).netloc
                for link in links:
                    if len(followed) >= follow_max:
                        break
                    same_host = urlsplit(link["url"]).netloc == host
                    wanted = follow_re.search(link["url"]) or follow_re.search(link["text"])
                    if same_host and wanted and link["url"] not in followed and link["url"] not in source["urls"]:
                        followed.append(link["url"])
        entry["requests"].append(record)

    for url in source["urls"]:
        handle(url, "source")
    for url in list(followed):
        handle(url, "followed")

    entry["stored"] = sum(1 for r in entry["requests"] if r.get("stored_path"))
    entry["failed"] = len(entry["requests"]) - entry["stored"]
    return entry


def collect_outputs(root: Path, sources: list[dict]) -> list[dict]:
    outputs = []
    for source in sources:
        for request in source["requests"]:
            path = request.get("stored_path")
            if path:
                full = root / path
                outputs.append({"path": path, "sha256": sha256_file(full), "bytes": full.stat().st_size})
            text_dir = (request.get("text") or {}).get("text_dir")
            if text_dir:
                for page in sorted((root / text_dir).glob("page-*.txt")):
                    outputs.append(
                        {"path": page.relative_to(root).as_posix(), "sha256": sha256_file(page), "bytes": page.stat().st_size}
                    )
    return outputs


def step_summary(run_id: str, sources: list[dict]) -> str:
    lines = [f"## Probe {run_id}", "", "| Source | Agency | Stored | Failed | Detail |", "|---|---|---|---|---|"]
    for source in sources:
        detail = []
        for request in source["requests"]:
            if request.get("stored_path"):
                text = request.get("text") or {}
                pages = f", {text['pages']} pages" if "pages" in text else ""
                detail.append(f"{request['role']} {request['http_status']} {request['bytes']} bytes{pages}")
            else:
                detail.append(f"{request['role']} {request['error']}")
        lines.append(
            f"| {source['id']} | {source['agency']} | {source['stored']} | {source['failed']} | {'; '.join(detail)} |"
        )
    return "\n".join(lines) + "\n"


def run(root: Path, config_path: Path, run_id: str | None = None) -> Path:
    root = Path(root).resolve()
    bot, sources = load_config(config_path)
    log = RunLog(root, kind="probe", run_id=run_id)

    log.start("probe")
    fetcher = Fetcher(root, bot, log.run_id)
    results = []
    for source in sources:
        step = f"fetch:{source['id']}"
        log.start(step, urls=len(source["urls"]))
        try:
            entry = probe_source(fetcher, root, source)
        except Exception as exc:
            entry = {"id": source["id"], "agency": source["agency"], "requests": [], "stored": 0, "failed": 1,
                     "error": type(exc).__name__}
            log.end(step, status="error", error=type(exc).__name__)
        else:
            log.end(step, status="ok" if entry["stored"] else "nothing_stored", stored=entry["stored"], failed=entry["failed"])
        results.append(entry)

    log.start("manifest")
    stored_sources = [s["id"] for s in results if s["stored"]]
    body = {
        "config_path": config_path.resolve().relative_to(root).as_posix(),
        "config_sha256": sha256_file(config_path),
        "user_agent": bot.user_agent,
        "robots": fetcher.robots_state(),
        "sources": results,
        "outputs": collect_outputs(root, results),
        "summary": {
            "sources_total": len(results),
            "sources_stored": len(stored_sources),
            "sources_stored_ids": stored_sources,
            "sources_failed_ids": [s["id"] for s in results if not s["stored"]],
        },
        "rows": None,
        "checks": None,
    }
    log.end("manifest")
    log.end("probe", status="ok", sources_stored=len(stored_sources), sources_total=len(results))
    manifest = log.write_manifest(body)

    summary = step_summary(log.run_id, results)
    print(summary)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write(summary)
    output_file = os.environ.get("GITHUB_OUTPUT")
    if output_file:
        with open(output_file, "a", encoding="utf-8") as handle:
            handle.write(f"run_id={log.run_id}\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebid Radar M0 probe")
    parser.add_argument("--root", default=".")
    parser.add_argument("--config", default="config/sources.yaml")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)
    root = Path(args.root)
    config = Path(args.config)
    if not config.is_absolute():
        config = root / config
    run(root, config, args.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
