# web/: the site builder (M2)

Branch m2-site. Not merged, deployed or published before gate G1 closes. STATE.md on main says where G1 stands.

Build: `python -m web.build --out public`. Output is plain files. `public/` is not committed.

## Built and tested (tests/test_site.py, tests/test_site_filters.py)

- Pages: `/`, `/agencies/`, `/agencies/arlington/`, `/trades/`, one page per trade with 5 rows or more,
  `/rebids/`, `/method/`, `/proof/`, `/about/`, `/corrections/`.
- `robots.txt` with the ten named crawlers, `sitemap.xml` with last-modified dates, `llms.txt`.
- `site-manifest.json`: each page with the record IDs it shows, its counts, its as-of date and run ID. Check V6
  will read it.
- Pages come from data/records/ only. One record that does not say verified stops the build.
- A wrapped value is shown as its lines. A past end date is shown as passed, never as open.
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
  package is missing. The GitHub runner does not have it yet, so the daily run skips those two tests.
- Hooks for check V6: a quote sits in an element with `data-q`, a row carries `data-record`, a count carries
  `data-count` or `data-count-of`, a term bar carries `data-start` and `data-end`.
- Clippings (W18): web/clip.py crops one row from the stored PDF and marks the amount. The home page shows one,
  for the first row of its table. The crop starts right of the two staff columns, so no staff name is in the
  image. No clipping is made unless exactly one row on the page prints the record's quotes. Each is listed
  under "images" in site-manifest.json with its box, page, file hash and own hash, for check V11.
  Pillow is pinned in requirements.txt for it.
- No page states an alert price or says an alert exists (SPEC A4, Makai 2026-12-29).

## From review 2026-12-29 (PASS WITH NOTES)

- N12, fixed here: the banner test reads reviews/status.json as it stands, and a second test builds with the
  flag up and with it down. With the review's cleared flag, every test in tests/test_site.py passes.
- The home page now shows each agency's as-of date and the file's own date above its table.
- For the site review: a row whose begin date is printed after its end date ("3 1 36") gets no term bar and no
  countdown from the begin date. Contract 25-0371 is two rows and is never added up.

## Next, in this order

1. Checks V6, V7, V8, V10 and V11 in verify/, with the fixtures SPEC.md section 5 names. They read the built
   pages with their own code and share nothing with web/. The style test in tests/test_site.py is a stand-in
   for V10 until then.
2. Clippings for each row on question pages. The home page has its one. Check V11 must draw each clipping
   again with PDFium from the manifest entry and compare.
3. Install playwright in the daily workflow so the browser check runs there too.
4. JSON-LD for Dataset, FAQPage, BreadcrumbList and Organization (SPEC A9).
5. The agency guide box (W5) and the how-to-bid box (W2). Each fact needs a stored source first.
6. A build step in the daily workflow, after the verifier, and V9.

## Open, needs Makai

- /about/ should say who runs the site and from where. The page says only what the repo can back.
- /corrections/ points to the public repo's issues. A contact address is his to choose.
- SPEC A4 asks for the alert price on pages. Alerts are not built, so no price is shown yet.
