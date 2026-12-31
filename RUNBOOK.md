# RUNBOOK.md

Short steps for the jobs that come up. Commands run from the repo root.

## First push

Done on 2026-12-27. The repo was created with SHA-256 object hashes, so the older git bundle in the project's
shared files cannot be pushed to it. That bundle is out of date. Clone from GitHub.

## Run the probe

The probe fetches every source in config/sources.yaml that is not paused, from the GitHub runner.

- It runs when config/sources.yaml or .github/workflows/probe.yml changes on main.
- To start it by hand: on GitHub, Actions, probe, Run workflow. Or:
  `gh api -X POST repos/makailma/rebid-radar/actions/workflows/probe.yml/dispatches -f ref=main`
- It commits raw/, text/ and runs/<run_id>/ as "run <run_id>: probe". Read runs/<run_id>/manifest.json.
- To try it on a laptop: `pip install -r requirements.txt`, then `python -m pytest -q`, then
  `python -m pipeline.probe`. A laptop run is a test. Only a runner run counts for gate G0.

## Run and read the daily run

The daily run runs the tests, fetches each launch source that has a parser, stages its rows, runs the verifier, builds
the site from the verified records and checks it. It does not deploy the site yet.

- It has three start times every day: 11:07, 15:37 and 20:37 UTC. GitHub can start a run hours late or drop
  it, so one day can show one, two or three runs. Only a run that finds the last request 12 hours old asks the
  agency. The others read the stored file and are marked "reused". A day with no run at all: check Actions, then STATE.md R-17.
  To start it by hand: on GitHub, Actions, daily, Run workflow. Or:
  `gh api -X POST repos/makailma/rebid-radar/actions/workflows/daily.yml/dispatches -f ref=main`
- It commits as "run <run_id>: daily, verifier success, site success". Either word can be "failure", and that also fails
  the job. A job that failed with no commit: read its first red step in Actions. It is most often Test.
- runs/<run_id>/manifest.json: what was fetched, rows in, staged and dropped, each drop with its reason.
- runs/<run_id>/checks.json: each check by source, the failing record IDs, and what was published.
- runs/<run_id>/site-checks.json: V6 to V11 on the site that run built, and what each browser check said. No such file in
  a run after 2026-12-31T0128Z: the site check did not finish. Read the Build and Check steps in Actions.
- data/staging/<source_id>.jsonl: what the pipeline read. data/records/<source_id>.jsonl: what passed. Only the
  verifier writes data/records/.
- V7 says "the run named has no log of the request": a run stopped between its fetch and its manifest. It clears by itself
  the next time the agency's site answers.
- A source that fails any check is held. Its file in data/records/ stays as it was.
- Held with "text stands above or below the table": the city added a page number, a date or a footnote, or a row the file
  does not frame. Open the stored file and look. If it is harmless, write a rule for that one text, with a test (SPEC R13).
- Held under V5 with "rows were dropped for a reason other than the hold-back list": read each drop's reason in the manifest. If
  the city now leaves staff cells blank, take always_filled off those two columns in config/registers.yaml and out of
  ARLINGTON_FILLED in pipeline/parse_registers.py. Do not raise dropped_rows_max to let a fault through.
- A run started less than 12 hours after the last request to an address does not ask again. It reads the stored
  file and marks the document "reused" in the manifest. Use this to test a code change without asking the agency
  again. An address that answered 401, 403 or 429 is never asked again. There is no switch to reopen one. That
  takes a code change and a yes from Makai.
- On a laptop: `python -m pipeline.daily`, `python -m verify.verify --run-id <run_id>`,
  `python -m web.build --run-id <run_id>`, then `python -m verify.site --run-id <run_id>`. V9 fails there while a file
  is not committed. V8 fails there without the browser: `(cd tests/browser && npm ci && npx playwright install --only-shell chromium)`. A laptop run is a test. Do not commit its runs/ folder.
- `python -m pytest -q` runs one test process per processor. Add `-n 0` to run them one at a time, and to use --pdb.

## Add a contract list

1. Probe the source first. See "Add an agency".
2. Add an entry to config/registers.yaml: the columns left to right, the field and rule for each, and always_filled on
   each column that every contract row fills (SPEC R17). Give no field to a column that holds staff names.
3. Add a parser to pipeline/parse_registers.py and name it in PARSERS. It stops on a layout it does not know,
   and it drops parts of rows by the same always_filled columns.
4. Add tests that read the stored file. Run the verifier on it. Add a fixture for any new way to fail.

## Add an agency

1. Find the agency's own public page or file for contracts, awards or agendas. No login, no paywall.
2. Add an entry to config/sources.yaml with a new id, the agency's name as it will appear on every page,
   kind, `status: candidate`, and the URLs.
3. Push. The probe runs. Read the new manifest: HTTP status, robots verdict, bytes, pages, pages without text.
4. If the sample is stored and holds rows with vendor, amount and end date, write or reuse a parser
   (registers) or queue it for the Extractor (agendas and letters), with tests.
5. Change its status to launch only after a run passes every verifier check for its records.
6. Record it in CHANGELOG.md and STATE.md.

A source that answers 401, 403 or 429, or that robots.txt closes, is not added. Do not work around it.

## Handle a FAIL

A FAIL review sets reviews/status.json to "under review". The next build shows the banner on every page.

1. Read the review in reviews/. Each finding names a file and line or a record ID.
2. Do not edit or delete the review, any log, or any raw file.
3. Fix the cause in code or config, with a test that fails before the fix and passes after it.
4. A wrong published value: fix the parser or the rule, with a test. The verifier never repairs a record. It
   holds the whole source until every record passes. Add the case to the corrections log,
   data/corrections.jsonl, one appended line per corrected value. Never edit a line.
5. The banner comes down only when a later review returns PASS or PASS WITH NOTES and resets status.json.
6. Record the FAIL and the fix in CHANGELOG.md.

A verifier fail in a daily run needs no action by itself. The site keeps its last good pages and shows their
date. If the same check fails on three straight runs, treat it as a FAIL.

## Rotate a key

No key lives in the repo, in a log or in a chat. Only Makai enters keys.

1. Create the new key in the provider's dashboard.
2. On GitHub: the repo, Settings, Secrets and variables, Actions. Update the secret of the same name.
3. Start the workflow that uses it by hand and confirm it passes.
4. Revoke the old key in the provider's dashboard.
5. Note the date in CHANGELOG.md. Never write the key or any part of it.

M0 to M4 use no keys. The first secret arrives at M5 for the email service.

## Stop or restart the Driver

- To stop it: set "Driver status" in STATE.md to STOPPED and push, or pause the scheduled task named
  "Rebid Radar Driver" in Claude.
- To restart it: set the line back to RUNNING, clear the failure count that stopped it, and say why in
  CHANGELOG.md.

## Change the bot's contact URL or pace

Edit `bot` in config/sources.yaml. Keep one request at a time and a pause of at least 1 second per host.
`min_hours_between_asks` is 12 when the file does not set it. Do not set it below 12 for a real run.
A push that changes config/sources.yaml starts a probe run.
