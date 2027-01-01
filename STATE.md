# STATE.md

Where the build stands. Updated at the end of every chat and every Driver run. Newest facts replace old ones
here. History goes in CHANGELOG.md.

Last updated: 2027-01-01, by the Driver, written at 14:34 UTC. Every page now carries its JSON-LD block, and V6, V7 and V8 hold
it. 720 tests pass. The count of straight daily runs on the code of 2026-12-31 was met. Today's change restarts it: 1 of 3
on commit 976f104, 0 from the schedule. Nothing is published. Gate G2 is open. GitHub Pages waits on Makai (B7).
(Review note N16: this line names the time it was written, never a later one.)

## Driver status

RUNNING. One phase step per run. If this line says STOPPED or FINISHED, the Driver does nothing and ends.

## Now

- 2027-01-01, the Driver, on main: JSON-LD on all 14 pages (SPEC A9, A11), spec first (commits cd5225f, 976f104).
  - Organization on `/` and `/about/`, BreadcrumbList on every page but the home page, FAQPage on the 7 pages whose heading is a
    question, Dataset on the agency's page. Each answer carries the file's date, its age, the rows left out and the review banner.
  - The builder cuts the texts from the page. The verifier writes the block from its own page, V6 compares the two, and V7 and V8
    read it on its own. 23 entries also pass the schema.org types (schema-dts, by hand, not in the repo).
  - Four fresh testers damaged private copies and filed 27 findings, some twice. None shows in what a reader sees on today's
    pages. Two were honest sites that failed: a file date printed with two spaces, and a supplier name that holds " ().". Four
    were claims the page did not make or that a program would misread: free, the area, every row read, and a date for the
    answer older than its banner. Those four are out of the block. Three older gaps in how the verifier reads a page are
    closed too. Left open: a trade name typed with two spaces in config/trades.yaml fails V8. 50 new tests. 32 new or changed conditions were loosened one by one on copies, and a test failed each time.
- Run 2027-01-01T1433Z, started by hand on commit 976f104: a real request to Arlington (HTTP 200, the same file), 339 rows in, 333
  verified, 6 dropped, V1 to V11 pass, both browser checks PASS, no record changed. The tests took 11 minutes, the whole job 12.
  Count: 1 of 3, 0 from the schedule.
- Runs 2026-12-31T1846Z, 2026-12-31T2140Z and 2027-01-01T0143Z, all from the schedule on the code of 2026-12-31: 339 rows in, 333
  verified, 6 dropped, V1 to V11 pass, both browser checks PASS, no record changed. All three read the stored file. With
  2026-12-31T1603Z that is 4 straight passing runs, 3 from the schedule, so that code met the count. By 14:34 UTC today the 11:07
  UTC start had not come. That is the usual delay (R-17).
- 2026-12-31, the Driver, on main: every change that restarts the run count went in together, spec first (commits 702bc25,
  4a3306f, b8aa8da, 472a3af, e54df8d, b5b6f9a).
  - The daily run builds the site, runs V6 to V11 and the two browser checks on it, and commits
    runs/<run_id>/site-checks.json. V9 is built. The job is red when the verifier or the site check fails.
  - A row cut by a page break, and a row in which a text runs past its cell, are dropped by the parser and caught by the
    verifier (SPEC R17, R18). Text above or below the drawn table stops the source (R13). Today's file has none of the three.
  - Seven fresh testers damaged private copies and filed 56 findings, some twice. Three more looked at the fixes and filed 15.
    None shows on today's pages. The real ones are fixed, a test for each. Left as named limits: SPEC R13, R17, R18 and V-D10.
    Left for later: R-20, and the Agency filter (web/README.md, item 4).
- Runs 2026-12-30T1837Z (a real request to Arlington, HTTP 200, the same file), 2322Z and 2026-12-31T0128Z, all from the
  schedule: 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no record changed. The count on the code before today's was
  met. Today's change restarts it.
- Run 2026-12-31T1525Z, started by hand on commit 472a3af, is the first that built and checked the site: 339 rows in, 333
  verified, 6 dropped, V1 to V11 pass, both browser checks PASS, no record changed. It made a real request to Arlington (HTTP
  200, the same file). This line said "read the stored file" until 2027-01-01, which was wrong. The tests took 13
  minutes 16 seconds on GitHub, the whole job 15. It does not count, because commit b5b6f9a came after it.
- Run 2026-12-31T1603Z, started by hand on commit b5b6f9a, the final code: the same rows, V1 to V11 pass, both browser
  checks PASS, no record changed. The tests took 8 minutes 52 seconds, the whole job 10. Count: 1 of 3, 0 from the schedule.
- The 11:07 UTC start had not come by 16:02 UTC. That is the usual delay (R-17).
- 2026-12-30, the Driver, on main: a clipping under every contract row, spec first (W18, W21, V11).
  - All 333 rows have one, cropped from the stored PDF with the amount marked. It sits under its row on the agency page
    and the five trade pages, and the filters move and hide the two together. The builder could not pin 9 rows at first,
    for a dash that stands for an empty cell or for a merged cell. It reads both now.
  - V11 draws each clipping again with the verifier's own PDF reader and compares the pixels. A published row with no
    clipping fails. The live site built from run 0138Z: 14 pages, V6, V7, V8, V10 and V11 pass. Not deployed.
  - Five fresh testers then damaged the images, the pages, the data and the browser view on private copies, in about
    21,000 ways, most of them one changed byte. They filed 27 reports of 24 separate faults. 7 show on today's pages:
    the clipping was cut on paper, a link to a row left the row under the headings, the table's headings stood over the
    clippings and named other columns, the page slid sideways on a small phone, nothing said a clipping slides, one row
    with the city's own yellow read as marked by this site, and the alt texts were alike. All 7 are fixed.
  - The other faults are in the checks, or in what later data could bring. Fixed, with tests: a mark on a row with no
    amount, text or megabytes inside an image file, two cells read as one phone number, a key given twice in
    site-manifest.json, column names the file does not have, a term bar with a size no browser reads, words the file
    hides under a black box, and a merged, split or repeated row that would have held the whole site back. 16
    conditions of the checks were loosened one by one on copies. A test failed each time.
  - Not fixed: 2 in the pipeline and the verifier, which wait for the next change that restarts the count (Next step 2),
    and 2 that need a second agency's list (web/README.md, item 5).
- Run 2026-12-30T0138Z, started by the schedule at 01:30 UTC on commit 269db2f: read the stored file, 339 rows in, 333
  verified, 6 dropped, V1 to V5 pass, the published file is unchanged (1c86e37a). Count of daily runs on the merged
  code: 2 of 3, 1 of them from the schedule. Today's commits touch nothing that restarts it. At 15:02 UTC the 11:07 UTC
  start had not come. That is the usual delay (R-17).
- GitHub Pages is not on for this repo, and the workspace may not reach that setting (HTTP 403 from the proxy, not from
  GitHub). So the Pages test of R-9 waits on Makai: B7.
- 2026-12-29, Builder, on main: the second review's finding and notes are closed, spec first (commits 98c2386 and
  55307b6, then 28efcfb).
  - V1: a record's link is one config/sources.yaml lists for its source. V4: the agency is the one
    config/sources.yaml gives, in the record and in the run log, and only the amount carries a basis.
  - V5: a drop entry holds five keys and no other. A dropped row on the hold-back list is logged under the
    list's reason. Every dropped row is named by its contract number alone (N17), so a supplier's words no
    longer enter the run log through a drop. The pipeline writes the number alone from the next run on.
  - Named as known limits in SPEC V-D10: the first fetch comes from raw/index.jsonl, which the pipeline writes.
    The hold-back list is kept by hand, and no check can judge a name.
  - N13: SPEC R1 says a run of spaces inside a line is kept as one space. N18: SPEC R10 names "$-" and "(-)".
    N15: the daily manifest counts contact patterns in the page text. N14: a test serves the stored file with
    its last page removed. A changed cell is not tested: the review's own edits could not show one published.
  - Six new fixtures, 65 in all. Each passed the checker before the change and fails it now. 166 tests passed
    on main at 28efcfb. Runs 2157Z and 1847Z passed the new V1 and V4 on real data before the drop rule changed.
  - An old run checked again fails V5: its log names dropped row 25-0267 with its supplier's words, a
    business. Old logs are never edited. Only a new run is checked.
- 2026-12-29, Builder: branch m2-site is merged into main (commit f890e61). Both sides of the two SPEC.md
  conflicts are kept. 555 tests pass on the merged code, in 9 minutes.
  - Found before the merge was pushed: the page-check tests read the live folders and named dates, counts and
    run IDs as they stood on the morning of 2026-12-29. Run 1847Z moved the as-of date and 9 of them failed. The
    daily workflow runs the tests before it fetches, so after the merge each new fetch would have stopped the
    next daily run. Fix, commit e7933ba: the site tests read tests/site_repo/, a frozen copy as of run
    2026-12-29T0312Z. The stored PDF and the two reviews are links to the real files. A test that names a date
    reads the frozen copy, never the live folders.
  - Page wording from the review, commit 387f282, in web/ and verify/pages.py together: a missing value reads
    "none read", never "not stated". The method page says a run of spaces is shown as one space and that a dash
    mark gives no value.
  - The live site, built by hand from run 2026-12-29T2157Z on the merged code: 14 pages, V6, V7, V8, V10 and
    V11 pass. It is not deployed and not published.
  - The daily workflow's time limit went from 20 to 30 minutes. The test step is about 6 minutes longer.
  - Run 2026-12-29T2328Z, started by hand at 23:22 UTC on commit c6133a5, the first on the merged code: the
    test step passed on GitHub's runner in 5 minutes 26 seconds. It read the stored file and asked Arlington
    nothing. 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, the published file is unchanged (1c86e37a).
    The log names dropped row 25-0267 by its number alone and counts 0 emails and 0 phones in the PDF.
  - Count of daily runs on the merged code: 1 of 3, 0 from the schedule.
- Phase: M2 Site and pages. Gate G1 closed on 2026-12-29. Evidence, all on main:
  - Code: pipeline/, verify/ and config/ as of commit fb792bb. `git log fb792bb..a9ee0e9 -- pipeline verify
    config .github requirements.txt tests` lists no commit.
  - Run 2026-12-29T0042Z, started by hand: read the stored file, 333 verified, V1 to V5 pass.
  - Run 2026-12-29T0312Z, started by the schedule at 03:10 UTC: read the stored file, 333 verified, V1 to V5 pass.
  - Run 2026-12-29T1847Z, started by the schedule at 18:44 UTC: a real request to Arlington, HTTP 200, the same
    file (hash 991377cd), 339 rows in, 333 verified, 6 dropped, V1 to V5 pass, no record changed.
  - That is 3 straight passing runs on the same code, 2 from the schedule, 1 of those with a real request. Run
    2026-12-29T2157Z, by the schedule, read the stored file and passed too.
  - Review: reviews/2026-12-29.md, PASS WITH NOTES, 0 wrong of 30 sampled and 0 wrong of all 333. Makai merged it
    at 03:37 UTC (pull request 1). It reviewed the same code.
  - The first G1 review returned FAIL on 2026-12-27, reviews/2026-12-27.md. G1 closed with 1 failure.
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
- Built on branch m2-site on 2026-12-29 and merged the same day: web/build.py builds 14 pages from the 333
  verified records. Home, agencies, the Arlington list, 5 trade pages, the rebid calendar, method, proof, about,
  corrections, with robots.txt, sitemap.xml and llms.txt.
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
  "clear"). G1 then waited on the run count alone, which run 1847Z met.
- Finding F3 of that review: the verifier passed 5 kinds of damaged input, 8 of the Reviewer's 143 cases. None
  was in the data. It waited for G1 to close, because a fix changes verify/. Closed on 2026-12-29 after G1: see
  the top of this list.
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
- Not built yet: JSON-LD, the guide boxes, the deploy step. web/README.md lists them in order.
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

1. Read the daily runs since 2027-01-01T1433Z. The count stands at 1 of 3 on the code of 2027-01-01 (976f104). Each is a commit
   named "run <run_id>: daily, verifier <outcome>, site <outcome>".
   List scheduled runs with `gh api 'repos/makailma/rebid-radar/actions/runs?event=schedule'`.
   - Count 3 straight passing daily runs, at least 1 from the schedule. A run passes when the verifier and the site check
     both say success. The daily run builds the site now, so a commit that changes pipeline/, verify/, web/, config/,
     tests/browser/, requirements.txt or the daily workflow starts the count over. A commit to the other tests or the docs
     does not.
   - The schedule can be hours late (R-17). There are three start times a day.
   - No scheduled run for 2 days in a row: write the evidence here and tell Makai the schedule does not fire.
   - If a run failed, read runs/<run_id>/checks.json and site-checks.json and fix the cause with a test before anything
     else. Never change a fixture to make a check pass.
2. M2, one per run, in this order:
   - Once B7 is done: test GitHub Pages on this SHA-256 repo with one static page that is not a record page (R-9). This
     comes before the rest of this list.
   - The agency guide box (W5) and the how-to-bid box (W2), web/README.md, item 1. Each fact needs a stored source first, so the
     first run on this looks for it in the stored files and lists the public pages still to fetch in config/sources.yaml. A push
     that changes that file starts a probe, so fix R-20 in the same push. Both boxes change web/, so each restarts the count.
     Nothing is published before they are in, so do them now, whatever the count is. New site tests read tests/site_repo/.
3. Nothing is published before 3 straight daily runs pass on the code that ships and gate G2 closes: every page
   passes V6, V8, V10 and V11, and a site review returns PASS. Do not ask for the site review before the pages
   are final. Carry these review notes into M2:
   - N5 and R-6: every page shows the file's own date, 2026-07-10, and never calls a past row active.
   - N3: contract 25-0371 is printed twice, on page 12 rows 16 and 18, with two supplier spellings. Both are
     published as printed. Pages must not add them up or merge them.
   - N6: dates are shown as printed, beside the value read from them.
   - Row 25-0267 may be published if the pipeline's second reading is replaced by a tested rule.

How the daily run works: pipeline/daily.py fetches, reads and writes data/staging/. verify/verify.py checks
every staged record and writes runs/<run_id>/checks.json. It alone writes data/records/, and only for a source
where every check passed. A source that fails keeps its last good records. web/build.py then builds the site, and
verify/site.py checks its pages, its log and its look in a browser, and writes runs/<run_id>/site-checks.json. The run
is committed whatever the checks say, and the job is red if one failed. No step deploys yet. The run has three start times a
day, 11:07, 15:37 and 20:37 UTC. Only a run that finds the last request 12 hours old asks the agency.

An entry counts as active only if its end date is on or after the as-of date. A past end date is shown as past.
It does not prove the contract ended, because a renewal may not be in the file yet.

## Gates

| Gate | Status | Failures | Evidence |
|---|---|---|---|
| G0 | closed, passed, 2026-12-27 | 0 | 9 sources stored in runs/2026-12-27T0648Z/manifest.json and 9 in runs/2026-12-27T0637Z/manifest.json. Counts below. |
| G1 | closed, passed, 2026-12-29 | 1 | First review, 2026-12-27: FAIL, reviews/2026-12-27.md. Fix: commits 1cf593a, 27dbd79, 29001fa, then 872b617 and fb792bb after the Builder's sweep. Second review, 2026-12-29: PASS WITH NOTES, reviews/2026-12-29.md, 0 wrong of 333. Runs on code fb792bb: 2026-12-29T0042Z (by hand), 0312Z (schedule), 1847Z (schedule, real request, HTTP 200). All pass V1 to V5 with 333 verified records. Open from the review, for M2: F3 and notes N13 to N18. |
| G2 | open | 0 | M2 began 2026-12-29. Pages and five page checks are on main since 2026-12-29, the clippings since 2026-12-30, V9 and the site check in the daily run since 2026-12-31, JSON-LD since 2027-01-01, 720 tests pass. Not deployed. The code of 2026-12-31 passed 4 straight daily runs. Waits on 3 daily runs on the code that ships (1 passed on 976f104), the two boxes, GitHub Pages (B7), and a site review. |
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
| B7 | The Pages test (R-9) and later the staging site | Open https://github.com/makailma/rebid-radar/settings/pages. Under "Build and deployment", set Source to "GitHub Actions". Nothing goes live from that alone. | 2026-12-30 |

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
| 2027-01-01 | What the JSON-LD block may say | Only texts the page shows, cut from the page. No price, area, license, logo, postal address or contact. | A reader does not see the block, so nobody would notice a claim in it. A program would repeat it. |
| 2027-01-01 | The answer in the block | Every paragraph above the rows, with the file's date and age, the rows left out and the review banner. No date key of its own. | An answer quoted without its caveats would mislead. The as-of date opens the answer. A date key would stay the same when the banner goes up. |
| 2027-01-01 | FAQPage | Kept, as the pack asks. | Google stopped showing FAQ results on 2026-05-07 (<https://www.seroundtable.com/google-drops-faq-rich-results-41298.html>) and says the markup may stay. Other programs still read it. |
| 2027-01-01 | Where a Dataset stands | On each agency's page only, under the page's own heading as its name. | One list is one dataset. The trade pages and the calendar are cuts of it. |
| 2026-12-31 | A text that runs out of its cell | Letters on one line less than 3 points apart are one text. A row where a column line runs through such a text is dropped, in any column, by both readers. | Two cells never stand closer than 3.27 points in Arlington's file. Cost: two cells filled edge to edge would drop a good row, which is counted and shown. |
| 2026-12-31 | A row cut by a page break | Dropped, both parts, when one lacks a cell that every whole row fills. | Joining the parts needs a guess about which lines belong together. A dropped row is counted on the page, a wrong one is not seen. |
| 2026-12-31 | Text above or below the drawn table | Stops the source at its last good records. | It can be a contract row the file does not frame. Cost: a footnote the city adds holds the list until a person looks. |
| 2026-12-31 | Browser checks in the daily run | They run on the day's own site, as part of V8. A failure holds the site, never the records. | Data can break a page that the tests of the day before passed. |
| 2026-12-31 | Speed of the test step | Tests run four at a time (pytest-xdist, pinned). No test was split off or left out. | The smallest change that keeps the job under its 30 minutes. |
| 2026-12-31 | Code a run starts from | main as it stands when the run starts, not when it was asked for. | A run that waited for another could not commit its own log, and could have asked the agency twice. |
| 2026-12-31 | What /proof/ says about the page checks | It links to the run's folder. It does not say they passed. | They run on the finished page, so the page cannot know. |
| 2026-12-31 | Clippings in the browser check | Each file is drawn alone in two ways, and the nearer one counts. | Browsers round a scaled image in two ways. One way gave false alarms. |
| 2026-12-31 | Slash inside a name | The browser may break the line after it (wbr). The words do not change. | Four words joined by slashes would slide a page sideways on a phone and hold the whole site. |
| 2026-12-30 | Where the clippings show | Under every row of the agency page and the trade pages, not on the rebid calendar. | Hard rule 2 asks for the proof beside the value. Each calendar row is on its agency's page. Cost: 14 MB of images, loaded as the reader comes near. Cheap to undo. |
| 2026-12-30 | How a clipping names its columns | In words beside each one, not once above the table. | The table's own headings stay on the screen and name other columns. |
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
| 2026-12-27 | Staff columns | Agent and Contract Administrator are never read into a record or a log. Since 2026-12-31 the parser and the verifier look whether the two cells are filled. | Hard rule 4. A test checks no record holds them. An empty one is the sign that a row was cut or a name slid into the next cell. |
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
- R-13. Test time in the daily run. The step took 5 minutes 26 seconds on GitHub on 2026-12-29. Since 2026-12-31 the
  tests run in four parts at once: 9 to 13 minutes on GitHub, 8 to 11 here. The job stops at 30. Past 20, split the page tests off the daily run.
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
- R-19. The verifier is only as good as the damage tried against it. Its sweeps so far: the first Reviewer's
  ten cases, the Builder's 80, and the second Reviewer's 143, which found 8 more of 5 kinds (F3). The page checks had two on
  2026-12-29, about 2,000 ways, and one on 2026-12-30, about 21,000. Before each review, run a new sweep on a private copy and turn every gap into a fixture.
  On 2026-12-31 ten testers tried the row rules, V9, the daily run and the browser checks, and filed 71 findings.
  On 2027-01-01 four tried the JSON-LD block and filed 27.
- R-20. The probe workflow still starts from the commit it was asked for. One that waits for a daily run asks the agencies
  again and cannot push its log. A push that changes probe.yml starts a probe of every source, so the fix waits for the next
  change of config/sources.yaml: `with: ref: ${{ github.ref_name }}` on its checkout step, as in daily.yml.

## Model plan

| Job | Where it runs | Model | Effort |
|---|---|---|---|
| Kickoff: M0, SPEC.md, verifier design | The first chat | Fable 5.2 | High |
| Driver: daily build work | Scheduled task, daily until the finish line | Opus 5.6 | Extra high, if the form offers it |
| Extractor | Scheduled task, weekly from M4 | Sonnet 5.6 | Medium, if offered |
| Reviewer and site review | Scheduled task, weekly from M3 | Fable 5.2 | Max, if offered |

Three scheduled tasks and no others. Created so far: Driver, named "Rebid Radar Driver", daily at 12:43 UTC,
a new thread in the Claude project on each run. Its model is the project's model, not a per-task setting.
