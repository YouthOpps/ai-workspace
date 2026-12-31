# Source migration

Use the [collection contract](contract.md) and [workspace workflow](../../../docs/WORKFLOW.md).

1. Inspect the existing implementation, failure history, ordinary Action, current published records and website input. Identify stable IDs, creation and first-seen timestamps, deadline semantics and any active publisher restrictions. Use existing evidence for initial research.
2. Compare the [official routes](contract.md#3-pacing-and-collection) before editing. Document the selected route, alternatives and evidence of coverage in the source README with pagination, relevant exclusions, timezone, metadata and schedule. Explain why any HTML is needed. A short feed needs an archive route to cover older opportunities.
3. Implement the [four steps](../SKILL.md#architecture) for this source. Use the current data-source format and retain stable IDs. Keep the existing action name, daily schedule and publisher concurrency group. Run the new main entry point from the repository root with imports that resolve there. Keep publication credentials off publisher requests.
4. Inspect the entry point. Exercise actual production collection, formatting and merge logic offline with bounded in-memory inputs. Isolate publication and network access. Use no write credentials, separate test scripts, fixtures or saved results.
5. Check pagination and safe stopping, isolated failures, refusals, cumulative worker time, cooperative handoff and recovery. Verify that stronger waits survive and publication has time to finish. Honor shared restrictions across scheduled runs and sibling sources.
6. Check zero progress and partial merges, counts, diagnostics, timestamp continuity, extensions, closures, reopening, unknown dates, local expiry and the new-entry cutoff. Report gaps and repeat affected checks after corrections. Obtain independent review of the exact change before commit and PR handoff.
7. After authorized merge, use the existing production Action. Check for an automatic run before dispatching. Record the [production outcome](contract.md#production-evidence), verify the resulting data revision and compare it with the deployed site after sync. Report scheduling separately from collection success. Reopen failed changes and document unresolved sources with their evidence and recovery conditions. Leave unrelated workflows untouched.

Remove retired code and obsolete review instructions within the migrated source. Leave unrelated submodules and workspace pins unchanged.
