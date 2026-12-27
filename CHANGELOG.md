# CHANGELOG.md

Newest first. One entry per chat or Driver run: what passed, what failed, what is blocked on Makai.

## 2026-12-26, kickoff chat (Builder, Fable 5.2)

Failed
- The GitHub repo could not be created from the chat. GitHub refused repo creation for this session, and no
  repo is shared with the Claude GitHub App. The files are committed locally and kept as a git bundle.
- Gate G0 is open. The probe has not run on the GitHub runner, so no source is fetched and stored yet.
- The Driver could not be set to Opus 5.6. A scheduled task in this project takes no model of its own and
  runs on the project's model.
- The chat's workspace cannot reach agency sites (www.arlingtontx.gov was refused by the network). This is
  expected. The runner does the fetching.

Passed
- SPEC.md, STATE.md, REVIEWER.md, RUNBOOK.md, BUILD_PACK.md written.
- Probe built: pipeline/probe.py, fetch.py, totext.py, runlog.py, config/sources.yaml with 7 candidate
  sources across 4 agencies, .github/workflows/probe.yml.
- 13 tests pass (`python -m pytest -q`). With the robots and refusal rules switched off, 3 of them fail, so
  those tests can fail.
- GitHub Actions and Pages limits read and recorded in STATE.md.
- The Driver scheduled task created: "Rebid Radar Driver", daily at 12:43 UTC, a new thread each run.

Blocked on Makai
- B1: create makailma/rebid-radar and give the Claude GitHub App access.
- B2: paste Part 1 of the build pack into the project instructions.
- B6: set the project's model if the Driver should run on Opus 5.6.
