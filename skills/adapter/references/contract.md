# Adapter collection and publication contract

Read for collection, validation, pacing, metadata, publication or corresponding review. The architecture is defined in the parent skill; lifecycle is defined in the workspace workflow.

## Collection

- Use permitted official publisher access and genuine opportunities; no synthetic records or unsupported eligibility inference. Honor terms, robots, approved access methods and stricter publisher limits.
- Each publisher's adapters and agent-authored research/diagnostic requests
  share at most five physical starts in any rolling 60 seconds. Wait at least
  12.2 seconds after the preceding physical publisher attempt completes,
  including response closure or error, before the next physical start across
  endpoints, retries, redirects, pagination and concurrent paths. Measure actual
  outbound starts and completions, not reservations or intended delays.
  Coordinate or serialize overlapping test/production runs under that same
  publisher allowance. Preserve native request history, backoff and stronger
  publisher limits. Different publishers need no shared allowance.
- After a received HTTP 429, double BOTH CURRENT retained physical-request
  spacing and inventory-page gap, retaining at least the 12.2-second physical
  and 30-second inventory floors and all stronger known constraints. Persist
  those gaps, the strike count and embargo before reading the bounded response
  body, then stop that collection without another publisher request. The next
  deadline is the maximum of the retained embargo, a valid `Retry-After` and
  at least 1,800 seconds from the response, increased exponentially for repeated
  observed 429s. A shorter valid `Retry-After` never reduces that fallback.
  Preserve restrictive pacing, request history, repeated-429 state, unknown
  historical provenance and backoff across process/hosted-run restarts; restore
  them before publisher access and after failures. A fresh runner or another
  adapter must not create a fresh allowance.
- Validate nonempty records, source identity, stable IDs, duplicate IDs, URLs, dates, attribution and classification inside the implementation. Preserve existing public field names and envelopes; do not introduce a separate/shared schema file.
- Final record IDs must match the current [website consumer](https://github.com/YouthOpps/youthopps.github.io/blob/main/scripts/data.mjs) grammar `^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$`. Use stable globally unique identities, normally the source slug followed by a stable native identifier or deterministic digest. Reject duplicates case-insensitively; colons, underscores, whitespace and other separators are invalid.
- Validate final IDs and all records after every native-ID assignment or override, before returning the complete collection and before publication. Earlier validation of an intermediate/generated ID does not validate the final native ID. Preserve identity across repeated collection; do not derive it from record order or mutable titles.

### Factual indexing and publisher access

YouthOpps operates a noncommercial public factual catalogue. Index titles, basic opportunity facts and brief original summaries, and direct visitors to the official publisher for details and applications. Do not reproduce complete descriptions, images, private records or applicant data. Apply restrictions to the actual publisher, route and activity. A clause limited to commercial use does not by itself bar this noncommercial scope. Preserve any other clearly applicable access, automation or extraction restriction. These operational rules do not determine legal rights outside the approved catalogue scope.

Assess restrictions against the actual publisher, host/route, activity and intended output. Before blocking factual indexing on publisher terms, quote the exact clearly applicable automation or reuse clause and document its scope in the source README and issue evidence. Absence of an explicit licence, generic copyright/all-rights-reserved notices, or terms for a different service alone do not require permission or establish a prohibition. Preserve genuinely applicable express restrictions, including automated-collection bans and applicable database-extraction limits; unresolved applicability must be described accurately, without inventing a blanket legal conclusion or permission prerequisite.

For verified robots.txt retrieval only, treat HTTP 4xx responses other than 429, including 403/404/410, as unavailable REP rules under the selected [RFC 9309 policy](https://www.rfc-editor.org/rfc/rfc9309.html#section-2.3.1.3), consistent with [Google's documented 4xx handling](https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec#http-status-codes). A missing or unavailable robots file alone does not block ordinary requests to otherwise permitted public content for this catalogue. Preserve any already-known applicable restriction and assess the actual content response. Retain valid applicable explicit robots rules and other documented restrictions. Robots 429, `Retry-After` and existing embargoes retain rate-limit/backoff handling. Robots 5xx, TLS, DNS, timeout and other network failures are unreachable, not absent: stop or use valid cached constraints under [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html#section-2.3.1.4), without converting an initial failure into unrestricted access. Actual content 401/403, 429 or challenge/refusal bodies remain access or rate-limit failures even when robots is unavailable; stop rather than bypass authentication or protections.

Under the robots-only exception, a legacy durable hold may be reclassified only through an explicitly scoped, independently reviewed migration with exact-run provenance proving it arose solely from a robots-only 403 and contains no other content refusal or applicable restriction supporting that hold. Preserve physical request history, pacing, `Retry-After`, backoff and stronger embargoes; unknown or mixed provenance must not be blindly cleared. Apply robots-purpose classification through transport, retries and redirects before writing durable refusal state. Any subsequent real content block stops retrieval and remains retained. This narrow recovery exception qualifies the retained-refusal and disabled-hold rules below; it does not itself authorize production execution or certify complete collection.

### Reviewed robots redirect chains

[RFC 9309 section 2.3.1.2](https://www.rfc-editor.org/rfc/rfc9309.html#section-2.3.1.2)
permits robots retrieval through redirects across authorities and binds the
resulting rules to the original authority. A different destination path alone
does not establish an access prohibition. For this catalogue, an independently
reviewed redirect chain may retain robots purpose under these requirements:

- Start at the original HTTPS origin's literal `/robots.txt`. Before following
  a nonliteral destination, independent review must bind the exact originating
  request, actual redirect status and `Location`, complete response/closure
  evidence, source revision, and proposed next URL. Keep the witnessed chain and
  its original authority in the source README and issue evidence. New or changed
  destinations require review before access; a caller-supplied robots flag,
  guessed URL or path alias is insufficient.
- Permit at most five redirect hops, with loop detection and HTTPS public
  destinations validated at every hop. Reject credentials, authentication/login
  routes, private or special-address targets, unsafe URLs and unreviewed origin
  changes. Do not send credentials, rotate identity, use proxies or enter an
  authentication flow. Assess actual headers and visible challenge/refusal
  content before each follow; genuine protections and existing applicable
  restrictions still stop access.
- Preserve every physical start, completion, pending transaction, response and
  policy provenance, shared publisher pacing, `Retry-After`, MAX/backoff values,
  holds and unknown-history flags. The redirect chain creates no new allowance.
  A failed or interrupted assessment remains unresolved; later redirects or a
  rules change cannot settle it automatically.
- Apply the terminal REP result only to the initial authority. A verified
  terminal 4xx other than 429 is unavailable REP under the robots-only policy;
  429 retains all rate-limit and challenge handling. A 5xx, network failure,
  unverified chain or exhausted redirect bound is unresolved/unreachable, not
  an empty policy. HTTP 200 HTML, a soft-404 page or ambiguous content is not a
  valid empty REP result. Parse genuine REP and retain its applicable rules.
  The redirect destination does not thereby authorize ordinary content access
  on that authority, and ordinary content refusals remain refusals.

This changes the reviewable transport scope, not source execution authority.
Historical pending or held state still requires its own authenticated,
independently reviewed resolution; missing receipts cannot be recreated from
this rule. Collection, native testing, production and index verification remain
separate gates.

### Independently reviewed refusal scope

The robots-only exception above removes an incorrectly inferred content refusal; it does not erase a real content refusal. A separately authorized maintainer decision may instead retain a real refusal and establish its effective scope for unrelated resources. This is an explicit migration, not an automatic interpretation of HTTP 403, a new runner, a renamed family or a new source allowance. Before any further publisher request, independent review must accept all of the following:

- Complete original request/response and durable-state provenance identifies the exact event and its original scope. Retain the original held journal bytes, response status and digest, URL, timestamps and source revision. Missing, mixed or ambiguous refusal provenance remains globally held; an ordinary success on another route is not enough to remove a hold.
- The proposed scope is supported by publisher evidence: either a distinct public service on another origin that is not an alternative route to the refused resource, or a publisher missing-page response for one independently established expired call. A generic 403, an authentication requirement, a visible challenge or a successful alias does not establish a removed-call exception. Keep applicable express publisher restrictions and any independently supported broader hold effective.
- Preserve a permanent deny event for the refused resource and all known equivalent aliases; for a refused origin outside the admitted service, deny that entire origin. Do not retry those resources, switch identities, follow alternative application/authentication routes, use mirrors or proxies, or otherwise retrieve the refused material. A previously accessible distinct service is not permission to access the refused origin. Ambiguous resource identity must fail closed rather than be presumed unrelated.
- Name the exact admitted inventory/service scope and migration revision in public issue evidence and the source README. No runtime environment value, parser guess, new schema or default configuration may approve the transition. Unknown inherited restrictions remain restrictive and all physical history, pending barriers, stronger intervals, strikes, backoff, embargoes and unknown-history flags survive unchanged or by MAX/event union. Preserve shared pacing across the original family; do not create a fresh allowance for the admitted service.
- Migration and request admission reject unreviewed event/state digests, additional or unresolved holds, missing provenance, denied aliases and interrupted persistence. Verify these through actual-function inert controls before access. New content refusals still stop collection and persist a new restrictive event; this exception cannot automatically classify future failures.

This decision authorizes only the reviewed access scope. It does not establish legal clearance, complete inventory, native-test success or production readiness. Source implementation, complete actual collection, consumer validation and independently reviewed production handoff remain separate gates. These requirements also apply when admitting a new source from an existing shared research journal with a retained refusal.

### Transport and durable access state

On HTTP 429, persist the doubled CURRENT physical/page gaps, strike count and
MAX embargo under the collection rule above before reading a bounded response
body, so a body-read failure cannot lose the cooldown. Stop the collection
without another publisher request. An ordinary rate-limit response remains a
timed restriction; a genuine visible human-verification challenge also retains
a durable access hold. Invalid, negative, nonfinite or stale `Retry-After`
values alone never create an access hold. The at-least-1,800-second exponential
fallback also applies when a valid header is shorter; preserve longer headers
and all stronger known constraints.

Persist a source-bound pending transaction before every physical publisher
request. Keep it pending through all response-header, body and applicable REP
assessment, including cached target-policy decisions and numeric/backoff
calculations. Settle only after every resulting restriction and completion is
durable, with evidence matching that actual transaction. Neither an older
settled snapshot nor a healthy finalizer may clear an unresolved request; do not
confuse transient pending snapshots of a proven completed transaction with a
newer unresolved attempt.

Any persistence failure in a reservation, restrictive response state or
completion, or an unassessed policy-calculation error, must latch publisher
access closed for the rest of that process, including collection/initialization
reentry. Unsupported counters, numeric overflow or unsupported clock values
after a 429 are unassessed failures, not
successful completion with older limits. Preserve known stronger constraints in
memory and the durable pending barrier. Even if invalidation and failure-marker
writes both fail, a fresh process must reject unresolved local/owned state;
restoring an older healthy ZIP must not clear it. Do not export valid stale state
or claim that best-effort cleanup established successful persistence.

Before error signalling or cleanup that can itself fail, invalidate stale exportable pacing state only through an already validated, identity-checked owned file descriptor, truncating and syncing it before signalling failure or attempting unlink. Do not follow, modify or remove unsafe paths, symlinks, multiply linked files, unexpected owners or files with unsafe permissions. Signal-write or unlink failures, individually or together, must not leave valid stale JSON eligible for export; cleanup success does not establish successful state persistence.

Bind journal I/O and invalidation to the originally verified parent directory
identity and use descriptor-relative operations with no symlink following.
Recheck parent/file ownership, permissions, link count and identity before
acknowledging persistence. Preserve replacement directories and unrelated or
unsafe files. After an atomic journal rename, invalidate the verified CURRENT
journal inode under that same parent; a retained descriptor to the unlinked old
inode does not invalidate the new file. In-place and dual journals must retain
their validated file identities, and partial dual commits must fail closed.

Preserve permitted bounded retries for an ordinary connection failure inside an
actual opener invocation before any response is received, while retaining one
pending owner and every physical reservation/completion gap. `HTTPError` counts
as a received response. Do not relabel a partial body read, TLS, namespace,
storage or unassessed policy failure as a new ordinary connection retry. Keep
existing retry/redirect bounds and document deliberately tightened error cases;
a policy-only transaction is not an extra physical request.

Inspect challenge bodies before following any content redirect, including 3xx responses. Determine refusal from primary visible content; hidden attributes, `aria-hidden="true"`, inline display/visibility suppression, script/template content and unrelated footer/navigation/aside text must not alone trigger a hold. Preserve genuine visible refusals within an otherwise normal publisher DOM. Robots-only status handling starts at the literal `/robots.txt`; a later nonliteral path requires the exact [reviewed robots redirect chain](#reviewed-robots-redirect-chains), not a robots-purpose flag on arbitrary content. Reject unproved purpose before transport. Retain all other access and pacing protections above.

When hosted pacing restoration uses run history and owned artifacts, require the current run to be present and validate its workflow, source, head and attempt. Require explicit job identity fields to match the exact run/attempt/head, and order completed attempts by exact-attempt job completion times rather than mutable run `updated_at`. Restore the newest applicable attempt's exact owned state before publisher access; missing, expired, mismatched or incomplete state must fail closed without falling back to an older artifact or resetting restrictions. Any exceptional legacy migration still requires its separately scoped provenance and review.

Missing, empty, corrupt or unknown-schema state for an established source is
not a fresh allowance. Any exceptional first-state or legacy handoff for that
established source needs a scoped, independently reviewed
transition with exact provenance, preserving all known MAX restrictions and
explicit unknown history. Do not synthesize zero history, settled `False` or an
empty bootstrap merely because local state or the
newest owned artifact is absent.

### Fulbright Germany incident of 20–21 November 2026

Only for [data-pipeline issue 479](https://github.com/YouthOpps/data-pipeline/issues/479), a separately approved state-only job may attest continuity across the following consecutive scheduled attempts of `YouthOpps/data-pipeline` workflow `378390061` on `main` at `.github/workflows/fetch-de-fulbright-germany.yml`. The job must run on an isolated, reviewed GitHub Actions ref with no publisher access or publication credential.

| Production run / attempt | Terminal job | Required evidence |
|---|---|---|
| 44435787861 / 1 | 135264177722 | Immediate successful predecessor at `1dcca6beb3023cf918f50cb87f68f3522b9978b2`; sole unexpired archive `14489820002`, ZIP SHA-256 `d4d4c9280a122f4e33e0242cb40fa682d69d8f801de63cbdd6e9663eb35835c1` |
| 44652934438 / 1 | 136012035069 | Failed during GitHub workflow inventory before publisher access; zero artifacts |
| 44846595786 / 1 | 136667720087 | Same failure before publisher access; zero artifacts |

Both failures must match checkout `11fa75c3e745c5e0d8c12ee8a5c9f8371417d764`. Independently verify each exact job log, normal command, unique startup exception and skipped archive step against the immutable adapter and workflow. Reconcile complete workflow history, reruns and exact job completion chronology. Require exclusive paused production ownership and the above unique latest sequence before creating or accepting the attestation; any newer or active source attempt, missing evidence or conflicting ownership invalidates it.

Keep the authenticated predecessor archive and its original owner envelope byte-for-byte, including starts, MAX, backoff, holds, pending state and unknown legacy rate history. Store the new job's repository, workflow, ref, SHA, job, attempt and evidence of both gaps in separate provenance. Independently verify archive metadata, digest, original owner and the actual adapter decoder. Never assign the old bytes to a failed run. The normal newest-owner rule continues to govern all other histories.

The attestation alone grants no publication or publisher access. A separately reviewed source-specific consumer and one-shot native grant must bind the attestation, historical sequence and intended consumer revision and reject reuse or changed history before publisher access. Retain the actual resulting native state, including interrupted or failed access. Hand it back under a distinct reviewed production grant and verify the first normal publication and live index before closing the product issue. A failed handback keeps publisher access paused.

### Proven pre-transport interruption recovery

An independently reviewed, source-specific transition may recover an established
source after a lost journal only when complete exact-attempt evidence proves
that no publisher opener was invoked during every excluded attempt. Identify
the original code, workflow, run, attempt and job; verify complete logs and
artifact inventories. A logged request intention or completion alone is not
transport evidence. When such logging precedes a coordination gate, the exact
exception origin and complete reachable control flow must prove that the gate
failed before the opener. Any possible physical request, unknown exception
origin, incomplete log or contradictory evidence keeps the existing hold.

Restore the last authenticated source-owned state and retain all of its actual
publisher restrictions, policy observations, physical history, stronger gaps,
strikes, embargoes and unknown-history flags. Do not manufacture a terminal
journal for the failed attempt. Record that attempt permanently as an excluded
pre-transport interruption, including its evidence digests. Preserve its logged
reservation/completion bounds conservatively and enforce a new startup quiet
period. A local integrity failure or unassessed pending marker created solely
before transport latches the failed process closed; this reviewed transition
may release that process-local barrier in a new isolated process. It cannot
release a predecessor's unresolved physical request or publisher refusal.

A wall-clock read used only for local startup quiet or completion spacing is
not an unknown publisher Retry-After. Independently verify the exact code paths
that can alter constraints and preserve actual response-derived MAX values.
Never reinterpret a lost response or an ambiguous pending request through this
exception. Pin the finite excluded attempts and the genuine predecessor in
source code, reject extra attempts or mismatches, and verify the transition and
all rejection paths before any further publisher request. Normal independent
source acceptance and publication checks still apply.

When hosted research or QA relies on a production pause, verify the exact
workflow ID, path and disabled state before history restoration or state
initialization. Verify them again after startup quiet and immediately before
the first publisher request. Keep the required pause or exclusive ownership
throughout the run. A stubbed metadata callback does not verify real workflow
coordination.

Bind scoped REP decisions to their actual targets and physical policy-body
provenance through permitted origin aliases. An unavailable policy must not reuse
a previous response's digest or fabricate a global content refusal.

Scale policy-observation storage without introducing a new source-frontier,
page or target cap. Any compaction must preserve actual denials, holds, pacing,
embargo MAX values, pending state and unknown history with independently checked
coverage. A bounded prototype is not permission to discard restrictions or
truncate collection to fit its state limit; require a separate source-specific
compatibility and capacity assessment before rollout.

Maintenance evidence: [OeAD's reviewed conditional 429 guard](https://github.com/YouthOpps/data-pipeline/pull/276#pullrequestreview-5540049593),
[three protocol prototypes](https://github.com/YouthOpps/data-pipeline/issues/273)
and the [NASA pacing investigation](https://github.com/YouthOpps/data-pipeline/issues/269).
These references distinguish private fault controls and preaccess review from
actual legacy compatibility, complete native collection and production proof;
they do not certify future source execution or authorize a broad migration.

### Incremental refreshes

Reduce redundant retrieval only when publisher evidence proves that an incremental scan preserves the source's documented inventory and update coverage. This is a source-specific optimization, not permission to truncate pagination or weaken validation. Document the selected mode and evidence in the adapter README; retain complete collection when a safe incremental boundary cannot be established.

- Prefer a documented change feed, durable cursor or modified-since filter with deterministic ordering, stable native IDs and a tie-breaker for equal timestamps. A publication-date-only filter does not cover edits to older calls. Persist the last successfully committed publisher watermark, not collection wall time or the newest local record alone. Use an evidence-based overlap window and match overlap against the baseline by native ID to cover equal timestamps, late indexing and backdated additions. Continue rejecting duplicate/conflicting fresh IDs and case-insensitive final-ID collisions; do not silently select conflicting versions without verified publisher version semantics; never advance the watermark after partial retrieval or failure.
- Stop pagination early only with verified ordering/change semantics and a proven boundary. One known ID is insufficient: pinned/promoted posts, reordered pages, duplicate entries, edited/reopened calls and late/backdated additions can occur behind it. When these cases are not covered by a documented publisher guarantee or another verified change path, continue the complete scan. No arbitrary page cap or assumption that page 1 is newest-first.
- Treat fetched changes as a delta, not a replacement snapshot. Merge by stable ID into the last-good validated source dataset, preserve creation/first-seen timestamps, validate the complete resulting dataset and apply expired-record cleanup to old and new records together. Keep unchecked records' per-record check/seen timestamps truthful. Do not drop untouched records merely because they are absent from a delta; use verified removal events or complete reconciliation for publisher removals.
- Commit the complete data and metadata atomically within the existing source-scoped pair; store the successful watermark and reconciliation state in that metadata envelope. Add no checkpoint/cache/sidecar files or dependencies. With no usable checkpoint, a missing/invalid baseline, an expired cursor or an ordering/schema change, perform a permitted complete refresh or fail while preserving last-good data. Never reset retained access refusals, pacing or backoff to recover a cursor. An empty delta must fall back to complete retrieval under the existing nonempty collection gate; if that cannot succeed, preserve last-good data, watermark and success timestamp and report failure. Do not claim a successful refresh, advance a checkpoint or perform expiry-only publication from an empty or incompletely retrieved delta.
- Set and document a finite full-reconciliation interval appropriate to the publisher, even when incremental runs succeed, to detect changes or removals outside the delta window. Persist and enforce when reconciliation is due; do not postpone it on every incremental success. A seven-day interval can be a starting point only when source evidence supports it. Keep normal schedules, request spacing and stronger publisher limits explicit and independently adjustable; fewer scheduled runs do not repair an individual timeout.

Keep the sole native live test as a complete actual nonempty full-scan collection without publication; a cached merged snapshot or partial delta cannot substitute for that evidence. Use static traces or an in-memory harness outside the delivered adapter tree for incremental scenarios, without extra test/fixture files, mocked live retrieval or production execution. Incremental behavior is accepted only with evidence for first-run complete retrieval, new additions, equal timestamps, known/pinned records before unseen records, edits/reopening/late additions, duplicate/page movement, no-change results, expired old records, deletions/reconciliation, checkpoint loss and failure preservation. If safe update coverage cannot be demonstrated, document why full collection remains necessary rather than shipping an early-stop shortcut.

### Daily schedules and pagination spacing

Each source workflow has one daily cron at a distinct fixed UTC time, selected randomly within a staggered timetable. Inspect the source, website-data-sync and workspace-sync workflow schedules before choosing a free slot; preserve existing assignments unless the task changes them. Do not randomize the cron on every run or add long random sleeps. Retain merge/manual triggers, repository/main guards and publication serialization; one daily scheduled event is not a one-run-per-day cap. Do not reactivate disabled access holds except after the exact independently reviewed migration permitted by the access policy above; admitted execution must still enforce every retained applicable denial. GitHub may delay schedules, so distinct cron times alone do not guarantee non-overlap; retain the existing source publication queue.

Within a serialized collection, inventory pagination attempts wait at least
30 seconds after the preceding inventory page/physical attempt finishes before
the next inventory start. Cover the first-page entry, preloaded first pages,
taxonomy pages, AJAX continuations, sitemap partitions, retries and redirected
inventory hops. Keep this guard separate from the physical-request budget:
robots and detail requests do not inherit an inventory-only longer interval.
Sources without inventory pagination need no artificial page delay. Preserve
physical completion spacing, rolling limits, retry/redirect bounds, stronger
publisher limits, retained refusals and backoff. Coordinate overlapping tests
and production under the existing allowance; a process-local page guard alone
does not establish a shared page budget across machines.

Document the exact daily time and page-guard scope in each source README. Assess phase/collection/job limits and publication-token lifetime using complete relevant evidence before accepting slower paging; do not increase caps, clear backoff or weaken completeness to make validation pass. Native full-collection and consumer evidence requirements remain in force. Local timing probes prove only their observed request timing, not successful publisher collection or publication.

### Crawler identity

Every adapter and every agent-authored HTTP request to a source publisher must send exactly this header, across all providers and execution environments:

```http
User-Agent: YouthOppsBot/1.0 (+https://youthopps.org/bot/)
```

This covers source research, access diagnostics, collection, pagination, retries, redirects and live tests. Set and verify the final outbound header on every physical request, including requests created by transport wrappers or redirect/retry handlers; a local constant alone does not prove propagation. Keep the value local to each standalone adapter; do not introduce shared code or a framework. The public [bot information page](https://youthopps.org/bot/) describes this identity. This contract does not claim to configure platform tools or override vendor-managed browser/SDK identities; use an agent-controlled HTTP path when the header cannot be set and verified, or report that limitation. Preserve required authentication and proxy headers.

Evaluate robots rules for the `YouthOppsBot` product token and independently retain applicable legacy product-specific rules, persisted or documented protective refusals, and existing stricter fallback checks. A permission under the new or retained legacy product-specific rules must never override a refusal under the other; this does not require querying every historical identity's wildcard fallback when an explicit new product rule applies. Apply the most restrictive applicable crawl delay, request rate and other publisher limits together with the collection limits above. Preserve request history and backoff across retries, redirects and identity changes. Do not rotate identities, impersonate browsers, reset pacing state or otherwise use this identity change to evade robots restrictions, blocks or rate limits. Record source-specific access decisions in the adapter's own README.

## Publication

The production Action publishes only its source's `data-source/datas/<pretty-source-name>/{data,metadata}.json`. Use atomic, source-scoped, serialized or conflict-safe commits. Do not rewrite another source or create an aggregate `catalog.json`, `sources.json` or index.

For an explicitly scoped ID migration, legacy-ID acceptance may be an opt-in only when reading that source's existing published snapshot. Keep fresh collection and publication validation strict. Map legacy and new IDs to the same stable native identity, reject mixed-format and case-insensitive duplicates, and preserve creation/first-seen timestamps. Migrate data and metadata together only after a complete successful refresh and validation, retaining the expiry rules below. On failure, preserve the unchanged last-good data and success timestamp; do not normalize or rewrite legacy records as a failure side effect. Document the mapping and limited legacy-read opt-in in the source's own README; this exception does not relax website validation or authorize a repository-wide migration.

| Prior publication | Current outcome | Required effect |
|---|---|---|
| None | Valid nonempty collection successfully published | Atomically create data and metadata together; status `success` |
| None | Any failure | Create no folder, data or metadata; report sanitized failure in Action logs and issue evidence |
| Successful publication exists | New successful publication | Replace data with the validated, expiry-filtered dataset and update success metadata together; the dataset may be empty when every record from a valid nonempty collection has expired |
| Successful publication exists | Fetch/parse/validate/publish failure | Preserve last-good data and success timestamp; record failure metadata when possible |

### Expired-record cleanup — mandatory development and delivery gate

After successfully fetching and validating new records, every new or updated adapter must remove previously published records whose application deadline has passed from its own source's next published dataset. Publish the refreshed data and success metadata atomically; cleanup must not be a separate destructive write before successful publication. Filtering only the newly fetched records is insufficient if expired old records remain in the published dataset.

Determine expiry from supported, validated deadline fields and the publisher's documented timezone/date semantics. A date-only deadline remains open through the end of that date in the applicable timezone. Do not infer expiry from record age, absence from the latest response, or missing/ambiguous deadlines. Preserve the last-good dataset on fetch, parse, validation or publication failure, and never delete another source's records. Cleanup does not relax the valid nonempty collection requirement above. Validate the complete nonempty raw collection before filtering. If all validated collected records have expired, atomically publish an empty dataset and success metadata so old expired records cannot persist indefinitely. Distinguish this valid filtered-empty result from empty retrieval or invalid/incomplete collection, which remains a failure preserving last-good data. Published-snapshot validation must accept this empty dataset on subsequent runs; raw collection validation must still require nonempty complete records.

Delivery requires independent evidence that the successful refresh removes expired old records, retains eligible current records, and preserves last-good data on failure. Document source-specific expiry rules and cleanup behavior in the adapter's README. Static publication review verifies this behavior without production execution; the sole live collection test remains non-publishing.

Metadata contains source identity/attribution, `status` (`success` or `fail`), concise `message`, UTC ISO-8601 `last_attempt_at` and `last_success_at`, and a sanitized actionable `error` plus failure stage when known. Advance `last_success_at` only when valid nonempty retrieval is successfully published. Failure reporting must not erase prior source information or claim durable status was saved if metadata publication failed.

After first success, source metadata is the sole durable run-status record. Before first success, blocked or unsolvable sources have no published folder. Production publication begins after maintainer merge. Tests never publish or receive publication credentials; a collection test and static code review do not prove production publication.
