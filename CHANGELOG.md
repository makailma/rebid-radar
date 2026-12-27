# CHANGELOG.md

Newest first. One entry per chat or Driver run: what passed, what failed, what is blocked on Makai.

## 2026-12-27, kickoff chat continued: M1 for Arlington (Builder, Fable 5.2)

The model plan names Opus 5.6 at Extra high for M1 coding. This chat ran on Fable 5.2.

Failed
- 1 of 339 Arlington rows is not published: contract 25-0267 on page 1. The second PDF reader does not show its
  cells in order, so the pipeline dropped it with that reason.
- 291 of 338 verified rows match none of the 12 trades. Only 5 trades have 5 rows or more.
- 13 rows have no dollar value: 8 say "Revenue", 1 says "$30K Annually", 4 show a dash. 1 end date reads
  "9 31 28", which is not a real day. Each keeps its quote and gets no value.
- G1 is open. 1 of 3 straight passing runs. No Reviewer pass yet.
- Dallas and Fort Worth have no parser, so nothing of theirs is published.

Passed
- pipeline/parse_registers.py reads the Arlington list by table cell: 339 rows in, 0 dropped by the parser.
- pipeline/crossread.py: a second reading with pypdf confirms 338 rows.
- verify/verify.py: V1 to V5, no code shared with pipeline/. 30 fixtures in tests/test_verify.py each fail
  their check, and one test asserts every built check has one.
- .github/workflows/daily.yml: runs at 11:07 UTC and by hand. Run 2026-12-27T0751Z passed on the runner and
  published 338 records to data/records/arlington-contract-list.jsonl.
- 124 tests pass.
- SPEC.md sections 4, 5 and 6 updated to the record shape, the second reading and checks.json.

Blocked on Makai
- Nothing new.

## 2026-12-27, kickoff chat (Builder, Fable 5.2, then Opus 5.6 from probe round 3)

Failed
- 9 sources are closed to the bot: robots.txt disallows them or cannot be read, or the site answered 403. They
  include every Legistar route and the Comptroller's list. None was worked around.
- Most public contract pages lack a vendor, an amount or an end date. Only 3 agencies have a complete row.
- Arlington's file is from 2026-07-10, and 125 of its 326 dated rows have ended.

Passed
- M0 pushed to GitHub. The probe ran 5 times on the runner: 2026-12-27T0633Z, 0637Z, 0642Z, 0645Z, 0648Z.
- G0 closed. Launch agencies: Arlington (317 rows), Dallas (at least 16), Fort Worth (1).
- The manifest now records what each robots.txt request returned, and counts contact details in PDF text.
- 14 tests pass.

Blocked on Makai
- Nothing new. B1 is done.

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
