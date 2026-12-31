# Rebid Radar

Who holds the contract, what it pays, and when it rebids.

Rebid Radar is a Makai Acquisitions product. It reads public contract records from city and county agencies in
Dallas-Fort Worth and publishes one page per agency and trade, with each fact quoted from its source.

This is not a government site, and this repository is not run by any agency.

## What is here

| File or folder | What it holds |
|---|---|
| SPEC.md | What the product must do, as testable claims |
| STATE.md | Where the build stands |
| BUILD_PACK.md | The plan |
| REVIEWER.md | The reviewer's standing instructions |
| RUNBOOK.md | How to add an agency, handle a FAIL, rotate a key |
| CHANGELOG.md | What changed, newest first |
| config/ | Sources and trades |
| pipeline/ | Fetch, to text, parse, stage |
| verify/ | The verifier and the page checks. They share no code with pipeline/ or web/ |
| web/ | The site builder |
| raw/, text/ | Stored sources and their page text, by SHA-256 |
| runs/ | One folder per run: its manifest, its events and the results of its checks |
| reviews/ | One file per review |
| tests/ | Tests |

## The bot

Requests to agency sites come from GitHub Actions with the User-Agent `RebidRadarBot`. It reads robots.txt
first and obeys it, makes one request at a time, and does not retry a refusal. Software and AI read the
records. To report a problem or ask for a source to be left alone, open an issue in this repository.
