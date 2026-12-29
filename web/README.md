# web/: the site builder (M2)

Branch m2-site. Not merged, deployed or published before gate G1 closes. STATE.md on main says where G1 stands.

Build: `python -m web.build --out public`. Output is plain files. `public/` is not committed.

## Built and tested (tests/test_site.py)

- Pages: `/`, `/agencies/`, `/agencies/arlington/`, `/trades/`, one page per trade with 5 rows or more,
  `/rebids/`, `/method/`, `/proof/`, `/about/`, `/corrections/`.
- `robots.txt` with the ten named crawlers, `sitemap.xml` with last-modified dates, `llms.txt`.
- `site-manifest.json`: each page with the record IDs it shows, its counts, its as-of date and run ID. Check V6
  will read it.
- Pages come from data/records/ only. One record that does not say verified stops the build.
- A wrapped value is shown as its lines. A past end date is shown as passed, never as open.
- The as-of date is the day the agency's site last answered with the file in use. The file's own date is shown.
- The "under review" banner shows while reviews/status.json says so.
- The look: style.css. Serif text, monospace for amounts, dates and numbers, yellow on quotes, ruled tables.

## Next, in this order

1. Checks V6, V7, V8, V10 and V11 in verify/, with the fixtures SPEC.md section 5 names. They read the built
   pages with their own code and share nothing with web/. The style test in tests/test_site.py is a stand-in
   for V10 until then.
2. Clippings: the row cropped from the stored PDF with the amount marked, and its provenance entry for V11.
   One on the home page, one per row on question pages.
3. Fonts: an open-license serif and monospace, self-hosted. style.css names Source Serif 4 and IBM Plex Mono
   and falls back to system faces until the files are in web/fonts/.
4. JSON-LD for Dataset, FAQPage, BreadcrumbList and Organization (SPEC A9).
5. The agency guide box (W5) and the how-to-bid box (W2). Each fact needs a stored source first.
6. A build step in the daily workflow, after the verifier, and V9.

## Open, needs Makai

- /about/ should say who runs the site and from where. The page says only what the repo can back.
- /corrections/ points to the public repo's issues. A contact address is his to choose.
- SPEC A4 asks for the alert price on pages. Alerts are not built, so no price is shown yet.
