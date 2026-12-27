---
name: adapter
description: Plan, implement or review YouthOpps source collection and publication in data-pipeline.
---

# YouthOpps source adapters

Follow the [workspace rules](../../AGENTS.md) and [workflow](../../docs/WORKFLOW.md). Read the [collection contract](references/contract.md) when working on a source. For implementation, see [development](references/development.md).

## Source strategy and ownership

Assign one integration engineer to each source and a different reviewer to evaluate its work. Keep each agent's assignment tied to the source slug and the ordered tracking issue. Independent sessions may compare existing evidence in parallel without changing the checkout or contacting publishers. Serialize implementation and live collection work across assignments. Use the same workspace rules and this skill in every session.

Start with the [official route selection order](references/contract.md#3-pacing-and-collection). Prefer an official API or feed. Reserve HTML extraction for gaps that structured data cannot cover. Follow the [host and production checks](references/development.md) before reporting a source as operational.

Use independent agent review under the workspace workflow. Do not add a separate human checkpoint. Keep the collector small. Every guard should protect access, timing, actual coverage, record accuracy or publication. Remove obsolete run inventories, page fingerprints and hard-coded expectations about counts, wording and past editions. Retain the data needed to respect current publisher rules and preserve identities.

## Architecture

Work on one source at a time in the registered `data-pipeline` submodule. Keep one stable lowercase, hyphenated source slug for its directory, workflow and published data. A source has one production Action in `.github/workflows/fetch-<slug>.yml`. Preserve its daily UTC slot, manual dispatch, owner and main-branch guards, and scoped push trigger for its own folder and workflow. Serialize runs for the same publisher. Changes to shared code must not trigger a mass refresh.

For migrated sources, `adapters/<slug>/main.py` runs the following four steps in order and reports the result.

| Step | Responsibility | File |
|---|---|---|
| 1 | Check HTTP access using the robots response | `common/http_access.py` |
| 2 | Evaluate robots rules for each intended target | `common/robots.py` |
| 3 | Pace requests and collect every relevant page | `common/rate_limit.py` and `adapters/<slug>/get_data.py` |
| 4 | Format the records and publish the source pair | `adapters/<slug>/publish.py` and `common/data_source.py` |

Share only operations genuinely common across sources. Keep endpoints, pagination, selectors, field mapping and date interpretation beside the source. Keep a single public `get_data()` entry for collection. Document the chosen route and schedule in the source README. Prefer the standard library and free, public methods. Avoid paid services, generic plugin systems, registries, dispatcher workflows and dependencies on another source folder.

Existing `adapter.py` implementations and their commands continue to run until each source migrates. Replace the old entry point and workflow command together. Retire obsolete test scripts, fixtures and test artifacts. Do not introduce separate adapter tests, QA workflows, temporary QA branches or archived test results. Independent code review precedes merge. Use the [real production result](references/contract.md#production-evidence) to confirm the refresh.

These instructions do not authorize a publisher request, publication or merge on their own.
