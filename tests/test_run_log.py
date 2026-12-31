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
from tests.conftest import ARLINGTON_ID, REPO, SITE_REPO, write_config
from tests.test_site_filters import needs_browser
from verify import site as checks
from verify import verify
from web import build


OLD_RUN = "2026-01-01T0000Z"  # its log is in the repo before the run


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
    (root / "data").mkdir()
    shutil.copy(SITE_REPO / "data" / "corrections.jsonl", root / "data")
    (root / "runs" / OLD_RUN).mkdir(parents=True)
    (root / "runs" / OLD_RUN / "events.jsonl").write_text("{}\n", encoding="utf-8")
    for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-q", "-m", "code"]):
        subprocess.run(["git", "-C", str(root), *command], check=True)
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


def step_no_run_takes(log):
    rewrite(log, lines(log) + [{**lines(log)[0], "step": "deploy", "event": what} for what in ("start", "end")])
    return "the log holds a step this run does not take: deploy"


def build_before_the_verifier(log):
    """The verifier's two lines at the end of the log. Each step still has a start and then an end."""
    rewrite(log, [e for e in lines(log) if e["step"] != "verify"] + [e for e in lines(log) if e["step"] == "verify"])
    return "did not end once each in that order"


def staged_source_whose_reading_failed(log):
    events = lines(log)
    next(e for e in events if e["event"] == "end" and e["step"] == f"parse:{ARLINGTON_ID}")["detail"] = {"status": "error"}
    rewrite(log, events)
    return f"the step parse:{ARLINGTON_ID} failed, and the manifest does not say so"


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


def change(log, name: str, **fields) -> None:
    path = log / name
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), **fields}), encoding="utf-8")


def manifest_of_another_commit(log):
    change(log, "manifest.json", code_commit="0" * 40)
    return "names another commit"


def checks_file_of_another_commit(log):
    change(log, "checks.json", code_commit="0" * 40)
    return "names another commit"


def manifest_of_another_run(log):
    change(log, "manifest.json", run_id="2026-01-01T0000Z")
    return "is of another run"


def checks_file_of_another_run(log):
    change(log, "checks.json", run_id="2026-01-01T0000Z")
    return "is of another run"


def source_the_manifest_leaves_out(log):
    sources = json.loads((log / "manifest.json").read_text("utf-8"))["sources"]
    change(log, "manifest.json", sources=[one for one in sources if one["id"] == ARLINGTON_ID])
    return "the manifest's sources are not the launch sources of config/sources.yaml"


def config_hash_that_is_not_the_file_s(log):
    config = json.loads((log / "manifest.json").read_text("utf-8"))["config"]
    change(log, "manifest.json", config=[{**config[0], "sha256": "0" * 64}, *config[1:]])
    return "config/sources.yaml is not the file the manifest lists"


def output_changed_after_the_run(log):
    with open(log.parents[1] / "data" / "staging" / f"{ARLINGTON_ID}.jsonl", "a", encoding="utf-8") as handle:
        handle.write("\n")
    return f"data/staging/{ARLINGTON_ID}.jsonl is not the file the manifest lists"


def manifest_changed_after_the_verifier_read_it(log):
    """The site is built from the manifest's counts, so nothing else would see this one."""
    sources = json.loads((log / "manifest.json").read_text("utf-8"))["sources"]
    sources[0]["rows"]["in"] += 100
    change(log, "manifest.json", sources=sources)
    return "the manifest is not the one the verifier read"


def checks_file_with_another_result(log):
    change(log, "checks.json", result="fail")
    return "the log and the checks file give the verifier two results"


def code_changed_after_the_checkout(log):
    with open(log.parents[1] / "verify" / "verify.py", "a", encoding="utf-8") as handle:
        handle.write("\n# one more line\n")
    return "a file that no run changes is not the commit's: M verify/verify.py"


def old_log_deleted(log):
    (log.parent / OLD_RUN / "events.jsonl").unlink()
    return f"a file that no run changes is not the commit's: D runs/{OLD_RUN}/events.jsonl"


def corrections_log_cut_short(log):
    path = log.parents[1] / "data" / "corrections.jsonl"
    path.write_text(path.read_text("utf-8").split("\n")[0] + "\n", encoding="utf-8")
    return "a file that no run changes is not the commit's: M data/corrections.jsonl"


FIXTURES = [one_end_removed, step_no_run_takes, build_before_the_verifier, staged_source_whose_reading_failed, end_before_its_start,
            line_of_another_run, event_that_is_no_start_and_no_end, manifest_of_another_commit, checks_file_of_another_commit,
            manifest_of_another_run, checks_file_of_another_run, source_the_manifest_leaves_out, config_hash_that_is_not_the_file_s,
            output_changed_after_the_run, manifest_changed_after_the_verifier_read_it, checks_file_with_another_result,
            code_changed_after_the_checkout, old_log_deleted, corrections_log_cut_short]


def test_the_log_of_a_good_run_passes(log):
    assert reasons(log) == [] and FIXTURES
    verify.log_event(log.parents[1], log.name, checks.STEP, "start")  # the check's own step is still open
    assert reasons(log) == []


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f.__name__)
def test_fixture_fails_v9(log, fixture):
    says = fixture(log)
    assert any(says in why for why in reasons(log)), reasons(log)


def without_or_twice_each_step(log, but: tuple = ()) -> None:
    """Every step the log holds, but the ones named, fails V9 when it is left out, and when it is taken twice."""
    events = lines(log)
    for step in {e["step"] for e in events if e["step"].partition(":")[0] not in but}:
        its = [e for e in events if e["step"] == step]
        rewrite(log, [e for e in events if e not in its])
        assert any(f"the step {step} was taken 0 times" in why for why in reasons(log)), step
        rewrite(log, events + its)
        assert any(f"the step {step} was taken {len(its)} times" in why for why in reasons(log)), step
    rewrite(log, events)


def test_a_step_left_out_or_taken_twice_fails(log):
    assert {e["step"].partition(":")[0] for e in lines(log)} == {"daily", "source", "fetch", "text", "parse", "second-reading", "stage",
                                                                  "manifest", "verify", "build"}
    without_or_twice_each_step(log)


@pytest.mark.parametrize("name", ["pipeline/yaml.py", "verify/x.py", "web/x.py", "config/x.yaml", "tests/x.py", ".github/x.yml", "requirements.txt",
                                  "yaml.py", "reviews/status.json", "data/x.jsonl"])
def test_a_file_added_after_the_checkout_fails_unless_a_run_writes_it(log, name):
    (log.parents[1] / name).parent.mkdir(exist_ok=True)
    (log.parents[1] / name).write_text("", encoding="utf-8")
    assert [why.partition(": ?? ")[0] for why in reasons(log)] == ["a file that no run changes is not the commit's"]


def test_what_the_job_makes_is_no_change_of_the_code():
    """The browser package, Python's own files and the built site are made after the checkout."""
    for made in ("tests/browser/node_modules/a.js", "pipeline/__pycache__/a.pyc", ".pytest_cache/a", "public/index.html"):
        assert subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", made]).returncode == 0, made


@pytest.mark.parametrize("paths", [["/gone.pdf"], ["/other.pdf"], ["/list.pdf", "/gone.pdf"], ["/list.pdf", "/cut.pdf"],
                                   ["/nowhere.pdf"], ["/list.pdf", "/nowhere.pdf"]], ids=" ".join)
def test_a_run_that_held_its_source_has_a_whole_log(log, site, paths):
    """A failed fetch or a failed reading stops a source at some step. The steps it did take still start and end, and one that
    is lost from the log is missed."""
    from tests.test_probe import make_pdf

    site.files["/cut.pdf"] = (200, "application/pdf", site.files["/list.pdf"][2][:100000], 376285)
    site.files["/nowhere.pdf"] = (302, "text/plain", b"http://[bad/")
    root = log.parents[1]
    site.files["/other.pdf"] = (200, "application/pdf", make_pdf(["CONTRACT 24-0001 MOWING"]))
    write_config(root, site.url, *paths)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qam", "config"], check=True)
    run_id = daily.run(root, run_id="2027-01-02T0000Z").parent.name
    assert verify.main(["--root", str(root), "--run-id", run_id]) == 1
    assert build.main(["--root", str(root), "--out", str(root / "public"), "--run-id", run_id]) == 0
    assert checks.check_log(root, run_id) == []
    assert [one["url"] for one in json.loads((root / "runs" / run_id / "manifest.json").read_text("utf-8"))["sources"][0]["documents"]] == [
        site.url + path for path in paths]
    # Of a source with two files the manifest does not say at which step the second one stopped.
    without_or_twice_each_step(root / "runs" / run_id, but=("text", "second-reading") if len(paths) == 2 else ())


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
    assert body["result"] == "pass" and body["run_id"] == log.name and body["pages"] == 14 and body["checked_at"]
    assert {name: one["status"] for name, one in body["checks"].items()} == dict.fromkeys(verify.AFTER_BUILD, "pass")
    assert body["browser"] == {"look.js": "PASS", "filters.js": "PASS"}
    assert [(e["step"], e["event"]) for e in lines(log)[-2:]] == [(checks.STEP, "start"), (checks.STEP, "end")]
    assert lines(log)[-1]["detail"] == {"status": "pass"}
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
    with open(log / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write('{"ts": "2026')  # a line cut off
    assert checks.check_site(log.parents[1], log.parents[1] / "public", log.name)["checks"]["V9"]["status"] == "fail"


@pytest.mark.parametrize("does", ["echo 'site: PASS'; exit 1", "echo 'site: FAIL 1. it said PASS once'", "echo", "echo stopped >&2; exit 1"])
def test_only_pass_is_a_pass_of_a_browser_check(tmp_path, monkeypatch, does):
    (tmp_path / "node").write_text(f"#!/bin/sh\n{does}\n", encoding="utf-8")
    (tmp_path / "node").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    said = checks.in_a_browser(REPO, tmp_path)
    assert set(said) == set(checks.BROWSER_CHECKS) and "PASS" not in said.values()


def test_a_site_that_is_not_there_fails(log, monkeypatch):
    monkeypatch.setattr(checks, "in_a_browser", lambda root, folder: {})
    assert checks.check_site(log.parents[1], log.parents[1] / "nothing", log.name)["result"] == "fail"


def test_a_site_checked_for_another_run_than_the_last_fails(log, monkeypatch):
    monkeypatch.setattr(checks, "in_a_browser", lambda root, folder: {})
    shutil.copytree(log, log.parent / "2020-01-01T0000Z")
    failed = checks.check_site(log.parents[1], log.parents[1] / "public", "2020-01-01T0000Z")["checks"]["V7"]["failed"]
    assert [f["why"] for f in failed] == [f"the last daily run with a checks file is {log.name}"]


def test_without_a_run_v9_is_not_run_and_says_so(log):
    root = log.parents[1]
    body = checks.check_site(root, root / "public")
    assert body["result"] == "pass" and body["checks"]["V9"]["status"] == "not run" and body["browser"] == "not run"
    by_hand, before = ["--root", str(root)], lines(log)
    assert build.main([*by_hand, "--out", str(root / "public")]) == 0 and checks.main([*by_hand, "--site", str(root / "public")]) == 0
    assert lines(log) == before and not (log / "site-checks.json").exists()
    with pytest.raises(SystemExit) as stopped:  # the daily run gave no ID
        checks.main([*by_hand, "--site", str(root / "public"), "--run-id", ""])
    assert stopped.value.code != 0


def test_the_workflow_builds_checks_and_logs_in_that_order():
    import yaml

    steps = yaml.safe_load((REPO / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8"))["jobs"]["daily"]["steps"]
    runs = [step.get("run", "") for step in steps]
    order = [next(i for i, run in enumerate(runs) if words in run) for words in (
        "npx playwright install", "pytest", "pipeline.daily", "verify.verify", "web.build", "verify.site", "git commit", "exit 1")]
    assert order == sorted(order)
    named = {step["name"]: step for step in steps if "name" in step}
    assert [name for name, step in named.items() if step.get("continue-on-error")] == ["Install the browser", "Verify and publish", "Build the site",
                                                                                       "Check the site"]
    assert all('--run-id "${RUN_ID}"' in runs[at] for at in order[3:6])
    assert named["Commit the run"]["if"] == "${{ always() && steps.run.outputs.run_id != '' }}"
    last = steps[order[-1]]
    assert last["if"] == "${{ steps.verify.outcome != 'success' || steps.site.outcome != 'success' }}" and last["run"] == "exit 1"
    assert "git pull --rebase --autostash origin main" in runs[order[6]]  # a changed file, which V9 reports, must not stop the push
    assert steps[0]["with"]["ref"] == "${{ github.ref_name }}"
