# RUNBOOK.md

Short steps for the jobs that come up. Commands run from the repo root.

## First push

Only Makai can do steps 1 and 2.

1. Open <https://github.com/new>. Owner: makailma. Name: `rebid-radar`. Visibility: Public. Add no README,
   no .gitignore and no license. Create the repository.
2. Open <https://github.com/apps/claude/installations/select_target>. Pick makailma. Under Repository access,
   choose "Only select repositories", pick `rebid-radar`, and save.
3. Claude pushes the files. They are kept as a git bundle in the project's shared files at
   `rebid-radar/rebid-radar.bundle`:

   ```
   git clone rebid-radar.bundle rebid-radar && cd rebid-radar
   git remote set-url origin https://github.com/makailma/rebid-radar.git
   git push -u origin main
   ```

4. The push starts the probe workflow, because config/sources.yaml is new.

## Run the probe

The probe fetches every source in config/sources.yaml that is not paused, from the GitHub runner.

- It runs when config/sources.yaml or .github/workflows/probe.yml changes on main.
- To start it by hand: on GitHub, Actions, probe, Run workflow. Or:
  `gh api -X POST repos/makailma/rebid-radar/actions/workflows/probe.yml/dispatches -f ref=main`
- It commits raw/, text/ and runs/<run_id>/ as "run <run_id>: probe". Read runs/<run_id>/manifest.json.
- To try it on a laptop: `pip install -r requirements.txt`, then `python -m pytest -q`, then
  `python -m pipeline.probe`. A laptop run is a test. Only a runner run counts for gate G0.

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
4. A wrong published value: the record is dropped by the verifier on the next run and the drop reason is in
   the manifest. Add the case to the corrections log.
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
