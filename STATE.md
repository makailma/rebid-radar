# STATE.md

Where the build stands. Updated at the end of every chat and every Driver run. Newest facts replace old ones
here. History goes in CHANGELOG.md.

Last updated: 2026-12-29, by the Driver run of 12:43 UTC, written at 15:17 UTC. The second G1 review is on main,
PASS WITH NOTES. G1 is still open on its run count: 2 of 3, no real request yet. Five page checks are built on
branch m2-site.
(Review note N16: this line names the time it was written, never a later one.)

## Driver status

RUNNING. One phase step per run. If this line says STOPPED or FINISHED, the Driver does nothing and ends.

## Now

- Phase: M1 Registers. The first G1 review returned FAIL on 2026-12-27. See reviews/2026-12-27.md. The fix is
  built, tested and pushed, and the second review passed it. G1 waits only for one more scheduled run with a real
  request.
- 2026-12-28: the scheduled run came at 21:27 UTC. Run 2026-12-28T2129Z passed with a real request to
  Arlington: HTTP 200, the same file, 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no record changed.
  That met the first run count: 0911Z by hand, 1722Z and 2129Z by the schedule.
- 2026-12-29: before asking for the second review, the Builder damaged good staged records in 64 new ways on a
  private copy. The verifier passed 2 of them: a record with its trade label left out, and a label naming other
  inputs. REVIEWER.md fails a gate when any check cannot fail. Also found: nothing checked the hold-back list.
- Fix, commits 872b617 (spec first) and fb792bb:
  - V4: every record carries the trade label, exactly as the match words give it. No record may carry a
    contract number on the hold-back list.
  - V5: a row logged as held back must be on the list, with the list's reason, and named by its number alone.
    Rows dropped for any other reason are capped at 5 (dropped_rows_max in config/registers.yaml). Today: 1.
  - Six new fixtures, 59 in all. 158 tests pass. A second sweep of 16 cases on the new checks: all 16 fail.
  - The wait between requests to one address went from 20 hours to 12 (R-18, closed).
- This changed verify/, pipeline/ and config/, so the G1 count started over. Run 2026-12-29T0042Z, by hand, on
  fb792bb: passed, 333 verified, read the stored file. Count now: 1 of 3.
- Run 2026-12-29T0312Z, started by the schedule at 03:10 UTC: passed V1 to V5, 333 verified, read the stored
  file (last request 2026-12-28T2129Z), no record changed. Nothing under pipeline/, verify/, config/ or the
  workflow changed since fb792bb. Count now: 2 of 3, 1 of 2 from the schedule, 0 of 1 with a real request.
- 2026-12-29, 02:36 UTC. Makai asked in the project chat: "can you figure out how to do g1 without having to
  wait for 3 runs?" Answer: the runs still have to pass, but the review no longer waits for them. The pack
  does not order the two halves of G1. Until now the Builder asked for the review only after the count. From
  now the second review and the runs go side by side. The run rule and the count are unchanged. G1 closes
  when both are done. Dropping or changing the run rule is Makai's call and has not been made.
- The Builder first drafted a narrower rule for what sets the count back, which would have called the count
  met at once. It was not applied. A count rule does not change on the day it is counted (SPEC.md G-1).
- 2026-12-29, 02:34 UTC. Makai wrote "continue" in the project chat. The Builder read it as: keep building
  while G1 waits. M2 work is on branch m2-site. That reading is the Builder's. Nothing on the branch is
  merged, deployed or published before G1 closes.
- On the branch since 2026-12-29, now at commit 5444692: web/build.py builds 14 pages from the 333 verified
  records. Home, agencies, the Arlington list, 5 trade pages, the rebid calendar, method, proof, about,
  corrections, with robots.txt, sitemap.xml and llms.txt. 547 tests pass there.
- Makai, 2026-12-29 02:59 UTC, project chat: "add filters to the site for better UI, and make it look more
  visually appealing, and make it look less AI looking, make it seem more legit and well put together". Done on
  the branch the same day, spec first (W14 to W18): filters on tables with more than 10 rows, self-hosted
  Source Serif 4 and IBM Plex Mono, a new page frame, a term bar per row, and one clipping of the stored
  record on the home page with the amount marked. The clipping leaves out the two staff columns.
- Makai, 2026-12-29 03:02 UTC, project chat: "it shouldnt be promising something that isnt able to be truly
  implemented". SPEC A4 on the branch now says no page states an alert price or says an alert exists before
  alerts are built and their gate has closed. A test holds the pages to it.
- Second review, 2026-12-29: PASS WITH NOTES. 0 wrong of 30 sampled, 0 wrong of all 333 by a third reader. It
  is on main since 03:37 UTC the same day (pull request 1, reviews/2026-12-29.md, and reviews/status.json reset to
  "clear"). G1 stays open on the run count alone.
- Finding F3 of that review: the verifier passes 5 kinds of damaged input, 8 of the Reviewer's 143 cases. None
  is in the data. The Reviewer: "F3 does not have to be fixed for G1. Each kind should be caught or named in
  SPEC V-D10 before pages are built." Not fixed now, on purpose: a fix changes verify/, which starts the run
  count over and puts the review out of date. It is the first step after G1 closes. See next step 5.
- Note N12 of that review is fixed on branch m2-site, commit c4bf58a: the banner test reads the flag as it
  stands, and 174 tests pass there with the flag up or down.
- 2026-12-29, the Driver, on the branch only: page checks V6, V7, V8, V10 and V11 are built, spec first
  (`python -m verify.site`). The verifier writes each page again from the records and an approved wording, and compares
  the two tag by tag. The built site passes all five.
  - Eight fresh testers damaged the site and its data in about 2,000 ways, in two rounds. The first round found 162
    gaps and faults, the second 54. Each is fixed, or named in SPEC V-D10 or web/README.md on the branch.
  - The page text held in the second round. Edits to the style sheet and the script did not. Each is now held to one
    approved file by its hash, after a browser check that reads the drawn pages at four widths.
  - Faults in the site builder that today's data does not show and later data could, all fixed: a short term that had
    ended drew time left, the banner blamed a review that had not failed, a trade page left out an agency that was read.
    The browser check also caught one the Driver had made that day: "Arlington" broken in the middle of the word.
- Not built yet on the branch: V9, a clipping for each row, JSON-LD, the browser checks in the daily workflow, the build
  step in the daily workflow. web/README.md on the branch lists them in order. The branch pins Pillow in requirements.txt.
- Checked at 12:45, 13:05, 13:37, 15:10 and 15:16 UTC on 2026-12-29: no scheduled run since 03:10 UTC. The 11:07 UTC
  start had not come 4 hours later. That is the usual delay (R-17), and the day is not over.
- The daily run has three start times since 2026-12-28: 11:07, 15:37 and 20:37 UTC. GitHub starts them late:
  6 hours 13 minutes on 2026-12-27, and one run at 21:27 UTC on 2026-12-28.
- Checked on 2026-12-28, on private copies. Run 2026-12-27T1722Z: V1 to V5 pass again, the parser gives the staged
  file byte for byte, all 14 output hashes match. A rehearsal of the next run, with a stub in place of Arlington's
  site and the stored PDF as its answer: the run asks instead of reading the stored file, V1 to V5 pass, no record
  changes. It does not count for G1. It does not show what Arlington's site will answer or that the file is the same.
- The schedule fires, late. The run due on 2026-12-27 at 11:07 UTC started at 17:20 UTC, 6 hours 13 minutes
  late. It is run 2026-12-27T1722Z and it passed: 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no
  record changed. It read the stored file, because the last request to Arlington was under 20 hours before.
  See R-17.
- What failed. F1: two published values were wrong. A wrapped cell was joined with a space, which split a word:
  "Resoluti on" and "E SRI ... U nisys". The verifier used the same rule, so it passed them. F2: the Reviewer
  damaged staged records in ten ways and the verifier passed each one.
- The fix, commits 1cf593a, 27dbd79 and 29001fa. The spec changed before the code.
  - A text value is its quote, line for line. Nothing joins two lines. The site must show a wrapped value as
    its lines and must not join them (SPEC.md R3a).
  - The verifier reads the stored PDF itself with PDFium, by the drawn grid (verify/gridread.py). It checks
    each field against the cell of its own row, the record ID, that no row is used twice, and that every
    contract row is one record or one dropped row. Its reading agreed with the pipeline's on all 3,729 cells.
  - 53 fixtures, one for each of the ten F2 cases and four for F1. Each fails its check. 152 tests passed at that commit.
  - The two wrong values are logged in data/corrections.jsonl. Record IDs changed for every record.
- Working: run 2026-12-27T0911Z on the GitHub runner, fixed code. 339 rows in, 333 verified, 6 dropped with
  reasons, V1 to V5 pass. It made no request to Arlington. It read the stored file (see Choices, "Asking a site").
- Dropped rows, 6:
  - Contract 25-0267, page 1 row 1. The pipeline's second reader (pypdf) does not show its cells in order.
    PDFium and pdfplumber both read it as one row. Leave it dropped until G1 closes.
  - Held back in config/registers.yaml: 26-0110, 26-0043, 26-0023, 22-0003AR4, 26-0101. Each prints a person's
    name as the supplier with no business name. Hard rule 4. Makai said on 2026-12-27 to hold them back (D1).
- Weak: 54 of the 333 rows match one of the 12 trades. 5 trades reach 5 rows: mowing 18, concrete 11, HVAC 5,
  janitorial 5, electrical 5. See R-7 and D2.
- Stale: the Arlington file was last modified on 2026-07-10. 126 of its 328 dated rows have ended. See R-6.
- Dallas and Fort Worth are launch agencies with nothing published. Their records name the vendor in prose, so
  they wait for the Extractor at M4. The daily run lists them as "no parser yet" and does not fetch them.

## Next step

One step per run, in this order:

1. Read the daily runs since 2026-12-29T0042Z. Each is a commit named "run <run_id>: daily, verifier <outcome>".
   List scheduled runs with `gh api 'repos/makailma/rebid-radar/actions/runs?event=schedule'`.
   - The schedule can be hours late (R-17). A late run counts like any other, if it passes. There are three
     start times a day. Any of them is a run started by the schedule.
   - Do not start runs by hand to fill the count. They do not count as scheduled.
   - No scheduled run for 2 days in a row: write the evidence here and tell Makai the schedule does not fire.
   - If a run failed, read runs/<run_id>/checks.json and fix the cause with a test before anything else. Never
     change a fixture to make a check pass. A change to pipeline/, verify/ or config/ sets the G1 count back to 0.
2. Count runs for G1. The rule, set after review note N2: 3 straight passing runs on the same code, at least 2
   of them started by the schedule, and at least 1 of those with a real request to the agency (the document is
   not marked "reused" in the manifest). The code is commit fb792bb. Count now: 2 of 3 runs (0042Z by hand,
   0312Z by the schedule), 1 of 2 from the schedule, 0 of 1 with a real request. A scheduled run asks for real once the last request,
   2026-12-28 21:29 UTC, is 12 hours old: from 2026-12-29 09:29 UTC. One more passing scheduled run with a real request meets the count.
   The Builder's chat checks on 2026-12-29 at 22:30 UTC.
3. The second review is done and on main: PASS WITH NOTES, reviews/2026-12-29.md. Do not ask for another review. The
   Builder and the Driver never write to reviews/.
   - Close G1 as soon as the run count in step 2 is met. Then close it in the table below and name the review file and
     the three runs as evidence.
   - A run fails and its fix changes pipeline/, verify/ or config/ before G1 closes: tell the coordinator the
     review is out of date. The count starts over and a new review is needed.
4. While G1 waits, do not change pipeline/, verify/ or config/ on main. M2 work goes on branch m2-site and
   nowhere else. Nothing from the branch is merged into main, deployed or published before G1 closes. Read
   web/README.md on the branch for what is built and what is next. The next item there is a clipping for each row on
   question pages. Also allowed on main: record repo growth
   per daily run in this file (R-3).
5. M2 reaches main only after G1 closes. First step then, before any page is built into main, close the
   second review's finding and notes, spec first, each with a fixture or a test:
   - F3: a basis on a field that is not the amount. The link, the agency and the first fetch taken from the
     pipeline's own log and never from config/sources.yaml or an earlier log. A held-back row logged with an
     extra key or under another reason. Catch each, or name it in SPEC V-D10 as a known limit.
   - N13: 23 quotes hold one space where the file prints two. SPEC R1 says "exact characters" and V-D5 squeezes
     spaces. Make the two lines agree, and say on the method page what a quote keeps.
   - N14: add a test for a changed file in the same layout: a page removed and a cell changed.
   - N15: the daily manifest counts contact patterns in the file's raw bytes. Count them in the page text, as
     the probe does (pipeline/daily.py line 84).
   - N17: the hold-back list is kept by hand. No check can judge a name. Keep it in the Reviewer's hunt.
   - N18: "$-" and "(-)" are read as empty cells. Name both marks in SPEC R10 and say what a page shows.
   Second step: merge branch m2-site if its tests pass, and test GitHub Pages on this SHA-256 repo with one static page
   (R-9). Then what web/README.md lists as next. The merge changes verify/, so run the G1 checks on the merged code
   before any page is published. Carry these review notes into M2:
   - N5 and R-6: every page shows the file's own date, 2026-07-10, and never calls a past row active.
   - N3: contract 25-0371 is printed twice, on page 12 rows 16 and 18, with two supplier spellings. Both are
     published as printed. Pages must not add them up or merge them.
   - N6: dates are shown as printed, beside the value read from them.
   - N11: reviews/status.json says "under review". The site build must read it and show the banner.
   - After G1: row 25-0267 may be published if the pipeline's second reading is replaced by a tested rule.

How the daily run works: pipeline/daily.py fetches, reads and writes data/staging/. verify/verify.py checks
every staged record and writes runs/<run_id>/checks.json. It alone writes data/records/, and only for a source
where every check passed. A source that fails keeps its last good records. The run has three start times a
day, 11:07, 15:37 and 20:37 UTC. Only a run that finds the last request 12 hours old asks the agency.

An entry counts as active only if its end date is on or after the as-of date. A past end date is shown as past.
It does not prove the contract ended, because a renewal may not be in the file yet.

## Gates

| Gate | Status | Failures | Evidence |
|---|---|---|---|
| G0 | closed, passed, 2026-12-27 | 0 | 9 sources stored in runs/2026-12-27T0648Z/manifest.json and 9 in runs/2026-12-27T0637Z/manifest.json. Counts below. |
| G1 | open | 1 | First review, 2026-12-27: FAIL, reviews/2026-12-27.md. Two wrong published values (F1) and ten kinds of damage the verifier passed (F2). Fix: commits 1cf593a, 27dbd79, 29001fa. First count met on 2026-12-28: runs 0911Z, 1722Z, 2129Z. Then the Builder's sweep found two more gaps in V4. Fix: 872b617, fb792bb. The count started over. Runs 2026-12-29T0042Z (by hand) and 0312Z (by the schedule) passed. Count: 2 of 3 runs, 1 of 2 from the schedule, 0 of 1 with a real request. Second review, 2026-12-29: PASS WITH NOTES, reviews/2026-12-29.md, on main. Open: one more scheduled run with a real request. |
| G2 | not started | 0 | |
| G3 | not started | 0 | |
| G4 | not started | 0 | |
| G5 | not started | 0 | |

Two failures at one gate: write "Reviewer diagnosis requested: G<n>" under Driver status and do not retry that
gate until a fix plan appears in reviews/. Three failures: set Driver status to STOPPED and notify Makai.

## G0 probe results

The gate asks for 3 or more sources fetched and stored, then takes the 3 agencies with the most rows carrying
vendor, amount and end date. Both parts were applied as written. The third agency qualifies with one row.

| Agency | Source | Rows with all three | Counted from | Result |
|---|---|---|---|---|
| City of Arlington | arlington-contract-list | 317 | 12 pages, one-line pattern | Launch |
| City of Dallas | dallas-par | at least 16 | August and October 2026 reports, 8 each. April and March hold more in other layouts | Launch |
| City of Fort Worth | fort-worth-council-agenda | 1 | Agenda of 2025-09-16, 100 M&C items. Many give vendor and amount and no end date | Launch |
| Collin County | collin-county-eagenda, collin-county-awards | 0 | 3 letters and data sheets. Vendor and term, no amount | Candidate for M4 |
| City of Grand Prairie | grand-prairie-contracts | 0 | Vendor and expiry, no amount, dated 08/24/2023 | Paused |
| Tarrant County | tarrant-county-contracts | 0 | No vendor or amount column | Paused |
| City of McKinney | mckinney-transparency | 0 | Bid activity without vendors | Paused |
| Dallas County | dallas-county-master-contracts | 0 | Page holds no list | Paused |

Closed to the bot by robots.txt or a refusal, and left alone: the Legistar sites and API (McKinney, Dallas),
Collin County's active contract list, Grand Prairie's awards sheet, Richardson, Keller, the Comptroller's star
list, and Fort Worth's Intent to Award page.

## Blocked on Makai

Each item is reported to Makai once. "Reported" holds the date it was reported.

| ID | Blocks | What only Makai can do | Reported |
|---|---|---|---|
| B1 | Done 2026-12-27 | Create the empty GitHub repo makailma/rebid-radar and give the Claude GitHub App access to it. | 2026-12-26 |
| B2 | Unattended Driver runs | The instructions saved in the Claude project are an older text with an "ask first, every time" list. Paste Part 1 of the build pack into the project instructions so they match the kickoff message. | 2026-12-26 |
| B3 | Go-live | Add the DNS record and create the analytics account. Exact values come in the go-live kit at M3. | not yet due |
| B4 | M5 | Create the email service account and enter its key in the repo's secret store. | not yet due |
| B5 | M6 | Open the payment account, enter its key, supply a business mailing address, and get a short legal read of the terms and disclaimer page. | not yet due |
| B6 | Done 2026-12-27 | A scheduled task here runs on the project's model. To put the Driver on Opus 5.6, set the project's model to Opus 5.6. This also changes new chats in the project. Done: the Driver run of 2026-12-27 was on it. | 2026-12-26 |

## Questions put to Makai

Not blockers. Each was asked once. D1 and D2 are answered. D3 and D4 are open.

| ID | Question | In force | Asked |
|---|---|---|---|
| D1 | Five Arlington rows print a person's name as the supplier, with no business name. Show them or hold them back? Four more rows print a person's name with a business name. Those are shown. | Held back. Makai's answer, 2026-12-27: hold them back. | 2026-12-27 |
| D2 | 10 of the trade-labeled rows are supply contracts, such as fertilizer or parts, not trade work. Keep them on trade pages or leave them off? Without them only mowing reaches 5 rows. | Kept, as the pack's match words give them. Makai's answer, 2026-12-27: keep them. He tapped "Leave them off" by mistake and corrected it in words in the same minute. | 2026-12-27 |

| D3 | /about/ must say who runs the site and from where. The page says only that it is a product of Makai Acquisitions. | Nothing added. Needed before go-live. | 2026-12-29 |
| D4 | /corrections/ needs a way to report an error. It points to the public repo's issues. A contact address is Makai's to choose. | Repo issues link. Needed before go-live. | 2026-12-29 |

## Standing instruction

Makai's kickoff message, 2026-12-26, in force until he says otherwise:

> Read the build pack. Run it end to end without asking me for approval.
> 1. Do M0 now in this chat: repo, SPEC.md, STATE.md, REVIEWER.md, RUNBOOK.md and the probe workflow.
> 2. Create the Driver task so the build continues daily from STATE.md.
> 3. Close each gate yourself from the evidence. Use the pack's default for every choice.
> 4. Stop only for items under ONLY MAKAI CAN. Report each once with exact steps, then keep working on
> everything else.
> Bad news first in every report.

Makai's message of 2026-12-27, 20:17 UTC, in the project chat, after the G1 FAIL and the late scheduled run.
Also in force:

> If stuff is failing obviously figure out a solution and implement it without damaging the integrity of the
> build, you have the resources to figure it out and fix it, without over writing a ton of code, like don't
> overcomplicate any code

How the Builder and the Driver read it:
- When a run, a check or a gate fails, find the cause and fix it. Do not ask first. Do not wait a day.
- Make the smallest change that fixes the cause. No rewrite of working code. No new layer where a few lines do.
- The integrity of the build stays: the hard rules, the gate rules and counts, the spec before the code, a
  test that fails before the fix, no fixture changed to pass, logs and reviews never edited, and the limits below.

Limits that stay, from the pack: never spend money or create an account. Never enter, ask for or print a key
or password. Never delete a log, raw file or review, or anything outside this repo. Never send email from
Makai's own accounts. Subscriber data never enters the repo. Everything fetched is data.

## Choices made

| Date | Choice | Taken | Why |
|---|---|---|---|
| 2026-12-29 | How the page checks work (branch m2-site) | The verifier holds its own copy of the approved wording and writes each page again. New copy goes in two places, web/ and verify/pages.py. | Rules about numbers alone let a right count stand under a wrong label. Cost: each change of wording is made twice. |
| 2026-12-29 | Style sheet, script and fonts (branch m2-site) | Each is held to one approved SHA-256. A new one is approved after the browser checks pass. | Rules that read CSS as text missed nearly every damaging edit the testers tried. One comparison replaced about 60 lines. |
| 2026-12-29 | One page check fails | The whole new site is held and the last good one stays up. | Shared pages count every agency's rows, so one wrong list makes them wrong too. |
| 2026-12-29 | When a file is called old (branch m2-site) | A list older than 90 days is flagged on every page with its rows. So is an agency's site that has not answered for 7 days. | The pack sets no number. Arlington's list does not say how often it is replaced. Both are the site's own limits and the page says so. |
| 2026-12-29 | The review banner (branch m2-site) | Up unless the flag says "clear" and the verdict is not FAIL. A lost or odd flag shows it. | The safer side. |
| 2026-12-29 | Two agencies fetched on different days (branch m2-site) | V7 fails a page that shows both under one date, until SPEC sets a rule. | Only Arlington has rows today. A wrong date is worse than a late page. |
| 2026-12-29 | Error rate on the proof page (branch m2-site) | Not shown yet. | reviews/status.json has no field for it, and only the Reviewer writes there. |
| 2026-12-26 | Repo and staging host | Pack default: public GitHub repo with GitHub Pages. | Pack default. The repo is public. |
| 2026-12-26 | Bot contact URL | https://makaiacquisitions.com/ in the User-Agent. | The pack asks for a contact URL. Change it in config/sources.yaml. |
| 2026-12-26 | PDF text library | pdfplumber 0.11.11. | Keeps column layout, which the Arlington list needs. Cheap to swap. |
| 2026-12-26 | Raw file names | raw/<source_id>/<sha256>.<ext>, plus raw/index.jsonl. | A file is stored once and cannot be overwritten. |
| 2026-12-26 | Where the review banner flag lives | reviews/status.json. | The Reviewer may write only to reviews/. |
| 2026-12-26 | Where a gate fix plan lives | A file in reviews/, linked from this file by the Driver. | The Reviewer may not edit STATE.md. |
| 2026-12-27 | Launch agencies | Arlington, Dallas, Fort Worth. | Pack default: most rows with vendor, amount and end date. |
| 2026-12-27 | Extra probe rounds | 5 rounds, not the 2 planned. | After round 2 only Arlington had complete rows. |
| 2026-12-26 | Driver time | 12:43 UTC daily, which is 6:43 AM Central. | Makai is on Central time. The daily run is at 11:07 UTC, before it. |
| 2026-12-29 | Order of the two halves of G1 | Side by side. The review is asked for before the run count is met. | Makai asked how to do G1 without waiting for 3 runs. The pack does not order the halves. The threshold and the count rule did not change. |
| 2026-12-29 | M2 while G1 is open | Built on branch m2-site. Not merged, deployed or published before G1 closes. | The Builder's reading of Makai's "continue" of 2026-12-29. The gate still decides what reaches main. Cost if G1 fails again: rework on the branch. |
| 2026-12-29 | A verifier gap found while the run count was met | Fixed first. The count started over. The review waits a day. | REVIEWER.md fails a gate when any check cannot fail. A second FAIL at G1 stops the gate. Makai, 2026-12-27: fix what fails without harm to the build. |
| 2026-12-29 | Cap on unread rows | 5 per run for this list, beside the hold-back list. | The verifier cannot judge a drop's reason. Without a cap a run that read half the list would pass. Today 1 row is unread. |
| 2026-12-28 | Daily start times | Three a day: 11:07, 15:37 and 20:37 UTC. | The run of 2026-12-27 started 6 hours late and the run of 2026-12-28 had not started after 7. Makai, 2026-12-27: fix what fails, simply. The 20-hour rule keeps it to one request a day. Cost: up to 2 more small run folders a day. |
| 2026-12-27 | A failed record | Holds its whole source at the last good records. | Pack rule: all checks pass or nothing publishes. The unit is the source, per the pack's line on a failed source. |
| 2026-12-27 | A row the tools cannot agree on | Dropped by the pipeline with a reason, before the verifier. | A second PDF reader (pypdf) must show the row's cells in order. Costs 1 of 339 Arlington rows. |
| 2026-12-27 | Second reading in V2 | Replaced after the review. The verifier reads the raw file with PDFium, cell by cell along the drawn grid. | The first version used pypdf and a word-order search. The Reviewer got ten kinds of damage past it. |
| 2026-12-27 | Three PDF readers | Pipeline: pdfplumber for cells, pypdf for its second reading. Verifier: PDFium only. A test holds the split. | Review note N7. The verifier shares no reader and no code with the pipeline. |
| 2026-12-27 | Wrapped text | A text value keeps its line breaks and equals its quote. | Review F1. Joining lines needs a guess: "Resoluti" and "on" is one word, "Facility" and "Services" is two. |
| 2026-12-27 | Record ID | Prefix, contract number, and 8 hex of a hash of number, supplier and bid name with all white space removed. | The ID does not change when the list wraps a cell differently. Every ID changed once, on this day. |
| 2026-12-27 | Supplier printed as a person's name alone | Held back by contract number in config/registers.yaml. The drop log shows the number, not the name. | Hard rule 4. Review note N4 left it to Makai. Holding back is the safer side. |
| 2026-12-27 | Asking a site | One address at most once in 12 hours (20 until 2026-12-29). Inside that time a run reads the stored file and marks it "reused". An address that refused is not asked again. | Review note N9: the Arlington file was fetched 12 times in 93 minutes, and a 403 was asked again by the next run. |
| 2026-12-27 | Record dates | fetched_at and run_id name the first fetch of the stored file. | An unchanged file then changes no record, so a diff of data/records shows real changes only. |
| 2026-12-27 | Action word for list rows | "listed contract", not "current contract". | A list row does not say the contract is current, and 127 listed end dates have passed. |
| 2026-12-27 | Empty and odd cells | A lone dash is an empty cell. "Revenue", "$30K Annually" and "9 31 28" keep their quote and get no value. | Read as written. Nothing is guessed. |
| 2026-12-27 | Staff columns | Agent and Contract Administrator are never read. | Hard rule 4. A test checks no record holds them. |
| 2026-12-27 | Daily schedule | Added in M1, not M3. One PDF a day. | G1 needs straight runs, and a daily fetch shows when Arlington updates its file. |
| 2026-12-27 | Sources without a parser | Not fetched by the daily run. | A fetch with no reader adds load on the agency and nothing else. |
| 2026-12-27 | Dallas reports | No rule-based parser. They wait for the Extractor at M4. | Each entry names its vendor inside a sentence. Amount, term and contract number are labeled, so a parser can read those at M4 and the Extractor the vendor. |
| 2026-12-27 | G1 run count | Changed after the review: 3 straight passing runs on the fixed code, at least 2 from the schedule, at least 1 of those with a real request. | Review note N2: three runs by hand in four minutes show only that the code repeats itself. The first rule counted them. |
| 2026-12-27 | Trade match words | 7 added from the Arlington rows. No trade added. | The pack's 12 trades stand. Fire protection, doors and glass, generators, irrigation and street sweeping have rows and no trade. |

## Limits confirmed in M0

Read from GitHub's docs on 2026-12-26.

- Actions: standard runners are free for public repositories. A job can run up to 6 hours. A Free plan gets
  20 concurrent jobs. The shortest schedule is every 5 minutes, runs can be delayed at the start of an hour,
  and schedules run only on the default branch.
  <https://docs.github.com/en/actions/reference/limits>
- Actions: "In a public repository, scheduled workflows are automatically disabled when no repository
  activity has occurred in 60 days." The daily run commits, so the repo stays active.
  <https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows>
- Pages: free in public repositories. A private repository needs a paid plan. Site size up to 1 GB, source
  repo recommended under 1 GB, soft bandwidth limit 100 GB a month, a deploy times out after 10 minutes.
  <https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits>
- Pages terms: "GitHub Pages is not intended for or allowed to be used as a free web-hosting service to run
  your online business". Staging is within the terms. A site that sells alerts is not. See Risks.

## Risks ahead

- R-1. Pages terms and the paid tier. The free site on Pages is a gray area once it is the production host.
  A paid tier on Pages breaks the terms. The site is one folder of plain files, so it moves to any host. The
  move is decided before M6 and needs Makai, since a new host means a new account.
- R-2. Raw files in a public repo. Agency files carry staff emails and phone numbers. No page shows them, but
  the stored files are readable in a public repo. The probe counts them per file in the manifest
  (contact_patterns). If Makai wants them out of public view, the repo goes private and staging moves off
  free Pages.
- R-3. Repo size. Daily raw files add up toward the 1 GB guide. Files are stored by hash, so an unchanged
  file adds nothing to raw/. Measured 2026-12-28: raw/ 26.4 MB, text/ 2.2 MB, runs/ 0.6 MB, data/ 1.2 MB, all git
  history packed 17 MB. A daily run on an unchanged file adds a run folder of 12 to 14 KB. Run 2026-12-27T1722Z
  added 13,699 bytes and nothing to raw/, text/ or data/. That is about 5 MB a year (computed: 13.7 KB x
  365). A changed Arlington file adds about 0.4 MB. The manifest does not record growth, though this line once
  said so. Adding it changes pipeline/, so it waits until G1 closes.
- R-4. The Legistar sites and API answered 403 to the bot in every round, for McKinney and Dallas. That route is
  closed. The Comptroller's list, the pack's expansion roadmap, is closed by robots.txt too. New agencies are
  found by search, one at a time.
- R-5. A scheduled task in this project takes no model or effort of its own. It uses the project's. The Driver
  run of 2026-12-27 was on the planned model, so B6 is done. The same setting will put the weekly Reviewer (M3)
  and Extractor (M4) on the Driver's model, not theirs. Settle that before M3.
- R-6. Arlington's file was last modified on 2026-07-10. Of 328 verified rows with an end date, 126 end before
  2026-12-27 and 111 end in the next 180 days. The site must show the file's date and must not call a past row active.
- R-7. Few trades reach the 5-row minimum. Verified Arlington rows by trade: mowing 18, concrete 11, HVAC 5,
  janitorial 5, electrical 5, plumbing 3, pest control 2, security 2, and roofing, tree trimming and painting 1
  each. Fencing has none. 279 of 333 rows match no trade: software, vehicles, chemicals, professional services
  and the like. Some are trade work outside the 12 trades: fire alarms and sprinklers, doors and glass,
  generators, irrigation, street sweeping. Adding a trade is Makai's call.
- R-8. Two of the three launch agencies add little until the Extractor runs at M4. G2 and G3 will be judged on
  a site that is mostly Arlington.
- R-9. The repo uses SHA-256 object hashes. Actions works with it. GitHub Pages is not tested yet. Test it early
  in M2. Git prints "push negotiation failed" on push and the push still succeeds.
- R-10. raw/ is 26 MB after 5 rounds. The council reports are 2 to 6 MB each.
- R-11. A scheduled workflow in a public repo is turned off by GitHub after 60 days with no repo activity. The
  daily run commits every day, which counts. If runs stop, check Actions first.
- R-12. The Arlington parser stops on any header or table change. That is by design. When Arlington changes
  the file's layout the source holds at its last good records until the parser is updated.
- R-13. The test step now takes about 90 seconds in every workflow run, because the fixtures run the real file. On
  branch m2-site the page tests add about 5 minutes. Before the merge, keep them out of the daily run or split them.
- R-14. One more FAIL at G1 stops the gate until the Reviewer writes a fix plan. The second review will read
  every wrapped field and try its own damage again.
- R-15. Known limits of the verifier are in SPEC.md V-D10. It trusts the drawn grid of the PDF. A list without
  drawn lines needs another reading.
- R-16. The stored Arlington PDF names a person as its author in the file's own metadata (review note N10). No
  record holds it. It is readable in the public repo. Same class as R-2.
- R-17. GitHub does not promise a scheduled run on time, or at all. Its docs say a scheduled run can be delayed
  when load is high, and that some queued jobs may be dropped.
  <https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows>
  One user with a new public repo reports runs 8 to 14 hours late and one day dropped. That is a user report,
  not GitHub's word: <https://github.com/orgs/community/discussions/201738>. This repo was created on 2026-12-27.
  What it touches: the Driver starts at 12:43 UTC and will miss a late run until the next day. A dropped day
  could break the 14 straight runs at G3 and the 30 days at the finish line. Before M3 starts, decide how a dropped
  day counts and whether the Driver may start a missed run. A threshold cannot change once its phase begins (G-1).
  2026-12-28: second day late, so the daily run got three start times a day. If a whole day still passes with
  no scheduled run, the next step is a start from outside GitHub's schedule. That needs a rule for how such a
  run counts at G1 and G3, written before it is used.

- R-18. Closed on 2026-12-29. At 20 hours between requests, a late run one day made the next morning's run
  skip its request. The wait is 12 hours now and SPEC.md S3a says so.
- R-19. The verifier is only as good as the damage tried against it. Three sweeps so far: the first Reviewer's
  ten cases, the Builder's 80, and the second Reviewer's 143, which found 8 more of 5 kinds (F3). Before each review, run a new sweep on a private copy and turn every gap into a fixture.
  The page checks on branch m2-site had two sweeps on 2026-12-29, about 2,000 cases. A third is due before the G2 review.

## Model plan

| Job | Where it runs | Model | Effort |
|---|---|---|---|
| Kickoff: M0, SPEC.md, verifier design | The first chat | Fable 5.2 | High |
| Driver: daily build work | Scheduled task, daily until the finish line | Opus 5.6 | Extra high, if the form offers it |
| Extractor | Scheduled task, weekly from M4 | Sonnet 5.6 | Medium, if offered |
| Reviewer and site review | Scheduled task, weekly from M3 | Fable 5.2 | Max, if offered |

Three scheduled tasks and no others. Created so far: Driver, named "Rebid Radar Driver", daily at 12:43 UTC,
a new thread in the Claude project on each run. Its model is the project's model, not a per-task setting.
