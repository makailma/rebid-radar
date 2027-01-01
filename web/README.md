# web/: the site builder (M2)

On main since 2026-12-29 (branch m2-site was merged after gate G1 closed). Not deployed, not published. Nothing is
published before gate G2 closes. STATE.md says where G2 stands.

**The site tests read tests/site_repo/, never the live folders.** It is a frozen copy of config/, data/, raw/index.jsonl,
reviews/status.json and the run logs as they stood after run 2026-12-29T0312Z. The live folders change with every daily
run, and the daily workflow runs the tests before it fetches. A test that named a live date stopped passing the day after
it was written. A new test that names a date, a count or a run ID reads the frozen copy (`SITE_REPO` in tests/conftest.py).

Build: `python -m web.build --out public`. Output is plain files. `public/` is not committed.
Check: `python -m verify.site --site public`. Exit code 0 means the page checks passed.
The daily run builds and checks the site every time, after the verifier, with `--run-id`. That adds V9 and the two browser
checks, and writes runs/<run_id>/site-checks.json. A laptop gets both browser checks with
`(cd tests/browser && npm ci && npx playwright install --only-shell chromium)`, then the two `node` commands below.

## Built and tested (tests/test_site.py, tests/test_site_filters.py, tests/test_site_look.py, tests/test_verify_site.py)

- Pages: `/`, `/agencies/`, `/agencies/arlington/`, `/trades/`, one page per trade with 5 rows or more,
  `/rebids/`, `/method/`, `/proof/`, `/about/`, `/corrections/`.
- `robots.txt` with the ten named crawlers, `sitemap.xml` with last-modified dates, `llms.txt`.
- One JSON-LD block in each page's head, for programs (SPEC A9, A11): Organization on `/` and `/about/`, BreadcrumbList on every
  page but the home page, FAQPage on each page whose heading is a question, Dataset on each agency's page. web/build.py cuts
  its texts from the page (`linked_data`). verify/pages.py writes the same block from its own page (`for_programs`), V6 compares
  the two, and V7 and V8 read the block on its own: no key off a short list, no text the page does not show, no address that is
  no page and no source. It says nothing of price, area or license. Tests: `for_programs` in tests/test_verify_site.py.
- `site-manifest.json`: each page with the record IDs it shows, its counts, its as-of date and run ID. The page
  checks prove it like any page and never trust it.
- Pages come from data/records/ only. One record that does not say verified stops the build.
- A wrapped value is shown as its lines. A narrow screen may start a new line after a slash between two words (SPEC
  W22). A past end date is shown as passed, never as open.
- The as-of date is the day the agency's site last answered with the file in use. The file's own date is shown.
- The "under review" banner shows while reviews/status.json says so.
- The look (SPEC W16, W17): style.css. Source Serif 4 and IBM Plex Mono, served from web/fonts/ with their
  license texts. Yellow on the amount and the end date, one stamp color, ruled tables, no cards.
- Term bars (W15): one drawing per row from its begin and end date, on one scale per table.
- Filters (W14): filter.js on any table with more than 10 rows. Search, end-date status, trade label, agency
  once two are read, and row order. A link can carry a filter, such as `/agencies/arlington/?end=90`. With
  scripts off the form stays hidden and every row shows.
- tests/browser/filters.js runs the filters in a headless browser and works each rule out again from the row's
  own attributes. tests/test_site_filters.py runs it, and skips with a reason where node with the playwright
  package or its browser is missing. The daily workflow installs both.
- Both browser checks take the pages they open from site-manifest.json, so they run on any day's site.
- Page checks V6, V7, V8, V10 and V11 (verify/site.py, verify/pages.py, verify/style.py, verify/htmlread.py, SPEC
  section 5 and V-D11). They share nothing with web/. verify/pages.py holds the approved wording. It writes each page
  again from the records, and V6 compares that page with the built one, tag by tag and word for word.
- style.css, filter.js and web/fonts/ are held to one approved SHA-256 each, in verify/pages.py (SPEC V-D13). After an
  edit, run `node tests/browser/look.js public` and `node tests/browser/filters.js public`, then put the new hash there.
  look.js opens the home page, each agency's page, the shortest trade page and three text pages in a real browser at
  four widths and reads what shows: the notice, each cell under its heading, each term bar on its years, no text cut,
  broken, tiny or struck out. It compares three clippings a page with the file they come from, drawn both ways a browser
  can draw a box that scrolls, prints the page to letter width, follows each link to a row, and tries 360 and 320 pixels
  for a sideways scroll.
- **New copy goes in two places: web/ and verify/pages.py.** That is on purpose. A change made in one of them alone
  fails V6, so no page ships wording that was not approved.
- An agency's file is flagged on every page with its rows once it is older than update_cycle_days (W19). The Arlington
  file is. An agency's site that has not answered for 7 days is flagged too (S10).
- Hooks the checks read: a quote sits in an element with `data-q`, a row carries `data-record`, a count carries
  `data-count` or `data-count-of`, a term bar carries `data-start` and `data-end`.
- Clippings (W18, W21): web/clip.py crops one row from the stored PDF and marks the amount. All 333 rows have one. It
  sits in the line under its row (`<tr class="printed">`) on the agency's page and the trade pages, and filter.js moves
  and hides the two together. The home page shows one, for the first row of its table that has an amount. The crop starts
  right of the two staff columns, so no staff name is in the image. The row is the one the record names, and no clipping
  is made unless it prints the record's quotes. Each is listed under "images" in site-manifest.json with its box, page, file hash and own hash, for
  check V11. A published row with no clipping fails V11. Pillow is pinned in requirements.txt for it.
- The clippings are 14 MB on disk for 333 rows, about 41 KB each. A browser loads one when a reader comes near it. With
  scripts off it loads them all. A build takes about 10 seconds and the page checks about 5.
- tests/conftest.py draws and checks each distinct clipping once per test process, by the real code. Without that every test
  that builds or checks a site would draw all 333.
- No page states an alert price or says an alert exists (SPEC A4, Makai 2026-12-29).

## From review 2026-12-29 (PASS WITH NOTES)

- N12, fixed here: the banner test reads reviews/status.json as it stands, and a second test builds with the
  flag up and with it down. With the review's cleared flag, every test in tests/test_site.py passes.
- The home page now shows each agency's as-of date and the file's own date above its table.
- For the site review: a row whose begin date is printed after its end date ("3 1 36") gets no term bar and no
  countdown from the begin date. Contract 25-0371 is two rows and is never added up.

## Next, in this order

1. The agency guide box (W5) and the how-to-bid box (W2). Each fact needs a stored source first.
2. The deploy step in the daily workflow, once Pages is on (STATE.md, B7). It runs only when the site check passed.
   The error rate on /proof/ (W6) needs a field in reviews/status.json, which only the Reviewer writes. The
   page shows no error rate until then.
3. The sitemap's last-modified date is the as-of date. A page also changes when the "under review" banner goes up or down, or when
   the site has not answered for a week, and the sitemap does not say so yet.
4. Before a second agency's list is read: one as-of date per agency on shared pages (SPEC V-D12). V7 fails a page
   that mixes fetch days until then. Also: the questions on trade pages and the rebid calendar say "cities", which is wrong
   once a county is read. Two lists of one agency would give two pages with one name. A count of one reads "1 contracts".
   tests/browser/filters.js does not try the Agency choice, because no page offers it yet.
   For the clippings: a list with no amount column stops the build with a bare error, two rules drawn 1 point apart fail V11,
   and the caption on the home page says only what the crop leaves out on its left.

## Open, needs Makai

- /about/ should say who runs the site and from where. The page says only what the repo can back.
- /corrections/ points to the public repo's issues. A contact address is his to choose.
- SPEC A4 asks for the alert price on pages. Alerts are not built, so no price is shown yet.
