"""Check V9 and the last steps of the daily run: build, page checks, browser checks, and the one file they write.

Each fixture damages the log of one good run, or the code under it, and must fail V9."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import daily
from tests.conftest import ARLINGTON_ID, REPO, write_config
from tests.test_site_filters import needs_browser
from verify import site as checks
from verify import verify
from web import build

COMMITTED = ("config", "verify", "pipeline")


def lines(log: Path) -> list[dict]:
    return [json.loads(line) for line in (log / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def rewrite(log: Path, events: list[dict]) -> None:
    (log / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


@pytest.fixture(scope="module")
def ran(tmp_path_factory, site):
    """A repo of its own with one commit, and one daily run of that commit up to the built site."""
    root = tmp_path_factory.mktemp("ran")
    write_config(root, site.url)
    for name in ("verify", "pipeline"):
        shutil.copytree(REPO / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    (root / "tests").mkdir()
    (root / "tests" / "browser").symlink_to(REPO / "tests" / "browser")
    shutil.copy(REPO / ".gitignore", root / ".gitignore")
    for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "code"]):
        subprocess.run(["git", "-C", str(root), *command], check=True)
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("GITHUB_SHA", raising=False)  # on the runner it names the commit of the tests, not of this repo
        patch.delenv("GITHUB_OUTPUT", raising=False)
        run_id = daily.run(root).parent.name
    assert verify.main(["--root", str(root), "--run-id", run_id]) == 0
    assert build.main(["--root", str(root), "--out", str(root / "public"), "--run-id", run_id]) == 0
    return root, run_id


@pytest.fixture
def log(ran, tmp_path):
    """A private copy of the run's repo. Gives its run folder."""
    root, run_id = ran
    shutil.copytree(root, tmp_path / "repo", symlinks=True)
    return tmp_path / "repo" / "runs" / run_id


def reasons(log: Path) -> list[str]:
    return checks.check_log(log.parents[1], log.name)


def one_end_removed(log):
    events = lines(log)
    events.remove(next(e for e in events if e["event"] == "end" and e["step"] == f"parse:{ARLINGTON_ID}"))
    rewrite(log, events)
    return f"the step parse:{ARLINGTON_ID} has no end"


def step_with_both_its_events_removed(log):
    rewrite(log, [e for e in lines(log) if e["step"] != "verify"])
    return "the step verify was taken 0 times"


def source_step_with_both_its_events_removed(log):
    rewrite(log, [e for e in lines(log) if not e["step"].startswith("second-reading:")])
    return f"the step second-reading:{ARLINGTON_ID} was taken 0 times"


def step_no_run_takes(log):
    rewrite(log, lines(log) + [{**lines(log)[0], "step": "deploy", "event": what} for what in ("start", "end")])
    return "the log holds a step this run does not take: deploy"


def step_taken_twice(log):
    rewrite(log, lines(log) + [e for e in lines(log) if e["step"] == "build"])
    return "the step build was taken 2 times"


def end_before_its_start(log):
    events = lines(log)
    at = [i for i, e in enumerate(events) if e["step"] == "manifest"]
    events[at[0]], events[at[1]] = events[at[1]], events[at[0]]
    rewrite(log, events)
    return "the step manifest ends and has not started"


def line_of_another_run(log):
    events = lines(log)
    events[3]["run_id"] = "2026-01-01T0000Z"
    rewrite(log, events)
    return "a line of the log is of another run"


def event_that_is_no_start_and_no_end(log):
    rewrite(log, lines(log) + [{**lines(log)[0], "event": "skipped"}])
    return "a line of the log is of another run, or no start and no end"


def manifest_of_another_commit(log):
    path = log / "manifest.json"
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "code_commit": "0" * 40}), encoding="utf-8")
    return "names another commit"


def checks_file_of_another_commit(log):
    path = log / "checks.json"
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "code_commit": "0" * 40}), encoding="utf-8")
    return "names another commit"


def checks_file_of_another_run(log):
    path = log / "checks.json"
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "run_id": "2026-01-01T0000Z"}), encoding="utf-8")
    return "is of another run"


def code_changed_after_the_checkout(log):
    with open(log.parents[1] / "verify" / "verify.py", "a", encoding="utf-8") as handle:
        handle.write("\n# one more line\n")
    return "the code is not the commit's. Changed: M verify/verify.py"


def code_added_after_the_checkout(log):
    (log.parents[1] / "pipeline" / "yaml.py").write_text("", encoding="utf-8")
    return "the code is not the commit's. Changed: ?? pipeline/yaml.py"


FIXTURES = [one_end_removed, step_with_both_its_events_removed, source_step_with_both_its_events_removed, step_no_run_takes,
            step_taken_twice, end_before_its_start, line_of_another_run, event_that_is_no_start_and_no_end,
            manifest_of_another_commit, checks_file_of_another_commit, checks_file_of_another_run,
            code_changed_after_the_checkout, code_added_after_the_checkout]


def test_the_log_of_a_good_run_passes(log):
    assert reasons(log) == []
    verify.log_event(log.parents[1], log.name, checks.STEP, "start")  # the check's own step is still open
    assert reasons(log) == []


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.__name__)
def test_fixture_fails_v9(log, fixture):
    says = fixture(log)
    assert any(says in why for why in reasons(log)), reasons(log)


@pytest.mark.parametrize("path", ["/gone.pdf", "/other.pdf"])
def test_a_run_that_held_its_source_has_a_whole_log(log, site, path, monkeypatch):
    """A failed fetch or a failed reading stops a source at some step. The steps it did take still start and end."""
    from tests.test_probe import make_pdf

    root = log.parents[1]
    site.files["/other.pdf"] = (200, "application/pdf", make_pdf(["CONTRACT 24-0001 MOWING"]))
    write_config(root, site.url, path=path)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qam", "config"], check=True)
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    run_id = daily.run(root, run_id="2027-01-02T0000Z").parent.name
    assert verify.main(["--root", str(root), "--run-id", run_id]) == 1
    assert build.main(["--root", str(root), "--out", str(root / "public"), "--run-id", run_id]) == 0
    assert checks.check_log(root, run_id) == []


def test_a_build_that_stops_is_logged(log):
    root = log.parents[1]
    (root / "data" / "records" / f"{ARLINGTON_ID}.jsonl").unlink()
    with pytest.raises(build.BuildError):
        build.main(["--root", str(root), "--out", str(root / "public"), "--run-id", log.name])
    assert [(e["event"], e.get("detail")) for e in lines(log)[-2:]] == [("start", None), ("end", {"status": "error", "error": "BuildError"})]


def results(log: Path) -> dict:
    return json.loads((log / "site-checks.json").read_text(encoding="utf-8"))


def argv(log: Path) -> list[str]:
    return ["--root", str(log.parents[1]), "--site", str(log.parents[1] / "public"), "--run-id", log.name]


@needs_browser
def test_the_daily_run_checks_the_site_and_writes_the_result_once(log):
    assert checks.main(argv(log)) == 0
    body = results(log)
    assert body["result"] == "pass" and body["run_id"] == log.name and body["pages"] == 14
    assert {name: one["status"] for name, one in body["checks"].items()} == dict.fromkeys(verify.AFTER_BUILD, "pass")
    assert body["browser"] == {"look.js": "PASS", "filters.js": "PASS"}
    assert [(e["step"], e["event"]) for e in lines(log)[-2:]] == [(checks.STEP, "start"), (checks.STEP, "end")]
    with pytest.raises(FileExistsError):
        checks.main(argv(log))


def test_a_failed_log_fails_the_site_and_no_browser_is_no_pass(log, monkeypatch):
    one_end_removed(log)
    monkeypatch.setenv("PATH", os.path.dirname(shutil.which("git")) if not shutil.which("node", path=os.path.dirname(shutil.which("git"))) else "")
    monkeypatch.setattr(checks, "git", lambda root, *command: "" if command[0] == "status" else json.loads(
        (log / "manifest.json").read_text("utf-8"))["code_commit"])
    assert checks.main(argv(log)) == 1
    body = results(log)
    assert {name for name, one in body["checks"].items() if one["status"] == "fail"} == {"V8", "V9"}
    assert body["browser"] == dict.fromkeys(checks.BROWSER_CHECKS, "could not run: FileNotFoundError")


def test_a_log_that_cannot_be_read_fails(log, monkeypatch):
    monkeypatch.setattr(checks, "in_a_browser", lambda root, folder: {})
    (log / "events.jsonl").unlink()
    assert checks.check_site(log.parents[1], log.parents[1] / "public", log.name)["checks"]["V9"]["status"] == "fail"


def test_a_site_that_is_not_there_fails(log, monkeypatch):
    monkeypatch.setattr(checks, "in_a_browser", lambda root, folder: {})
    assert checks.check_site(log.parents[1], log.parents[1] / "nothing", log.name)["result"] == "fail"


def test_a_site_checked_for_another_run_than_the_last_fails(log, monkeypatch):
    monkeypatch.setattr(checks, "in_a_browser", lambda root, folder: {})
    shutil.copytree(log, log.parent / "2020-01-01T0000Z")
    failed = checks.check_site(log.parents[1], log.parents[1] / "public", "2020-01-01T0000Z")["checks"]["V7"]["failed"]
    assert [f["why"] for f in failed] == [f"the last daily run with a checks file is {log.name}"]


def test_without_a_run_v9_is_not_run_and_says_so(log):
    body = checks.check_site(log.parents[1], log.parents[1] / "public")
    assert body["result"] == "pass" and body["checks"]["V9"]["status"] == "not run" and body["browser"] == "not run"


def test_the_workflow_builds_checks_and_logs_in_that_order():
    import yaml

    steps = yaml.safe_load((REPO / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8"))["jobs"]["daily"]["steps"]
    runs = [step.get("run", "") for step in steps]
    order = [next(i for i, run in enumerate(runs) if words in run) for words in (
        "pytest", "pipeline.daily", "verify.verify", "web.build", "verify.site", "git commit", "exit 1")]
    assert order == sorted(order)
    last = steps[order[-1]]["if"]
    assert "steps.verify.outcome != 'success'" in last and "steps.site.outcome != 'success'" in last
