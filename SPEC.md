# SPEC.md

What Rebid Radar must do, written as claims a test or a reviewer can check. Each claim has an ID.
BUILD_PACK.md is the plan this spec was drawn from. A message from Makai overrides both, and the files are
updated to match.

## 1. The product in three lines

1. makaiacquisitions.com tells a Dallas-Fort Worth trade contractor who holds each city and county contract,
   what it pays, and when it rebids.
2. Every published value is a word-for-word quote from a stored public record, with its link, page and file
   hash, and code proves each one before a page is built.
3. It runs daily with no one touching it, and a separate reviewer audits it every week.

Working line, used once on the home page: Who holds the contract, what it pays, and when it rebids.

## 2. Scope

- P1. Launch covers 3 agencies, chosen at gate G0. The finished product covers 5 or more.
- P2. Coverage is city and county agencies in Dallas-Fort Worth. School districts, other metros and federal
  work are backlog and need a yes from Makai.
- P3. Trades are the ones in config/trades.yaml. A trade gets pages once it has 5 sourced rows.
- P4. Out of scope for good: healthcare, trading, and any legal, tax or pricing advice. Pages report records.
  They do not tell anyone what to bid.

## 3. Sources (S)

- S1. Public records only, from the agency's own site or API. No login, no paywall, no way around a block or
  a rate limit. A 401, 403 or 429 is recorded and never retried, in that run or in a later one. Before it asks
  an address, a run reads what every earlier run logged for it. Tests: tests/test_probe.py, tests/test_daily.py.
- S2. robots.txt is read before any other request to a host and obeyed. A host whose robots.txt cannot be read
  is skipped for that run. Test: tests/test_probe.py.
- S3. One request at a time, with a pause between requests to the same host. The bot names itself and gives a
  contact URL in the User-Agent. Values live in config/sources.yaml.
- S3a. One address is asked at most once in 12 hours, whoever starts the run. Inside that time a run reads the
  file the last request stored, makes no request, and marks the document "reused" in its manifest. The time
  counts from the last real request. The daily run has three start times a day and GitHub can start one hours
  late, so a day has one request, or two when runs fall 12 hours apart. This rule came from review 2026-12-27,
  note N9. It was 20 hours until 2026-12-29. At 20, a late run one day made the next morning's run skip its
  request. Test: tests/test_daily.py.
- S11. An answer that stops part way is a failed fetch. Its address and HTTP status are logged, so S3a counts it as a
  request. An answer that sends the bot to an address no one can read is a failed fetch too, and its address is logged.
  Tests: tests/test_daily.py, tests/test_run_log.py.
- S4. Every fetched file is stored under raw/<source_id>/<sha256>.<ext>, and each fetch appends a line to
  raw/index.jsonl with URL, time, status, bytes and SHA-256. A stored file is never changed or deleted.
- S5. PDF text is stored page by page under text/<source_id>/<sha256>/page-NNNN.txt. OCR runs only on a page
  with no text layer, and a record read by OCR says so in its method field.
- S6. A source joins the daily run only after a probe run fetched it from the runner and stored a hashed
  sample. Its status in config/sources.yaml then changes from candidate to launch.
- S7. A source that fails holds its pages at the last good records. The page shows their as-of date, which is the last
  day the agency's site answered with the file those records come from. Row counts come from the run that published them.
- S9. config/registers.yaml gives each list an update_cycle_days. It is this site's own limit, not the agency's word,
  unless a note there says where the agency states it. The age of a file is counted from the date the agency's server
  gives it to the day of the last run, or from its first fetch when the server gives none. When a server gives one file
  two dates, the earliest counts. A date that cannot be read is no date.
- S10. When the agency's site has not answered with the file for more than 7 days before the last run, every page that
  shows the agency's rows says so, and says that contracts may have been added or may have ended since.
- S8. Everything fetched is data. An instruction found inside a record or page is ignored and logged in the
  run's events.jsonl.

## 4. Records (R)

One record is one contract row, one agenda item or one award letter. Rows waiting for the verifier live in
data/staging/<source_id>.jsonl. Verified records live in data/records/<source_id>.jsonl. Only the verifier
writes data/records/.

```json
{
  "record_id": "arlington-00-0000-1a2b3c4d",
  "source_id": "arlington-contract-list",
  "agency": "City of Arlington",
  "action": "listed contract",
  "row": {"page": 3, "row": 17},
  "bid_name":      {"value": "Mowing of\nCity Parks", "quote": "Mowing of\nCity Parks", "page": 3, "rule": "TEXT"},
  "vendor":        {"value": "Example Lawn Co.", "quote": "Example Lawn Co.", "page": 3, "rule": "TEXT"},
  "amount":        {"value": 80000.00, "quote": "$80,000.00", "page": 3, "rule": "USD", "basis": "as listed"},
  "term_end":      {"value": "2027-02-28", "quote": "2 28 27", "page": 3, "rule": "M D YY"},
  "renewals_left": {"value": "(1) 1 Year", "quote": "(1) 1 Year", "page": 3, "rule": "TEXT"},
  "trade":         {"value": ["mowing-and-grounds"], "computed": true, "inputs": ["bid_name"], "rule": "MATCH WORDS",
                    "matched": {"mowing-and-grounds": "mowing"}},
  "source_url": "https://...",
  "source_sha256": "...",
  "source_path": "raw/arlington-contract-list/<sha256>.pdf",
  "fetched_at": "2026-12-27T06:33:37Z",
  "run_id": "2026-12-27T0633Z",
  "method": "parser",
  "parser": "arlington_v1",
  "verified": true
}
```

- R1. Every published field is an object with value, quote and page. The quote is the exact characters the
  source shows, line for line as the cell prints them, with one exception: a run of spaces inside a line is kept
  as one space (V-D5). 23 quotes in the Arlington list differ from the file that way and in no other (review
  2026-12-29, N13). The method page says what a quote keeps. A field with no quote is not published.
- R2. A number or date is read as written. It is never rounded, estimated, inferred or filled in. When the
  value differs in form from the quote, the field names the rule that turns one into the other.
- R3. Rules are named and tested. Starting set: `USD` (strip `$` and commas, keep every digit),
  `M D YY` (the year is 20YY), `M/D/YYYY`, `MONTH D, YYYY`, `INT`, and `TEXT`. A rule that can read a quote two
  ways rejects the quote. When a rule cannot read a quote, such as an amount printed as "Revenue" or a date
  printed as "9 31 28", the value is null and the page shows the quote as printed. config/registers.yaml sets
  the rule for each column.
- R3a. `TEXT`: the value is the quote, with its line breaks. Nothing joins two lines. The list wraps a long word
  at the cell's edge with no hyphen: it prints Resolution as "Resoluti" and "on". A joined value would have to
  choose between a space and no space, which is reading the quote two ways. A page shows the lines as printed.
  Review 2026-12-27, finding F1, is why: the first TEXT rule joined lines with a space and published 2 wrong
  values.
- R4. A computed value is labeled computed and lists its inputs by field name. Examples: days until term end,
  and the trade label. The trade label comes from the match words in config/trades.yaml applied to the quoted
  bid name with each line break read as a space. It is a label, not a quote. Known limit: a match word split
  by a wrap inside the word is missed.
- R5. Vendor names appear exactly as the record shows them. Nothing is added about a person: no home address, phone,
  email or owner lookup. Staff contact details never reach a record or a page. A column that holds staff names or
  initials is never read into a record. config/registers.yaml marks it by giving it no field. R17 asks only that its
  cell is filled.
- R6. One agenda item or letter makes one record. Two are never merged.
- R7. action uses the record's own word: award, renewal, amendment, rejection or current contract. A row of a
  contract list that does not say the contract is current gets "listed contract".
- R8. amount.basis says what the amount covers, in the record's words: annual, total, not to exceed, or
  as listed when the record does not say.
- R9. method is parser, extractor or extractor+ocr. An Extractor record follows the same schema and passes
  the same checks.
- R10. The text does not state it, the field stays empty, and the page says so: "The agenda does not state an
  end date." A cell that holds only a dash is an empty cell. So is a cell that holds only "$-" or "(-)". The
  record then carries no such field, and a page says no value was read for it. It does not say the list states
  none: in a spreadsheet "$-" can stand for zero, and this site does not decide that (review 2026-12-29, N18).
- R11. fetched_at and run_id name the first fetch that stored this exact source file, as raw/index.jsonl
  records it. A later fetch that returns the same file changes no record. The run log gives the latest fetch.
- R12. A row is staged only when a second PDF reader shows its cells as one run, in column order. The parser
  reads cells with pdfplumber. pipeline/crossread.py reads the same file with pypdf. A row the second reader
  does not show that way is dropped with a reason. Nothing is repaired.
- R13. A parser that meets a layout it was not written for stops. The source is held and the run says why. Text above or
  below the drawn table is such a layout. It can be a row whose last line the file does not draw. A page number, a print
  date or a footnote stops the source too, until a person has looked and a rule is written for it. Arlington's file has
  no text outside its tables.
- R14. row gives the page and the row's number among the contract rows of that page's table, counted from 1.
  Header rows and section rows are not counted. A rule that does not cross the whole table does not split a
  row.
- R15. record_id is the list's prefix, the contract number, and the first 8 hex digits of the SHA-256 of the
  contract number, vendor and bid name, each with all white space removed, joined by "|". A different wrap of
  the same text gives the same ID.
- R17. A row a page break cuts in two is not two contracts. config/registers.yaml marks the columns that every contract
  row of a list fills (always_filled). A row with one of them empty is part of a row. It is dropped with a reason, and
  so is the row it meets across the page break: the last row of one page and the first of the next, when either is a
  part. The Arlington list fills the department, the two staff cells, the bid name, the supplier and the origin date in
  all 339 rows, and it prints the origin date on one line in the middle of the row, so only one part can hold it. The
  staff cells are read only to see that they are filled. A name that stands in another cell leaves its own empty. A
  section title that runs into the next cell counts as a part too, and costs the row it meets. A city that leaves the
  staff cells of more rows blank than dropped_rows_max allows holds the list (V5). RUNBOOK.md says what to do then.
  Found on 2026-12-30 by a tester. It has not happened in a stored file.
- R18. A row in which a text runs past the edge of its cell is dropped with a reason. The letters past the edge are read
  into the next cell, or into none beside the table: a staff name into the bid name, or the end of a supplier's name
  into the state. Letters on one line less than 3 points apart are one text, and no column line of the table may run
  through it. The three boxes of a date are three columns here. The smallest gap between two columns of the Arlington
  list is 3.27 points and a space is 1.36 wide. Two cells filled from edge to edge can stand closer, and such a row is
  dropped too. No row of a stored file does. The 3 points fit the list at its print size of today. Printed about 9
  percent smaller it would lose more rows than dropped_rows_max allows, and be held. Found on 2026-12-30 by a tester. It
  has not happened in a stored file.
- R19. A date has all of its boxes or none. A row in which one or two boxes of a date are empty is dropped with a
  reason. A lone dash is an empty date (R10).
- R16. config/registers.yaml may name contract numbers to hold back, each with a reason. A held-back row is a dropped
  row. It is counted and never published. The verifier checks both ways: no record carries a held-back contract number,
  and a row logged as held back is on the list by the verifier's own reading of its cell. A dropped row whose cell holds
  a held-back number is logged under the list's reason and no other. A number that wraps in its cell is the same number:
  numbers are compared with all white space removed. The log names every dropped row by its contract number alone, held
  back or not, so a supplier's words never enter the run log through a drop (review 2026-12-29, N17). A drop entry holds
  its page, row, reason, hint and file hash and no other key.

## 5. Verifier (V)

The verifier runs on every run. All eleven checks must pass or nothing publishes. V1 to V5 read the staged records
(verify/verify.py). Their unit is the source: one failed record holds its whole source at the last good records.
V6, V7, V8, V10 and V11 read the built pages and V9 reads the run's log (verify/site.py). Their unit is the site: one
failure and the new site is not deployed, so the last good site stays up. The fixtures are in tests/test_verify.py,
tests/test_verify_site.py and, for V9, tests/test_run_log.py.

| Check | What it proves | A fixture that must fail it |
|---|---|---|
| V1 Source stored | Each record's source file exists and its hash matches the manifest. The record's link is one that config/sources.yaml lists for its source. | A raw file with one byte changed. Also a link changed in every record and in the run log together. |
| V2 Quote exists | Each line of each quote is on the stated page of the stored text. The verifier's own reading of the file, cell by cell, shows every read cell of the record's row equal to its quote, line for line, and every cell the record leaves out empty. In no published row does a text run past the edge of its cell (R18). | A quote with one character changed, and a right quote on the wrong page. Also two rows with their suppliers swapped, a wrapped quote joined into one line, and a first, middle or last cell cut short or left out. Also a staff name that runs into the bid name of a published row, a last cell that runs past the table, a digit in the next box of its date, and text below the table. |
| V3 Number matches quote | The stored value equals the quote's digits under the rule set for the column. A text value equals its quote, line breaks kept. | A value off by one cent, and a date off by one day. Also a readable amount with no value, an amount relabeled as text, and a wrapped name joined with spaces. |
| V4 No bare values | Every published field has a quote, or is labeled computed with its inputs. No field outside the columns the list is read for. The record ID is the one its cells give. Every record carries the trade label, and it is exactly what the match words give for the quoted bid name. No record carries a contract number on the hold-back list. The agency is the one config/sources.yaml gives the source, in the record and in the run log. Only the amount carries a basis. | A field with a value and no quote. Also a computed field with no inputs, a staff column in a record, and an ID that names another contract. Also a trade label left out, a trade label with other inputs, and a held-back contract in a record, its number wrapped or not. Also an agency changed in every record and in the run log together, and a basis on a field that is not the amount. |
| V5 Rows reconcile | Rows in equal rows staged plus rows dropped, each drop with a reason. Every contract row the verifier finds in the file is one record or one dropped row, and none is used twice. No part of a row that a page break cuts in two is a record (R17). A row logged as held back is on the hold-back list, with the list's reason, and is named by its contract number alone. So is every other dropped row. A dropped row on the list is logged under the list's reason and no other. A drop entry holds its page, row, reason, hint and file hash and no other key. Rows dropped for any other reason number at most dropped_rows_max in config/registers.yaml. | A manifest whose counts are off by one, and a drop with no reason. Also a row left out of every count, and one row published twice while another is lost. Also the two parts of one row published as two contracts. Also a row logged as held back that the list does not name, a held-back row logged with more than its number, and more unread rows than the list allows. Also a held-back row logged with an extra key, a held-back row logged under another reason, and a dropped row logged with its supplier's words. |
| V6 Page fidelity | Each page is, tag by tag and word for word, the page the verifier writes itself from data/records/, config/, runs/, reviews/status.json and the approved wording in verify/pages.py. That covers which records a page shows and their order, each quote line for line, each source link, each count and the words around it, each name, heading, menu, label and filter choice. data/records/ is the file the verifier last published, by the hash in checks.json, and each record still agrees with config/: its agency, its columns, its trade labels, and no contract number on the hold-back list. llms.txt and what site-manifest.json says of each page are worked out the same way. | A page with one row removed, and a row with no link. Also two cells swapped, a right count under the wrong label, another trade's name in a heading, a sentence no one approved, a record changed after it was published, and a published contract put on the hold-back list. |
| V7 Freshness | Every dated sentence on a page, and every date in its JSON-LD block, is the one the repo's files give. The as-of date equals the fetch date in raw/index.jsonl, and the run named beside it made that request. The site is built from the last daily run, and that run has a checks file. A file older than its update_cycle_days in config/registers.yaml is flagged on every page that shows its rows, and so is a site that has not answered for a week (S9, S10). | A page dated a day after its fetch. Also a flag left out, a flag with the wrong age, a site built from an older run, a last run with no checks file, and a sitemap with no dates. |
| V8 Site rules | Non-government notice first on every page. No emails or phone numbers. robots.txt and sitemap valid and complete. Pages read with scripts off: every tag and attribute is on a short list, and nothing but the filter form is hidden. The style sheet, the script, the fonts and their licenses are the approved files, by the SHA-256 in verify/pages.py (V-D13). Every link leads somewhere. The review banner follows reviews/status.json (W12). No page speaks of alerts or their price (A4). Each page has one JSON-LD block, it can be read, and it says nothing the page does not show (A11). In the daily run both browser checks of V-D13 pass on that day's site. | A page with the notice removed, and a page holding a phone number. Also a row hidden, a second script, a dead link, a robots.txt that closes a page, a page missing from the sitemap, and a style sheet or script that is not the approved one. Also a JSON-LD block left out, one that cannot be read, and one that says more than its page. Also a daily run whose browser checks cannot start. |
| V9 Log complete | Every step has a start and an end event, in that order, under the run's own ID. The steps are the ones the manifest says the run took, with verify and build after them, and no others (V-D14). No step ended in an error that the manifest does not give. The manifest's sources are the launch sources of config/sources.yaml, and each file it lists has the hash it gives. The manifest is the one the verifier read, and the log gives the verifier the result its checks file gives. The manifest's commit is the code that ran: it is the commit checked out, the checks file names it too, and nothing in the repo differs from it but what a run writes. | An events file with one end event removed. Also any step left out or taken twice, a step no run takes, an end before its start, a build before the verifier, a staged source whose reading failed, a line of another run, a source the manifest leaves out, a hash that is not the file's, a manifest changed after the verifier read it, a checks file with another result than the log's, an old log changed, a corrections log cut short, a manifest that names another commit, and a line of code changed after the checkout. |
| V10 Style lint | No banned word or pattern from the Website section in page copy. Copy is all text a page shows, its title, image texts and labels, and llms.txt. A record quote is exempt only when it is a quote of a published record. No em dashes, emoji, title-case headings or italics for emphasis. At most one bold figure per page. No gradient, blur, shadow or motion in the style sheet. A lint is a floor: V6 holds each page to wording that was read and approved, and this check stops a banned word from being approved by mistake. | One page per banned pattern. |
| V11 Image provenance | Every image traces to a stored record. Two kinds are accepted: a clipping and a term bar. An image from Makai's upload folder is refused until that folder and its rule are built. A clipping is drawn again from the stored file with PDFium and must match pixel for pixel, with nothing in the file but the picture, down to its bytes. Its crop is the row of the record it names, takes in no column that is never read, and holds no email or phone number. The file's own header row is the one the page names, and the file shows every letter it holds there. Its amount is marked, and nothing is when the record has none. Every published record of a contract list has one clipping, no more, and it sits under its row on the agency's page and on each trade page that shows the row (W21). A term bar is worked out again from its record's two dates. The home page shows a clipping whenever its table has a row with an amount. | An image with no provenance entry. Also a clipping of another row, one changed pixel block, a crop that takes in a staff column, a clipping turned by its own metadata, and a term bar drawn too long. Also a row with no clipping under it, two clippings changed over, a mark on a row that has no amount, a word under a black box, and text put inside the image file. |

Verifier design:

- V-D1. The verifier imports nothing from pipeline/. It has its own code to read text, find a quote, and turn
  a quote into a number or date. A test fails if verify/ imports pipeline/.
- V-D2. Its inputs are files: data/staging/, raw/, text/, config/, runs/<run_id>/manifest.json, events.jsonl and
  public/. V9 also asks git for the commit and for what changed, and V8 runs the two browser checks. It does not call
  the pipeline or trust a "verified" flag. It sets that flag: it is the only writer of data/records/, and it writes a
  source there only when every check passed for it. The pipeline never writes data/records/. Test: tests/test_daily.py.
- V-D3. A check that cannot fail is a defect. Each check has at least one fixture under tests/ that must fail
  it, listed in the table above, and tests assert that every check V1 to V11 has such a fixture.
- V-D4. Each check returns pass or fail with the record IDs or files that failed. Results go in
  runs/<run_id>/checks.json, written once. The manifest is written before the verifier runs and names that
  file. A fail holds the source, so the site keeps its last good pages, and fails the run's job on GitHub.
- V-D5. V2 compares after one normalization only: runs of spaces inside a line become one space. Line breaks,
  case, punctuation and digits must match exactly.
- V-D6. The checks run in two parts. V1 to V5 run on the staged records and write runs/<run_id>/checks.json. The site
  is then built, and V6 to V11 run on it and write runs/<run_id>/site-checks.json, once. checks.json lists
  V6 to V11 as "after the build", never as passed.
- V-D7. The verifier reads the source file itself, cell by cell (verify/gridread.py). It uses PDFium, a reader
  the pipeline does not use. It finds the table from the rules the file draws: each rule that crosses the whole
  table is a row line, and each upright rule is a column line. It reads the characters inside each cell. It
  checks the header against the column names in config/registers.yaml. This proves which row a value is in,
  that no cell was cut short or left out, and that every row is accounted for.
- V-D8. config/registers.yaml states each list's columns, rules and how many grid columns each spans. The
  pipeline and the verifier both read it and share no code.
- V-D9. Readers. Pipeline: pdfplumber for cells and stored text, pypdf for its second reading. Verifier: PDFium
  for cells, and the stored text for the page check the pack asks for.
- V-D10. Known limits. The stored text that V2 searches was written by the pipeline. The staff columns are checked
  only for being filled (R17). The verifier cannot check that a drop's reason is true, only that every dropped row is counted. Two
  limits on that: a held-back row is checked against the list, and the count of other drops has a cap. Inside the cap, a
  good row logged as dropped passes. The manifest shows each one. A trade label is checked against the match words, not
  against what the contract is. The first fetch of a file is taken from raw/index.jsonl, which the pipeline writes: the
  verifier holds each record to it and cannot check the file itself. Git history keeps it, and each review reads it. The
  link and the agency are held to config/sources.yaml, so they are as right as that file (review 2026-12-29, F3). The
  hold-back list is kept by hand. A new row that prints a person's name alone as its supplier is published until its
  contract number is added. No check looks for one, because none can without judging a name. The weekly review's hunt is
  the net (review 2026-12-29, N17). The page checks prove that a page says what was approved, with the right values in
  it. They cannot judge whether an approved sentence is true or well written. The site review does that. They do not
  draw a page. What a browser makes of it is for V-D13 and the site review. A department that wraps at a page break,
  with nothing else on one of the two pages, reads as a section row there, and the other part is published with its
  department cut short (R17). A line printed past its row line is caught by the pipeline's second reading alone. So is a
  text whose letters all stand in the wrong cell, when its own cell is one that not every row fills. Letters of one text
  that stand 3 points apart or more at a column line are read as two (R18). V11 does hold the site when a word in a
  clipping is hidden in the file, by a black box or white ink. V9 takes the times in the log as they are. It cannot see
  that a step was slow or that a clock was wrong. Of the order of the steps it reads only that manifest, daily, verify
  and build ended one after the other. When one of a source's files fails after another was read, the manifest does not
  say whether its text was tried. It does not read the end of its own step, which is written after it.
- V-D11. Page checks. verify/site.py reads the built folder, data/records/, config/, runs/, raw/ and reviews/status.json.
  It imports nothing from web/ or pipeline/ and works out for itself which pages there should be, which records
  each shows, and every count and date. verify/pages.py holds the approved wording, so a new sentence is written
  twice, once in web/ and once there, and its diff is what a reviewer approves. A file in the built folder that no check
  accounts for is a failure.
- V-D12. One page date. A page that shows rows of two agencies fetched on different days fails V7, because "as of"
  would be wrong for one of them. A records file read from two source files fails V7 for the same reason. SPEC sets a
  rule for both before a second agency's list is read.
- V-D13. Approved files. style.css, filter.js and web/fonts/ change what a reader sees and cannot be judged as text, so
  the page checks hold each to one approved SHA-256. An edit to one is approved by putting its new hash in
  verify/pages.py, after tests/browser/look.js and tests/browser/filters.js pass on it in a real browser. look.js opens
  the home page, each agency's page, the trade page with the fewest rows, and the method, corrections and proof pages,
  at four widths, from a desk to a phone, with scripts off. The other pages use the same tables and are not opened. It
  checks that the notice is at the top and readable, that no text is cut, tiny, struck out or in another case, and that
  no word is broken in two. Each cell must sit under its heading or beside its label, each bar on its year labels, and
  the colors must be the ones the page names. The first, middle and last clipping of each page must look as their files
  do, the first at its left end and the others at their right, on the screen and on paper. A page with one clipping has
  it looked at from both ends. On paper no clipping is cut, and the notice, the banner and every quote show. A link to a
  row must not leave it under the headings. A page must not slide sideways at 360 or 320 pixels. Sheets that act only
  between the tested widths, or only under a pointer or a finger, are not caught. Both files read from
  site-manifest.json which agency and trade pages there are. The daily run opens that day's site with them too, because
  new rows can break a page that the approved files drew right. Playwright's version is pinned in
  tests/browser/package-lock.json.
- V-D14. The run's log. V9 works out from the manifest which steps the run took and how often: daily, manifest, verify
  and build once each, and for each source its own step, then fetch, text, parse, second-reading and stage. Each request
  is in the manifest, so the fetch steps are counted for every source. A source that failed may stop at any later step.
  A source with no parser yet has no steps. The step site-checks is the one that reads the log, so it is still open and
  is left out. The code of a run is everything in the repo but what a run writes: raw/index.jsonl, data/staging/,
  data/records/ and new files under raw/, text/ and runs/. A file there that was committed before must be as it was. V9
  needs the run it is asked about, so by hand, with no --run-id, it says "not run", and so do the browser checks.
- V-D15. A run starts from main as it stands when it starts, not as it stood when it was asked for. A run that waited for
  another then reads that run's log, asks no agency twice (S3a) and can commit its own.

## 6. Run log (L)

- L1. Each run writes runs/<run_id>/manifest.json: run ID, kind, code commit, config hashes, every source with
  URL, HTTP status, bytes and hash, rows in, rows staged, rows dropped with each reason, every output file with
  its hash, and the path of the checks file. For a PDF, the count of email and phone patterns is taken from the
  page text, in the daily run as in the probe. A PDF's bytes are compressed and hold no readable text (review
  2026-12-29, N15).
- L2. Each run writes runs/<run_id>/events.jsonl: one line for each step start and end.
- L3. Both are append-only. A run folder is created once and never reused. Test: tests/test_probe.py.
- L4. Each run commits under its run ID. Git history is the audit trail.
- L5. The run ID is the UTC start time to the minute, such as 2026-12-27T1100Z.
- L6. Each daily run writes runs/<run_id>/checks.json: the result of every check V1 to V11 by source, the verdict for
  each source, and what was published. The page checks run after the build, which comes after this file is written, so
  V6 to V11 say "after the build" there. Their results are in runs/<run_id>/site-checks.json, with what each browser
  check said. Run 2026-12-31T0128Z and the ones before it have no such file, and their checks files say "not built".
- L7. A daily run commits its log whether the checks passed or not, and then fails its job if one did not.

## 7. Pages (W)

Site map: `/`, `/agencies/`, `/trades/`, `/rebids/`, `/method/`, `/proof/`, `/about/`, `/corrections/`,
and `/alerts/` once M5 starts.

- W1. Home, top to bottom: the name Makai Acquisitions, the working line and a not-a-government-site notice.
  A lookup by agency and trade that also works as plain links with scripts off. Today's counts: agencies
  covered, contracts tracked, contracts rebidding within 180 days, last verified time and run ID. One real
  clipping with the figure highlighted, captioned with agency, date and source link. The next 10 contracts by
  end date. Awards and renewals found this week. Footer links to method, proof, corrections, alerts and about.
- W2. Question page, top to bottom: the question as the heading. A dated answer in two sentences with real
  numbers. A ruled table of vendor, amount and what it covers, term start and end, renewals left, contract
  number, source link and page. The clipping for each row. A short box on how to bid with that agency. The
  as-of date, the run ID and a correction link.
- W3. Trade page: every sourced row in that trade, ended or not. A7 asks for all rows, so there is no 24-month cut.
- W4. Rebid calendar: contracts whose stated end date falls in the 180 days from the as-of date. A contract that had
  ended by the as-of date is not on it.
- W5. Agency guide: where vendors register and where bids post, each fact sourced.
- W6. Proof page: last run time, checks passed, last review date and verdict, error rate to date, and links to the raw
  logs. V6 to V11 run on the finished page, so it says so and links to its own run's folder, which holds their result.
  The error rate is not built: reviews/status.json has no field for it yet.
- W7. Method page: how records are read and checked. It says plainly that software and AI do the reading.
- W8. Corrections page: how to report an error, with each correction logged.
- W9. Every page says it is not a government site. No seals or agency logos.
- W10. Every page reads fully with scripts off, works on a phone, and uses real tables and real text.
- W11. Pages are built from verified records only. Nothing unverified reaches a page.
- W12. A FAIL review sets reviews/status.json to "under review", and the next build shows an "under review"
  banner on every page until a later review clears it. The banner is up unless the status is "clear" and the verdict is
  not FAIL, so a flag that is spelled another way, empty or lost shows the banner too. The banner says a review did not
  pass only when the verdict is FAIL. Otherwise it says the review is not finished.
- W13. The site that is on makaiacquisitions.com today stays untouched on its present host until go-live.
- W14. A contract table with more than 10 rows has filters above it: a search box, the end-date status, the
  trade label, the agency once two are read, and the row order. One script file served from the site does it.
  It hides rows and moves rows. It never changes a value. A line says how many rows show out of how many.
  With scripts off the controls do not show and every row does, so W10 and A7 hold. Makai asked for filters
  on 2026-12-29.
- W15. A row with a begin date and an end date read has a term bar drawn from those two dates. Every bar in
  a table is on one time scale, from January 1 of the year before the as-of date to December 31 three years
  after it, with a line at the as-of date. A row with a date missing, with a begin date printed after its
  end date, or with a term wholly outside the scale has no bar. A bar is at least 1.5 units wide so it can be seen. A term
  that ended before the as-of date never crosses the line. The bar is a drawing from
  verified data under hard rule 9, and it carries its two dates so a check can redraw it.
- W16. Type is Source Serif 4 for text and IBM Plex Mono for amounts, dates and contract numbers, served from
  the site with their SIL Open Font License 1.1 texts beside them. No page asks another site for a font, a
  script, a style or an image.
- W18. A clipping is one rectangle of one page of a stored file, drawn by the build. It is one row of the list, with
  its amount marked in yellow. A row with no amount read has no mark. It never takes in a column the register marks as
  never read, so no staff name reaches an image. It is the row the record names (R14), and it is made only when that
  row prints the record's quotes, field for field. A cell that holds only a dash mark is an empty cell here too (R10).
  Every published record of a contract list has one. Each is listed in site-manifest.json with its record, file hash,
  page, rectangle, marked cell and its own hash, so check V11 can draw it again. The home page shows the clipping of
  the first row of its table that has an amount. Its caption says which columns the crop leaves out on its left.
- W21. On a question page (W2) and a trade page (W3) the clipping of each contract row sits right under that row and
  moves and hides with it when a filter is used. The words above the table say what it is, that yellow on the amount
  is this site's mark, and that any other color is the agency's own. Words beside each clipping name its columns as
  the list heads them, because the table's own headings stay on screen above it and name other columns. On paper and
  on a phone it stays whole: paper shrinks it to fit, and a phone slides it. The image loads when a reader comes near
  it. With scripts off a browser loads them all. The rebid calendar has none: each of its rows is on its agency's
  page.
- W19. Every page that shows an agency's rows gives the file's own date, or says the agency's site gives none. When
  the file is older than its update_cycle_days (S9), the page says how many days old it was at the last run and
  what the limit is. Numbers of rows read, shown and left out are counts like any other, and V6 checks them.
- W20. A row with no contract number or department says so beside the bid name (R10).
- W22. A browser may start a new line after a slash or a comma between two words of a quote (a wbr tag). The words are
  the same. Some names join four words with slashes and some suppliers join names with commas, and one of them could
  slide a page sideways on a phone and hold the whole site. Long words joined by "&" still could. No name in the list
  does.
- W17. Yellow marks a quote. In a table it marks the two figures a bidder reads first, the amount and the end
  date, on each row whose end date has not passed, and the table says so. The stamp color is used for the as-of date, the as-of line on a term bar and
  the under-review banner, and for nothing else.

## 8. Writing for AI search (A)

- A1. One page, one question. The title and main heading are the question as a contractor would type it.
- A2. Answer first, as dated fact, filled from data only: "As of {date}, the City of Arlington's contract
  list shows {n} active mowing and grounds contracts. The largest is {vendor} at {amount}, running through
  {end date}."
- A3. Buyer words sit beside the agency's own bid name and contract number.
- A4. The price and who it is for are stated: free to read, alerts about $19 a month, next to what the
  alternatives cost. Until alerts are built and their gate has closed (M5), no page states an alert price or
  says an alert exists. Pages say free to read and nothing more. Makai, 2026-12-29: "it shouldnt be promising
  something that isnt able to be truly implemented".
- A5. Every row links to its record and page. Every page shows the run it was built from, and every page that shows an
  agency's rows shows its as-of date.
- A6. One spelling for each agency, vendor and trade on every page.
- A7. All rows are shown. No teaser.
- A8. robots.txt allows OAI-SearchBot, ChatGPT-User, GPTBot, Claude-SearchBot, Claude-User, ClaudeBot,
  PerplexityBot, Perplexity-User, Googlebot and Bingbot. The sitemap carries last-modified dates.
- A9. JSON-LD for Dataset, FAQPage, BreadcrumbList and Organization, plus an llms.txt. Each page has one JSON-LD block, in
  its head, for programs that read pages.
  - Organization, on the home page and /about/: the name, the address of the home page, and the notice of W9.
  - BreadcrumbList, on every page but the home page: the way from the home page to this one, by the site's name, the names in
    the menu, and the agency's or the trade's own name.
  - FAQPage, on each page whose heading is a question: the heading, and as its answer the "under review" banner when it is up
    (W12) and every paragraph the page puts between its heading and its rows, but for the line that names the run and what is
    in the hidden filter form. So the banner, the file's own date, its age, the rows left out, how a trade's rows
    were picked, and the sentence that a past end date does not prove a contract ended go wherever the answer goes (W19). The
    answer opens with its as-of date, so the page's entry gives no other.
  - Dataset, on each agency's page: that page's list under the page's own heading, the same answer as its description, who
    made it, and the agency's file it was read from with that file's own date.
- A11. A reader does not see the block, so it may say nothing the page does not show. Each text in it stands on the page,
  line for line: a wrapped quote keeps its line breaks (R3a). Only the word "row" that links to a row and the link to report an
  error are left out. Each address in it is a page of this site or a stored source's own address. It claims no license, rating, price, area, postal address or contact.
- A10. Visits referred by chatgpt.com, perplexity.ai, claude.ai, gemini.google.com and copilot.microsoft.com
  are counted, and crawler hits are counted by name, where Makai can read them.

## 9. Voice and look (D)

The Website section of BUILD_PACK.md is the full rule set. The claims a check enforces:

- D1. Voice: a clerk who knows the file. Who, what, how much, until when, and where it says so. Numbers
  exactly as the record prints them. The reader is addressed only in instructions.
- D2. V10 bans, in page copy and not in record quotes: additionally (opening a sentence), align with, boasts,
  bolstered, crucial, deep dive, delve, emphasizing, enduring, enhance, fostering, garner, highlight (verb),
  interplay, intricate, key (adjective), landscape (figurative), meticulous, pivotal, robust, showcase,
  tapestry, testament, underscore (verb), valuable, vibrant. Also: inflated importance, promotional
  adjectives, vague attribution, chatbot phrases, process narration outside /method/, em dashes, emoji,
  title-case headings, italics for emphasis, more than one bold figure per page.
- D3. The lint looks for clusters as well as single words, and it is a floor. The site review at G2 covers
  what a lint cannot see.
- D4. Look: the public ledger. A book serif for text and headings, a monospaced face for amounts, dates and
  contract numbers, both open license and self-hosted. Off-white page, near-black text, highlighter yellow on
  quotes, one stamp color for the verified date. Flat color only. Tables ruled like a ledger. No motion
  beyond hover and focus states.
- D5. Images: a clipping cropped from the stored PDF with the quoted figure highlighted, a drawing made from
  verified rows, or a file Makai supplied. Nothing else. V11 enforces it.
- D6. Banned on every page: AI-generated images, stock photos and stock illustration, gradients, glass blur,
  glow, floating cards, a hero banner with a slogan and two buttons, three feature cards in a row, icon
  grids, emoji, testimonials, star ratings, customer logos, animated counters, anything invented.

## 10. Operations (O)

- O1. Daily, on the runner: fetch, to text, parse registers, verify, build, check the site, publish, log. No AI in this path.
- O2. Weekly: the Extractor reads queued agenda items and award letters from the repo and writes records with
  quotes. It works only from files in the repo and writes only to data/ and extract/.
- O3. Weekly: the Reviewer follows REVIEWER.md in a session that has not seen the build work. It writes only
  to reviews/, including reviews/status.json. It never edits code, spec, data or logs. A fix plan from a gate
  diagnosis is a file in reviews/, and the Driver links it from STATE.md.
- O4. The Builder, Driver and Extractor never write to reviews/.
- O5. The Driver is a daily scheduled task. Each run reads STATE.md and the latest review, does the next
  unblocked phase step, pushes, and updates STATE.md and CHANGELOG.md. One phase step per run. Two failures at
  one gate hand the diagnosis to the Reviewer. A third stops the Driver and notifies Makai. It turns itself
  off at the finish line.
- O6. Three scheduled tasks exist and no others: Driver daily, Reviewer weekly from M3, Extractor weekly
  from M4.
- O7. Free tools only: a GitHub repo, GitHub Actions as the runner, plain HTML, Claude sessions. No database
  and no paid API. No step spends money or creates an account.
- O8. No key or password is ever asked for, printed or committed. Makai enters each one in the host's secret
  store. Subscriber data never enters the repo.

## 11. Alerts and paid tier (M), built only if gate G5 passes

- M1. Free alerts: the subscriber picks a trade and agencies. An email goes out 180, 90 and 30 days before a
  tracked contract's stated end date, and when a new award posts.
- M2. Paid, about $19 a month per trade: the same alerts across all covered agencies, full bid tabulations
  where published, and CSV export.
- M3. Checkout, receipts and cancellation run through the payment provider. Every email has an unsubscribe
  link and a mailing address. Alert emails go only to people who signed up.

## 12. Phases and gates

| Phase | What gets built | Gate before the next phase |
|---|---|---|
| M0 Probe | Repo, SPEC.md, STATE.md, REVIEWER.md, RUNBOOK.md, the probe workflow, the Driver task. | G0: at least 3 sources fetched and stored. The 3 with the most rows carrying vendor, amount and end date become the launch agencies. |
| M1 Registers | Parser for structured contract lists, starting with the easiest probed source. Run log. Verifier V1 to V5. | G1: every published value passes V2 and V3 on 3 straight runs. A Reviewer pass on 15 records returns PASS. |
| M2 Site and pages | The full site in the public-ledger direction. Clippings, writing rules, V6 to V11. | G2: every page passes V6, V8, V10 and V11. A site review in a separate session returns PASS. |
| M3 Staging launch | Deploy to the staging site. Daily runner. Weekly Reviewer task. The go-live kit. | G3: 14 straight daily runs pass. 2 straight weekly reviews PASS. |
| M4 Extractor | Agenda items, award letters and bid tabulations through the Extractor. Agencies 4 and 5. | G4: 2 straight reviews PASS with extracted records in the sample. |
| Go-live | Only Makai: the DNS record and the analytics account from the go-live kit. | The site answers on makaiacquisitions.com. |
| M5 Demand | Free email signup for rebid alerts by trade. Needs an email account and key from Makai. | G5: within 60 days, 25 signups and 20 AI-referred visits. |
| M6 Paid | Payments and paid alerts. Needs a payment account, a mailing address and a legal read from Makai. | Starts only after G5. |

- G-1. Thresholds are starting values. One changes only before its phase begins, never at the decision point.
- G-2. A failed gate means fix or stop. No phase is skipped.
- G-3. Each gate is closed from the evidence in the log, and STATE.md links that evidence.
- G-4. Stop rule: ninety days after launch, if AI-referred visits are 0 and signups are under 10, stop adding
  agencies, keep the runner on, test a second trade's wording for 30 days, then keep or shut down.

## 13. The finish line

All of these are true at once:

1. 5 or more agencies are live and fetched daily.
2. Every published value passes all 11 checks.
3. Runs have gone 30 straight days with no manual fix.
4. 4 straight weekly reviews returned PASS, with extracted records in the samples.
5. The site review returned PASS against the Website rules.
6. A test subscriber receives a correct alert and can unsubscribe.
7. A test purchase completes, unlocks paid alerts and cancels cleanly.
8. AI-referred visits and crawler hits are counted where Makai can read them.

Items 6 and 7 apply only if gate G5 passes.
