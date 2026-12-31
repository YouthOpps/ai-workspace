# Source collection and publication

Each authorized refresh follows the [four steps](../SKILL.md#architecture). Only the ordinary source Action contacts the publisher and publishes. Use [offline verification](development.md) during development. Identify every request, including redirects and retries, with `YouthOppsBot/1.0 (+https://youthopps.org/bot/)` as the User-Agent. Use only public data, with attribution and links to the original publisher. Do not bypass login, publisher restrictions or human verification.

## 1. HTTP access

Start each run with a paced HTTPS GET of `/robots.txt` on the intended origin. Reuse its response in step 2. A separate homepage probe is unnecessary. Apply the same HTTP handling to later requests and check a newly encountered origin before reading its content.

- Retry transient DNS, TLS, timeout and server failures within a bounded limit. Apply the [coverage rules](#3-pacing-and-collection) to unresolved requests.
- A required endpoint (including the initial robots request) returning 401, 403 or 451, an explicit applicable prohibition or a genuine access challenge produces `blocked`. Treat a quota response as a timing issue under step 3.
- Use only public destinations for redirects. Never forward GitHub credentials to a publisher.

## 2. Robots and explicit restrictions

Evaluate the rules for the bot and the actual target path, including any query. A missing robots file (404 or 410), a valid empty file or no applicable disallow permits collection. An explicit HTTP refusal under step 1 blocks this run on that origin. Handle 429 under step 3. Other unexpected responses or network errors prevent checking the file and produce `failed` if the problem persists.

Skip explicitly disallowed paths. If the required scope is prohibited, record `blocked` with the affected route and reason. A general copyright statement, an isolated keyword, changed layout, page fingerprint or new terms link does not establish a prohibition. Respect actual restrictions on the intended collection.

## 3. Pacing and collection

Allow five hours of total active collection per source run across steps 1–3. Sum worker running time, including concurrent work and waits, from the first runner start. Account for prior workers on resume. Exclude queue time before startup and reserve publication separately. Coordinate workers to stop cooperatively before the limit. Bound requests and retries by remaining time. If a wait or request cannot fit, save the strongest next permitted time and hand off verified progress. Never shorten pacing, quotas or embargoes to fit.

Apply one publisher budget from the first robots request through every page, detail request, redirect and retry. Honor explicit publisher restrictions and active cooldowns. Use valid rate headers for the applicable quota, remaining requests and reset time. Where the publisher gives no usable timing information, default to at most five requests in any rolling 60 seconds, at least 12.2 seconds after the preceding response completes and at least 30 seconds between inventory page completions and the next inventory request. The inventory delay does not apply to ordinary details or robots.

On HTTP 429 respect `Retry-After` and any longer active restriction. Without a usable deadline, back off for 30 minutes and double the fallback on repeated throttling. If the wait exceeds the remaining budget, carry the next permitted time forward and report incomplete coverage. Keep only the small amount of operational state needed for timing and known restrictions. If history is missing, start tracking with the current run. Preserve any known active cooldown and explicit refusal. Old run inventories, checksums and reconstructed request histories are unnecessary.

Choose a reliable, permitted official route for the complete inventory. Compare stable identities, pagination, older calls, edited and removed records, field quality and request cost. Prefer the less expensive route when coverage and reliability are equivalent.

1. Prefer a complete official public API. If it is unavailable or incomplete, check official RSS or Atom feeds for coverage, full details and changes.
2. Fill verified gaps using official XML, sitemaps, public JSON endpoints used by the website, embedded structured data or public data files. Verify publisher provenance. Never guess private routes.
3. Use semantic HTML only for information that the permitted structured routes cannot supply. Prefer stable labels and links over layout positions. Consider a free browser on Actions only when rendering is necessary.

When a request fails, retain the affected path and reason without sensitive parameters. Distinguish quota evidence from an unexplained 403. On an explicit access refusal, stop the affected origin for the current run. Respect an active denial in every environment. Never switch hosts or identities to replay a refused request.

For later runs, distinguish a past HTTP error from a continuing restriction. An isolated historical status without evidence of a continuing restriction does not justify a permanent lock. After any applicable cooldown, an authorized new run may start normally with robots. Respect current refusals, login requirements, challenges and applicable prohibitions. Record the proven scope and any independent permitted alternatives. Never conceal an incomplete scan.

In `get_data()`, prefer official descending application-deadline order. Stop early only when the publisher guarantees that order across all remaining pages, including placement of unknown dates, and every remaining call can safely be excluded. Protect existing calls and possible renewals, extensions and reopenings. Publication or modification order, known IDs and an expired page cannot establish this cutoff. Otherwise page to the end and filter locally. Supplement limited feeds with the public archive. Deduplicate by stable ID.

Keep independently verified results as collection proceeds. After an isolated URL failure continue independent permitted work and use verified alternatives. At a collection error, refusal or budget boundary, hand off completed results, coverage gaps and timing state. Resume only where source evidence supports coverage across runs. Revisit unresolved gaps before claiming full success.

## 4. Format and publish

Map records to the [website input](https://github.com/YouthOpps/youthopps.github.io/blob/main/scripts/data.mjs). Preserve source identity, IDs and original creation and first-seen timestamps. Use the publisher's timezone, a per-record timezone for mixed sources or `data_source.LATEST_DAY` (UTC−12) when unknown. Apply the stated closing instant or keep a date-only call open through the entire local day.

At every run end, including zero progress, apply verified extensions and reopenings before removing conclusively expired or genuinely closed calls from this source, including older stored rows. Keep unknown dates unless closure is confirmed. Absence, broken links and age cannot establish closure. Exclude previously unseen calls due today or in the next three local calendar days. Keep existing near-due calls until actual expiry or confirmed closure.

On incomplete coverage, overlay only independently verified, fully formatted records by stable ID on the prior snapshot. Preserve all unseen unexpired records. Use the shared publication path to atomically write only `datas/<slug>/data.json` and `datas/<slug>/metadata.json` in YouthOpps/data-source. Recheck the latest snapshot on contention and preserve other publishers' updates. Count the resulting records, including verified first-run progress. An empty list requires complete coverage or cleanup leaving no valid prior records.

| Run state | Metadata status | Effect |
|---|---|---|
| success | success | Complete coverage. Update the full-success time. |
| partial | fail | Verified progress with gaps or budget exhaustion. Report the reason. |
| failed | fail | Report the failed step and unresolved gaps. |
| blocked | fail | Report the explicit refusal and affected scope. |

Keep the last full-success time on every incomplete run, including failures and refusals with verified progress. Leave it unknown before first full success. Record the attempt time, detailed state, count and concise sanitized diagnostics. Report publication errors separately.

## Production evidence

The source's ordinary production Action is the evidence for a real refresh. Report the run URL, outcome, relevant reason, pages scanned, records read, excluded and published, and the resulting data revision when available. Show partial, failed and blocked outcomes in Actions even when data was published. Check the resulting source pair and confirm site consumption after synchronization. Account for the daily site sync. Keep diagnostic messages free of secrets. Use the Actions log and summary without separate test scripts, test workflows or test artifacts.
