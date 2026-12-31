"""Fetch step. Downloads a public URL once and stores the bytes under raw/ by SHA-256.

Rules this file enforces (SPEC.md S1):
- One request at a time, with a pause between requests to the same host.
- The bot names itself and gives a contact URL in the User-Agent.
- robots.txt is read first and obeyed. A host whose robots.txt cannot be read is skipped.
- A refusal (401, 403, 429) is recorded and never retried or worked around. A later run does not ask again.
- One address is asked at most once in bot.min_hours_between_asks. Inside that time a run reads the stored file.
- Stored files are content-addressed, so a file is written once and never changed.
"""
from __future__ import annotations

import json
import re
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

from pipeline.runlog import iso, sha256_bytes, utc_now

REFUSALS = {401, 403, 407, 429, 451}
UNANSWERED = (requests.RequestException, ValueError)  # a redirect to an address no one can read is a ValueError

EXT_BY_TYPE = {
    "application/pdf": "pdf",
    "text/html": "html",
    "application/xhtml+xml": "html",
    "application/json": "json",
    "text/json": "json",
    "text/csv": "csv",
    "text/plain": "txt",
    "application/xml": "xml",
    "text/xml": "xml",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
}
KNOWN_EXT = set(EXT_BY_TYPE.values())

# Counted only, never stored or printed. Used to flag files that carry staff contact details.
EMAIL_RE = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(rb"(?<!\d)(?:\(\d{3}\)\s?|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)")


def count_contacts(data: bytes) -> dict:
    """How many email-shaped and phone-shaped strings the bytes hold. Counts only."""
    return {"emails": len(EMAIL_RE.findall(data)), "phones": len(PHONE_RE.findall(data))}


@dataclass
class BotConfig:
    user_agent: str
    delay_seconds: float = 3.0
    timeout_seconds: float = 60.0
    max_bytes: int = 50 * 1024 * 1024
    robots_agent: str = "RebidRadarBot"
    # One address is asked at most once in this many hours, whoever starts the run. A run inside that time
    # reads the stored file instead. The daily run has three start times a day (SPEC.md S3a).
    min_hours_between_asks: float = 12.0


@dataclass
class FetchResult:
    url: str
    role: str
    fetched_at: str
    robots: str = "not_checked"
    http_status: int | None = None
    final_url: str | None = None
    content_type: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    bytes: int | None = None
    sha256: str | None = None
    stored_path: str | None = None
    already_stored: bool = False
    error: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def stored(self) -> bool:
        return self.stored_path is not None

    def as_dict(self) -> dict:
        body = {k: v for k, v in self.__dict__.items() if k != "extra"}
        body.update(self.extra)
        return body


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[dict] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self._href, self._text = href, []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append({"href": self._href, "text": " ".join("".join(self._text).split())})
            self._href = None


def extract_links(html: bytes, base_url: str) -> list[dict]:
    """Every http(s) link on a page, absolute, in page order, without duplicates."""
    parser = _LinkParser()
    parser.feed(html.decode("utf-8", errors="replace"))
    seen, out = set(), []
    for link in parser.links:
        url = urljoin(base_url, link["href"]).split("#", 1)[0]
        if urlsplit(url).scheme not in ("http", "https") or url in seen:
            continue
        seen.add(url)
        out.append({"url": url, "text": link["text"][:200]})
    return out


def guess_ext(content_type: str | None, url: str) -> str:
    main = (content_type or "").split(";", 1)[0].strip().lower()
    if main in EXT_BY_TYPE:
        return EXT_BY_TYPE[main]
    tail = urlsplit(url).path.rsplit(".", 1)
    if len(tail) == 2 and tail[1].lower() in KNOWN_EXT:
        return tail[1].lower()
    return "bin"


def last_asks(root: Path) -> dict[str, dict]:
    """The latest request each address got, from the manifest of every earlier run. Manifests are never edited.

    Only entries with an HTTP answer count. A run that read a stored file made no request.
    """
    latest: dict[str, dict] = {}
    for path in sorted((Path(root) / "runs").glob("*/manifest.json")):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for source in manifest.get("sources") or []:
            for ask in (source.get("requests") or []) + (source.get("documents") or []):
                if not isinstance(ask, dict) or ask.get("http_status") is None or not ask.get("fetched_at"):
                    continue
                url = ask.get("url")
                if url not in latest or ask["fetched_at"] >= latest[url]["fetched_at"]:
                    latest[url] = dict(ask, run_id=manifest.get("run_id") or path.parent.name)
    return latest


class Fetcher:
    def __init__(self, root: Path, bot: BotConfig, run_id: str, session: requests.Session | None = None):
        self.root = Path(root)
        self.bot = bot
        self.run_id = run_id
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": bot.user_agent, "Accept": "*/*"})
        self._robots: dict[str, tuple[str, urllib.robotparser.RobotFileParser | None, str]] = {}
        self._last_hit: dict[str, float] = {}
        self._asked = last_asks(self.root)

    # -- politeness -------------------------------------------------------
    def _wait(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            pause = self.bot.delay_seconds - (time.monotonic() - last)
            if pause > 0:
                time.sleep(pause)

    def _get(self, url: str) -> requests.Response:
        host = urlsplit(url).netloc
        self._wait(host)
        try:
            return self.session.get(url, timeout=self.bot.timeout_seconds, stream=True, allow_redirects=True)
        finally:
            self._last_hit[host] = time.monotonic()

    # -- robots -----------------------------------------------------------
    def robots_verdict(self, url: str) -> str:
        """allowed | disallowed | unreachable. Follows RFC 9309: 4xx means no rules, 5xx means stay out."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            self._robots[origin] = self._load_robots(origin)
        state, parser, _ = self._robots[origin]
        if state == "none":
            return "allowed"
        if state == "unreachable":
            return "unreachable"
        return "allowed" if parser.can_fetch(self.bot.robots_agent, url) else "disallowed"

    def robots_state(self) -> dict[str, dict]:
        """Per host: the verdict state and what the robots.txt request returned."""
        return {origin: {"state": state, "detail": detail} for origin, (state, _, detail) in self._robots.items()}

    def _load_robots(self, origin: str):
        try:
            resp = self._get(origin + "/robots.txt")
            status = resp.status_code
            body = resp.content[: 512 * 1024] if status == 200 else b""
            resp.close()
        except UNANSWERED as exc:
            return ("unreachable", None, f"request_failed: {type(exc).__name__}")
        detail = f"http_{status}"
        if status == 200:
            parser = urllib.robotparser.RobotFileParser()
            parser.parse(body.decode("utf-8", errors="replace").splitlines())
            return ("rules", parser, detail)
        if status in (401, 403, 429) or status >= 500:
            return ("unreachable", None, detail)
        return ("none", None, detail)

    # -- fetch and store ----------------------------------------------------
    def _earlier_ask(self, url: str, result: FetchResult) -> tuple[bool, bytes | None]:
        """What earlier runs logged for this address decides whether to ask again.

        A refusal (401, 403, 407, 429, 451) is never asked again. An address asked less than
        min_hours_between_asks ago is not asked again. If that ask stored a file, the run reads the stored file.
        Returns (settled, data). Not settled means: go and ask.
        """
        last = self._asked.get(url)
        if not last:
            return False, None
        result.extra["last_asked_at"] = last["fetched_at"]
        result.extra["last_asked_run"] = last["run_id"]
        if last["http_status"] in REFUSALS:
            result.error = f"not_asked: refused_http_{last['http_status']} in run {last['run_id']}"
            return True, None
        hours = (utc_now() - datetime.strptime(last["fetched_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                 ).total_seconds() / 3600
        if hours >= self.bot.min_hours_between_asks:
            return False, None
        stored = self.root / last["stored_path"] if last.get("stored_path") else None
        if last["http_status"] == 200 and stored and stored.is_file():
            data = stored.read_bytes()
            if sha256_bytes(data) == last["sha256"]:
                result.final_url = last.get("final_url")
                result.content_type = last.get("content_type")
                result.bytes = len(data)
                result.sha256 = last["sha256"]
                result.stored_path = last["stored_path"]
                result.already_stored = True
                result.extra["reused"] = True
                return True, data
        result.error = f"not_asked: asked in run {last['run_id']}, less than {self.bot.min_hours_between_asks:g} hours ago"
        return True, None

    def fetch(self, source_id: str, url: str, role: str = "source") -> tuple[FetchResult, bytes | None]:
        result = FetchResult(url=url, role=role, fetched_at=iso(utc_now()))
        settled, data = self._earlier_ask(url, result)
        if settled:
            return result, data
        result.robots = self.robots_verdict(url)
        if result.robots != "allowed":
            result.error = f"robots_{result.robots}"
            return result, None

        resp = None
        for attempt in (1, 2):
            try:
                resp = self._get(url)
            except UNANSWERED as exc:
                result.error = f"request_failed: {type(exc).__name__}"
                resp = None
            else:
                result.error = None
                if resp.status_code < 500:
                    break
                resp.close()
            if attempt == 1:
                time.sleep(min(10.0, self.bot.delay_seconds * 3))
        if resp is None:
            return result, None

        result.fetched_at = iso(utc_now())
        result.http_status = resp.status_code
        result.final_url = resp.url
        result.content_type = resp.headers.get("Content-Type")
        result.etag = resp.headers.get("ETag")
        result.last_modified = resp.headers.get("Last-Modified")

        if resp.status_code in REFUSALS:
            resp.close()
            result.error = f"refused_http_{resp.status_code}"
            return result, None
        if resp.status_code != 200:
            resp.close()
            result.error = f"http_{resp.status_code}"
            return result, None
        if urlsplit(resp.url).netloc != urlsplit(url).netloc and self.robots_verdict(resp.url) != "allowed":
            resp.close()
            result.error = "redirect_target_blocked_by_robots"
            return result, None

        chunks, size = [], 0
        try:
            for chunk in resp.iter_content(chunk_size=1 << 16):
                size += len(chunk)
                if size > self.bot.max_bytes:
                    resp.close()
                    result.error = f"too_large_over_{self.bot.max_bytes}_bytes"
                    return result, None
                chunks.append(chunk)
        except requests.RequestException as exc:  # the answer stopped part way (SPEC S11)
            result.error = f"request_failed: {type(exc).__name__}"
            return result, None
        resp.close()
        data = b"".join(chunks)

        result.bytes = len(data)
        result.sha256 = sha256_bytes(data)
        ext = guess_ext(result.content_type, resp.url)
        rel = Path("raw") / source_id / f"{result.sha256}.{ext}"
        path = self.root / rel
        if path.exists():
            result.already_stored = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "xb") as handle:
                handle.write(data)
        result.stored_path = rel.as_posix()
        result.extra["contact_patterns"] = count_contacts(data)
        self._index(source_id, result)
        return result, data

    def _index(self, source_id: str, result: FetchResult) -> None:
        """raw/index.jsonl: one appended line per stored fetch. URL, time and hash live beside the files."""
        line = {
            "run_id": self.run_id,
            "source_id": source_id,
            "url": result.url,
            "final_url": result.final_url,
            "fetched_at": result.fetched_at,
            "http_status": result.http_status,
            "bytes": result.bytes,
            "sha256": result.sha256,
            "path": result.stored_path,
        }
        index = self.root / "raw" / "index.jsonl"
        index.parent.mkdir(parents=True, exist_ok=True)
        with open(index, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
