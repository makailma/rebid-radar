# CHANGELOG.md

Newest first. One entry per chat or Driver run: what passed, what failed, what is blocked on Makai.

## 2027-01-01, written 14:34 UTC: every page tells programs what it tells readers (Driver)

Failed
- The count of straight daily runs starts over, as planned: the site changed.
- Four fresh testers damaged private copies and filed 27 findings, some of them twice. None shows in what a reader sees on
  today's pages. All are fixed, with tests, but for one left open: a trade name typed with two spaces in config/trades.yaml fails V8.
  - Four claims in the first version of the block went beyond the page and are out: that the data is free, that one city's list
    covers Dallas-Fort Worth, that every row was read, and a change date older than the banner it dated.
  - Two honest cases would have held the site back: a file date printed with two spaces, and " ()." in a supplier's name.
  - Three older gaps in how the verifier reads a page: a code that hides a part from a browser only, words that spell a tag, and
    a letter that looks like a k.
- STATE.md said run 2026-12-31T1525Z read the stored file. It asked Arlington. Corrected.

Passed
- One JSON-LD block on each of the 14 pages: Organization, BreadcrumbList, FAQPage and Dataset (SPEC A9). V6 compares it with the
  verifier's own. V7 and V8 read it alone: no date, text or address that the page or the files do not give (SPEC A11).
- 720 tests pass. The live site built from run 2027-01-01T0143Z passes V6, V7, V8, V10, V11 and both browser checks.
- Runs 2026-12-31T1846Z, 2026-12-31T2140Z and 2027-01-01T0143Z, all from the schedule: 333 verified, V1 to V11 pass, both browser
  checks PASS. With 2026-12-31T1603Z the code of 2026-12-31 passed 4 straight.
- Run 2027-01-01T1433Z, by hand, on the new code: a real request (HTTP 200, the same file), the same rows, V1 to V11 pass, both
  browser checks PASS. 1 of 3.

Changed
- SPEC A9, A11 (new), V7 and V8, before the code.

Blocked on Makai
- Nothing new. B7, turning on GitHub Pages, is still open.

## 2026-12-31, written 16:05 UTC: the daily run builds and checks the site (Driver)

Failed
- Ten fresh testers, seven and then three, damaged private copies of the new code and filed 71 findings, some of them twice.
  None shows on today's pages. The real ones are fixed with a test each. SPEC R13, R17, R18 and V-D10 name the ones left as
  limits. STATE.md R-20 and web/README.md, item 4, hold two for later.
- The worst two: a held-back contract number that wraps onto two lines would have let the person's name it protects onto the
  pages, and a text past the table's outer edge would have been published cut short. Neither has happened. About a dozen
  others would have failed an honest day and kept the site down.
- The count of straight daily runs starts over, as planned: the code that ships changed.

Passed
- A row cut by a page break and a text that runs into the next cell are dropped, by the parser and by the verifier, each on
  its own reading (SPEC R17, R18). Today's file has neither: 339 rows in, 333 shown, 6 dropped, as before.
- The daily run builds the site, runs V6 to V11 and the two browser checks on it, and commits the result as
  runs/<run_id>/site-checks.json. V9 is built: it reads the run's own log. All eleven checks exist now.
- 670 tests pass, in four parts at once.
- Runs 2026-12-30T1837Z (a real request, HTTP 200, the same file), 2322Z and 2026-12-31T0128Z, all from the schedule: 333
  verified, V1 to V5 pass, no record changed. That met the count on the code before today's.
- Run 2026-12-31T1525Z, by hand, the first to build and check the site: 333 verified, V1 to V11 pass, both browser checks
  PASS. It does not count, because the last fixes came after it.
- Run 2026-12-31T1603Z, by hand, on the final code: the same rows, V1 to V11 pass, both browser checks PASS. 1 of 3.

Changed
- SPEC R13, R17 to R19, S11, V9, V-D13 to V-D15, W6 and W22, before the code. A run starts from main as it stands. An answer
  cut off part way is a logged failed fetch.

Blocked on Makai
- Nothing new. B7, turning on GitHub Pages, is still open.

## 2026-12-30, written 15:02 UTC: a clipping under every contract row (Driver)

Failed
- 24 faults found by five fresh testers on private copies. 7 showed on today's pages. 20 are fixed. 2 sit in the pipeline
  and the verifier, and 2 wait for a second agency's list. STATE.md and web/README.md name them.
- The browser checks were too weak: they passed 28 of 31 style sheets and 9 of 9 scripts that hid or changed a clipping.
  Now they fail all but 2 sheets, which act only under a pointer or a finger (SPEC V-D13).
- GitHub Pages could not be tested. It is off for the repo, and the workspace may not reach that setting.

Passed
- All 333 contract rows show their printed row from the stored file, amount marked, on the agency page and five trade
  pages. V11 draws each one again with a second PDF reader and compares the pixels.
- The live site, built from run 2026-12-30T0138Z: 14 pages, V6, V7, V8, V10 and V11 pass. 594 tests pass.
- Run 2026-12-30T0138Z, from the schedule: 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no record changed. 2 of 3
  on the merged code.

Changed
- SPEC W18, W21, V11, V-D10 and V-D13, before the code. Each clipping names its own columns beside it. A clipping is the
  row the record names, no longer the one row that matches.
- One fixture was mended: it put a part with a wrong sum into an image file, so the file could not be read at all. The
  part is well formed now, and the check still fails it.

Blocked on Makai
- B7: turn on GitHub Pages for the repo. Steps in STATE.md.

## 2026-12-29, written 23:37 UTC: first daily run on the merged code passed (Builder)

Failed
- Nothing. Not published yet: the count is 1 of 3 runs on the merged code, and none is from the schedule.

Passed
- Run 2026-12-29T2328Z, started by hand on commit c6133a5: 555 tests in 5 minutes 26 seconds on GitHub's runner,
  then 339 rows in, 333 verified, 6 dropped, V1 to V5 pass. It read the stored file. The published file is unchanged.

Blocked on Makai
- Nothing new.

## 2026-12-29, written 23:21 UTC: review finding F3 closed, branch m2-site merged (Builder)

Failed
- 9 page-check tests failed on the merged code before it was pushed. They read the live folders and named the
  dates of the morning they were written. Fixed: the site tests read a frozen copy, tests/site_repo/.
- Not fixed, named as known limits in SPEC V-D10: the first fetch comes from the pipeline's own log, and the
  hold-back list is kept by hand.
- Nothing is published. No daily run has run on the merged code yet.

Passed
- Spec first, then code: V1 holds the link and V4 the agency to config/sources.yaml, only the amount carries a
  basis, V5 holds a drop entry to five keys, a held-back row to the list's reason, and every dropped row to its
  contract number alone. Six new fixtures, each passed the old checker. 166 tests on main at 28efcfb.
- Notes N13, N14, N15, N17 and N18 of the second review: closed in the spec, the pipeline, two new tests and the
  page wording.
- Branch m2-site merged into main. 555 tests pass on the merged code.
- The live site built by hand from run 2026-12-29T2157Z: 14 pages pass V6, V7, V8, V10 and V11.

Blocked on Makai
- Nothing new. Still open before go-live: D3 and D4.

## 2026-12-29, 22:30 UTC check: gate G1 closed (Builder)

Failed
- Nothing failed. Open from the second review, for M2: finding F3 (5 kinds of damage the verifier passes, none in
  the data) and notes N13 to N18. They are next step 2 in STATE.md.

Passed
- Run 2026-12-29T1847Z, started by the schedule: a real request to Arlington, HTTP 200, the same file, 339 rows in,
  333 verified, 6 dropped, V1 to V5 pass, no record changed. Run 2026-12-29T2157Z, by the schedule, read the stored
  file and passed.
- G1 run count met on code fb792bb: runs 0042Z (by hand), 0312Z and 1847Z (by the schedule, the last with a real
  request). No commit touched pipeline/, verify/, config/, the workflows, the requirements or the tests in between.
- Second review: reviews/2026-12-29.md, PASS WITH NOTES, on main since 03:37 UTC.
- G1 closed, with 1 failure on the way. Phase M2 is open. Nothing is merged or published yet.

Blocked on Makai
- Nothing new.

## 2026-12-29, Driver run of 12:43 UTC: page checks built on branch m2-site (Driver)

Step taken: next step 4, M2 work on the branch while G1 waits. Nothing under pipeline/, verify/ or config/ changed on main.

Failed
- G1 did not close. No scheduled daily run started between 03:10 and 15:16 UTC. Count unchanged: 2 of 3 runs, 1 of 2
  from the schedule, 0 of 1 with a real request.
- The first version of the page checks was too weak. Six testers found 162 gaps and faults in about 1,550 cases. A right
  count under a wrong label passed, and so did text outside the main part of a page.
- The second version still let edits to the style sheet and the script through. Two more testers found 54 gaps and
  faults in 490 cases.
- The Driver broke the word "Arlington" in two in the home page table on a desk screen. The new browser check caught it.

Passed
- V6, V7, V8, V10 and V11 are built (verify/site.py, verify/pages.py, verify/style.py, verify/htmlread.py). The spec
  changed before the code each time. The built site, 14 pages from run 2026-12-29T0312Z, passes all five.
- The verifier writes each page again from the records and the approved wording and compares the two tag by tag. The
  style sheet, the script and the fonts are each held to one approved file by hash.
- New browser check, tests/browser/look.js: it reads the drawn pages at four widths. It passes the site and fails each of
  22 damaged style sheets.
- Site builder: a file older than 90 days and a site silent for 7 days are flagged, two files or an odd review flag no
  longer give a wrong page, and an ended term never shows time left.
- 547 tests pass on the branch at commit 5444692. main's own code and tests did not change.
- The second review is on main, merged at 03:37 UTC. G1 now waits on the run count alone.

Blocked on Makai
- Nothing new.

## 2026-12-29, kickoff chat continued: second review asked side by side with the runs (Builder, Fable 5.2)

Makai, 02:36 UTC, project chat: "can you figure out how to do g1 without having to wait for 3 runs?"

Failed
- The runs cannot be skipped without changing the gate. The count is 1 of 3 on commit fb792bb.
- The Builder drafted a narrower count rule that would have called the count met at once. Not applied. A count
  rule does not change on the day it is counted.

Changed
- The order only. The second review is asked for now and runs side by side with the daily runs. G1 closes when
  the review passes and the count is met. No threshold and no count rule changed.
- M2 work started on branch m2-site, on the Builder's reading of Makai's "continue". Nothing merges, deploys
  or publishes before G1 closes.

Blocked on Makai
- Nothing. Dropping the run rule itself would be his call. Not recommended.

## 2026-12-29, kickoff chat continued: two verifier gaps found and closed before the second review (Builder, Fable 5.2)

A failed gate is a design step in the model plan: Fable 5.2 at High, Max for the verifier. This chat ran on
Fable 5.2.

Failed
- The verifier passed 2 of 64 new kinds of damage in the Builder's own sweep: a record with its trade label left
  out, and a trade label naming other inputs. Both were gaps in V4. No published value was wrong.
- Nothing checked the hold-back list. A held-back contract in a record would have passed.
- The G1 run count was met on 2026-12-28 and is back to 1 of 3, because the fix changed verify/, pipeline/ and
  config/. The second review waits about a day.
- The scheduled run of 2026-12-28 started at 21:27 UTC. Its 11:07 UTC time passed with no run.

Passed
- Run 2026-12-28T2129Z, started by the schedule, with a real request to Arlington: HTTP 200, the same file,
  339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no record changed.
- The spec changed before the code: commit 872b617. Code: fb792bb.
- V4: every record carries the trade label exactly as the match words give it. No record carries a contract
  number on the hold-back list. V5: a row logged as held back is on the list, with its reason, named by its
  number alone. Rows dropped for another reason are capped at 5 a run.
- Six fixtures: trade_label_left_out, trade_label_with_other_inputs, held_back_contract_in_a_record,
  row_logged_as_held_back_that_the_list_does_not_name, held_back_row_logged_with_more_than_its_number,
  more_unread_rows_than_the_list_allows. Each fails its own check and no other. The first two passed the
  verifier at commit 29001fa. 59 fixtures in all, 158 tests pass.
- A second sweep of 16 cases against the new checks: the verifier fails all 16.
- The wait between requests to one address is 12 hours, was 20. R-18 closed.
- Run 2026-12-29T0042Z on the runner, commit fb792bb, by hand: 333 verified, V1 to V5 pass, no record changed.
  It read the stored file.

Blocked on Makai
- Nothing.

## 2026-12-28, kickoff chat continued: three start times for the daily run (Builder, Fable 5.2)

Failed
- The scheduled run due at 11:07 UTC had not started at 18:31 UTC, 7 hours 24 minutes late. GitHub showed no run
  queued or in progress. Yesterday's was 6 hours 13 minutes late.
- G1 stays open. Count unchanged: 2 of 3 runs, 1 of 2 from the schedule, 0 of 1 with a real request.

Changed
- .github/workflows/daily.yml: two more start times, 15:37 and 20:37 UTC, beside 11:07 UTC. Two lines.
  The 20-hour rule already keeps a day to one request to the agency. A run that finds a fresh request reads
  the stored file. RUNBOOK.md matches.
- Nothing in pipeline/, verify/ or config/ changed, so the G1 count stands. Tests not run again: no file they
  read changed since 152 passed on 2026-12-27.

Blocked on Makai
- Nothing.

## 2026-12-28, Driver run 2: today's scheduled run is late, G1 waits

Step taken: "Next step" 1, 2 and 4, read the runs, count for G1, record repo growth. No code, config, spec or
data changed.

Failed
- The daily run due at 11:07 UTC had not started at 12:48 UTC. This is the second day it is late.
- G1 stays open. Count unchanged: 2 of 3 runs, 1 of 2 from the schedule, 0 of 1 with a real request. This is not
  a gate failure. The failure count stays at 1.

Passed
- 152 tests on main at 9707f21, in the Driver's workspace.
- Run 2026-12-27T1722Z checked again on a private copy: V1 to V5 pass, the parser gives the staged file byte for
  byte, the published file differs only in the verified flag, and all 14 output hashes match. 339 rows in, 333
  published, 6 dropped with reasons.
- A rehearsal of the next run on a private copy, with a stub in place of Arlington's site: it asks for the file,
  V1 to V5 pass, no record changes. It does not count for G1.
- Repo growth: the scheduled run added 13,699 bytes (STATE.md R-3).

Blocked on Makai
- Nothing.

## 2026-12-27, kickoff chat continued: the schedule fired, Makai answered D1 and D2 (Builder, Fable 5.2)

No code, config, spec or data changed.

Failed
- The scheduled run started 6 hours 13 minutes late, at 17:20 UTC for 11:07 UTC.
- G1 stays open. Count: 2 of 3 runs, 1 of 2 from the schedule, 0 of 1 with a real request.
- New risk R-18: two scheduled runs under 20 hours apart, and the second asks the agency nothing that day.

Passed
- Run 2026-12-27T1722Z, the first run started by the schedule: 339 rows in, 333 verified, 6 dropped, V1 to V5
  pass, no record changed. It read the stored file.

Makai's answers
- D1: hold back the five rows whose supplier is a person's name alone. Already in force.
- D2: keep supply contracts on trade pages. Already in force. He tapped "Leave them off" on the card by
  mistake and corrected it in words in the same minute.

Makai's instruction, 20:17 UTC
- When something fails, find a fix and make it, without harm to the build and without a pile of new code.
  It is quoted in STATE.md under "Standing instruction" for the Driver.

Blocked on Makai
- Nothing.

## 2026-12-27, Driver run 1: the scheduled daily run is late

Step taken: "Next step" 1 and 2, read the runs and count for G1. No code, config, spec or data changed.

Failed
- The daily run due at 11:07 UTC had not started at 12:52 UTC. GitHub lists 0 scheduled runs for this repo, ever.
  The workflow is active and on main. Cause not proven. GitHub's docs allow delays and drops (STATE.md R-17).
- G1 stays open. Count: 1 of 3 runs, 0 of 2 from the schedule. This is not a gate failure. The count stays at 1.
- STATE.md R-3 said the manifest records repo growth. It does not. The line is corrected and the growth measured.

Passed
- 152 tests on main at c275279, in the Driver's workspace.
- Run 2026-12-27T0911Z checked again on a private copy: V1 to V5 pass, the parser gives the staged file byte for
  byte, the published file differs only in the verified flag, and all 14 output hashes match. 339 rows in, 333
  published, 6 dropped with reasons.

Blocked on Makai
- Nothing new. B6 is done: this run was on the planned model. D1 and D2 have no answer yet, so the defaults hold.

## 2026-12-27, kickoff chat continued: G1 review FAIL and the fix (Builder, Fable 5.2)

A failed gate is a design step in the model plan: Fable 5.2 at High, Max for the verifier. This chat ran on
Fable 5.2.

Failed
- Gate G1, first review: FAIL. reviews/2026-12-27.md. One failure counted at G1.
- F1. Two published values were wrong, in data/records/ in the public repo, runs 0751Z to 0806Z. No page existed.
  - arlington-24-0169-e26e9e2e, bid method: "Resoluti on". The list prints "Resoluti" and "on" on two lines.
    Now arlington-24-0169-6e0e1e15, value "Resoluti" and "on" as two lines.
  - arlington-26-0201a-k-b3a98b7f, supplier: "...NetSync/E SRI/PTG /Carasoft/.../U nisys". The list prints the
    name over four lines. Now arlington-26-0201a-k-d24370cb, the four lines as printed.
  - Cause: the parser joined the lines of a wrapped cell with a space. The verifier used the same rule, so it
    passed the wrong values and would have failed the right ones. A check that cannot fail is a defect.
- F2. The Reviewer damaged staged records in ten ways and the first verifier passed all ten.
- The 3 runs counted toward G1 were started by hand within 4 minutes (N2). They no longer count.
- The Arlington file was fetched 12 times in 93 minutes, and a 403 was asked again by the next run (N9).
- 6 of 339 rows are not published now, up from 1. Five are held back by choice. See below.

Passed
- The spec changed before the code: commits 1cf593a and 27dbd79. Code: 29001fa.
- Text rule: a text value is its quote, line for line. 184 wrapped cells keep their line breaks.
  Test that fails before the fix and passes after it: test_a_word_split_by_a_wrap_is_not_joined in
  tests/test_parse_registers.py. At commit 775c3ad the published value was "Resoluti on" and run
  2026-12-27T0806Z passed V2 and V3 on it. Fixtures wrapped_word_joined_with_a_space and
  wrapped_name_joined_with_spaces in tests/test_verify.py are that same state. Both fail V3 now.
- New verifier. It reads the stored PDF itself with PDFium along the drawn grid (verify/gridread.py) and checks
  every field of every record against the cell of its own row. It also checks the record ID, that no row is
  used twice, and that every contract row is one record or one dropped row. Its reading and the pipeline's
  agree on all 3,729 cells of the stored file. A test holds the verifier to PDFium and the pipeline to
  pdfplumber and pypdf.
- One fixture for each of the ten F2 cases. All ten fail their check now. 53 fixtures in all, 152 tests pass.
- Corrections log started: data/corrections.jsonl, 2 lines.
- Record IDs changed for every record. The hash now ignores where the text wraps.
- Ask rules: one address at most once in 20 hours, and a refused address is not asked again. Two tests.
- Run 2026-12-27T0911Z on the runner, fixed code: 339 rows in, 333 verified, 6 dropped with reasons, V1 to V5
  pass. It read the stored file and made no request to Arlington.

Held back
- 26-0110, 26-0043, 26-0023, 22-0003AR4, 26-0101: the supplier is printed as a person's name with no business
  name (N4). Held back in config/registers.yaml under hard rule 4 until Makai decides.

Needs Makai
- D1: show or hold back the five rows above. Default in force: held back.
- D2: keep or leave off supply contracts on trade pages (N1). Default in force: kept.

## 2026-12-27, kickoff chat continued: G1 runs, trade words, Dallas (Builder, Fable 5.2)

Failed
- Dallas reports cannot be read by rule. Each entry names its vendor inside a sentence. They wait for the
  Extractor at M4, as Fort Worth does. Until then only Arlington is published.
- 283 of 338 verified rows still match no trade. 5 trades have 5 rows or more.
- G1 is open. The Reviewer pass on 15 records has not happened.

Passed
- 6 daily runs on the runner, all passed: 2026-12-27T0751Z, 0757Z, 0759Z, 0803Z, 0804Z, 0806Z. The last 3 ran
  on the final M1 code and config. Each read 339 rows, verified 338 and dropped 1 with a reason.
- config/trades.yaml: 7 match words added after reading every unmatched bid name. Mowing and grounds: grounds
  maint, landscape bed maintenance, gardening services, vegetation maintenance. Pest control: mosquito control.
  Concrete and paving: crack sealing, pavement leveling. Rows with a trade went from 47 to 55. No word removed.
- The pipeline's trade matcher and the verifier's own matcher agree on all 338 rows.

Blocked on Makai
- Nothing. One offer, not built: add trades for work the list holds and the 12 trades miss (fire protection,
  doors and glass, generators, irrigation, street sweeping).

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
