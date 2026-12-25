# Source migration

Use the [collection contract](contract.md) and [workspace workflow](../../../docs/WORKFLOW.md).

1. Identify the source's current production workflow, public listing, field mapping, IDs and deadline semantics. Check whether a structured endpoint includes older open opportunities and edits. Use existing evidence where available. Any authorized live publisher access runs only on GitHub Actions.
2. Select the least expensive complete public route. Record it in the source README with pagination, relevant exclusions, timezone, metadata and schedule. A source with a short RSS window needs an archive route to cover older opportunities.
3. Implement the [four steps](../SKILL.md#architecture) for this source. Use the current data-source format and retain stable IDs. Keep the existing action name, daily schedule and publisher concurrency group. Run the new main entry point from the repository root with imports that resolve there. Keep publication credentials off publisher requests.
4. Have an independent reviewer trace the route, page traversal, deadline handling, pacing and publication changes. Fix confirmed defects before handoff. No separate adapter test run or test artifact is required.
5. After authorized merge, record the [production outcome](contract.md#production-evidence). Resolve a failed update or record the explicit publisher block with evidence before moving to the next source. Leave unrelated sources running on their existing paths.

Remove retired code and obsolete review instructions within the migrated source. Leave unrelated submodules and workspace pins unchanged.
