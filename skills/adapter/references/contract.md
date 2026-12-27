# Source collection and publication

Each authorized refresh follows the [four steps](../SKILL.md#architecture). The same access rules apply to [host verification](development.md) and GitHub Actions. Only the ordinary production Action publishes. Identify every request, including redirects and retries, with `YouthOppsBot/1.0 (+https://youthopps.org/bot/)` as the User-Agent. Use only public data, with attribution and links to the original publisher. Do not bypass login, publisher restrictions or human verification.

## 1. HTTP access

Start each run with a paced HTTPS GET of `/robots.txt` on the intended origin. Reuse its response in step 2. A separate homepage probe is unnecessary. Apply the same HTTP handling to later requests and check a newly encountered origin before reading its content.

- DNS, TLS, timeout and server failures produce `failed` if a bounded retry does not recover. A missing required content URL also fails the run.
- A required endpoint (including the initial robots request) returning 401, 403 or 451, an explicit applicable prohibition or a genuine access challenge produces `blocked`. Treat a quota response as a timing issue under step 3.
- Use only public destinations for redirects. Never forward GitHub credentials to a publisher.

## 2. Robots and explicit restrictions

Evaluate the rules for the bot and the actual target path, including any query. A missing robots file (404 or 410), a valid empty file or no applicable disallow permits collection. An explicit HTTP refusal under step 1 blocks this run on that origin. Handle 429 under step 3. Other unexpected responses or network errors prevent checking the file and produce `failed` if the problem persists.

Skip explicitly disallowed paths. If the required scope is prohibited, record `blocked` with the affected route and reason. A general copyright statement, an isolated keyword, changed layout, page fingerprint or new terms link does not establish a prohibition. Respect actual restrictions on the intended collection.

## 3. Pacing and collection

Apply one publisher budget from the first robots request through every page, detail request, redirect and retry. Honor explicit publisher restrictions and active cooldowns. Use valid rate headers for the applicable quota, remaining requests and reset time. Where the publisher gives no usable timing information, default to at most five requests in any rolling 60 seconds, at least 12.2 seconds after the preceding response completes and at least 30 seconds between inventory page completions and the next inventory request. The inventory delay does not apply to ordinary details or robots.

On HTTP 429 respect `Retry-After` and any longer active restriction. Without a usable deadline, back off for 30 minutes and double the fallback on repeated throttling. If the wait exceeds the available run time, record `failed` and carry the next permitted time forward. Keep only the small amount of operational state needed for timing and known restrictions. If history is missing, start tracking with the current run. Preserve any known active cooldown and explicit refusal. Old run inventories, checksums and reconstructed request histories are unnecessary.

Choose the most reliable permitted official route that covers the complete inventory. Compare stable identities, pagination, older calls, edited and removed records, field quality and request cost. Prefer the less expensive route when coverage and reliability are equivalent.

1. Evaluate the publisher's public API and RSS or Atom feeds first. Check each feed's window and whether full details and changes are represented.
2. Fill verified gaps using official XML, sitemaps, public JSON endpoints used by the website, embedded structured data or public data files. Verify publisher provenance. Never guess private routes.
3. Use semantic HTML only for information that the permitted structured routes cannot supply. Prefer stable labels and links over layout positions. Consider a free browser on Actions only when rendering is necessary.

When a request fails, retain the affected path and reason without sensitive parameters. Distinguish quota evidence from an unexplained 403. On an explicit access refusal, stop the affected origin for the current run. Respect an active denial in every environment. Never switch hosts or identities to replay a refused request.

For later runs, distinguish a past HTTP error from a continuing restriction. An isolated historical status without evidence of a continuing restriction does not justify a permanent lock. After any applicable cooldown, an authorized new run may start normally with robots. Respect current refusals, login requirements, challenges and applicable prohibitions. Record the proven scope and any independent permitted alternatives. Never conceal an incomplete scan.

In `get_data()`, follow pages or cursors to the end and include older calls still open on the run date. Supplement a limited feed with the public archive. A known ID, old publication date or one expired page does not justify stopping. Deduplicate by stable ID. A repeated cursor, missing required page or unreadable essential data makes the scan incomplete. Ignore cosmetic edits, unrelated news, count changes and revised wording when the actual data remains readable.

## 4. Format and publish

Map records to the [website input](https://github.com/YouthOpps/youthopps.github.io/blob/main/scripts/data.mjs). Preserve existing IDs and first-seen dates. Exclude explicitly closed opportunities and expired deadlines. Keep a date-only deadline through the end of the relevant publisher day. Use an explicit closing instant where given. A missing deadline stays unknown. Publication dates alone never establish expiry.

On a complete refresh, atomically write only `datas/<slug>/data.json` and `datas/<slug>/metadata.json` in `YouthOpps/data-source`. Retain other publishers' updates. A complete inventory with no current calls may produce an empty list. A parsing failure or partial scan must never replace good records.

| Run state | Metadata status | Effect |
|---|---|---|
| `success` | `success` | Publish the complete result and update the success time. |
| `failed` | `fail` | Preserve the previous records and success time. Report the failed step. |
| `blocked` | `fail` | Preserve the previous records and success time. Report the explicit refusal. |

Use `state` for the detailed result and keep `status` compatible with the site. Keep source identity, attempt and success times, record count and a concise sanitized message. On failure update metadata only when a previous successful pair exists and publication is available. Before the first successful publication, report failure in Actions without creating a source folder.

## Production evidence

The source's ordinary production Action is the evidence for a real refresh. Report the run URL, outcome, relevant reason, pages scanned, records read, excluded and published, and the resulting data revision when available. A failed or blocked refresh must be visible as such in Actions. Check the published source after a successful run and confirm the site consumes it after synchronization. Account for the daily site sync. Keep diagnostic messages free of secrets. Use the Actions log and summary without separate test scripts, test workflows or test artifacts.
