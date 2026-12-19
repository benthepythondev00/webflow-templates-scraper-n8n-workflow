# Launch week: Webflow Template Price and New Listing Watch (github)

Date: 2026-12-19

## Day 1

- Engine job publishes `benthepythondev00/webflow-templates-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml`, runner, snapshot and examples, and records the verified route through the job callback.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `webflow`, `webflow-templates`, `apify`, `github-actions`, `workflow-automation`, `slack` and `google-sheets`.
- Engine job records the live asset URL through the Income Engine callback with `example_verified: true` after the raw read-back passes.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `webflow-templates-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community thread where someone asks about monitoring Webflow templates or tracking template marketplace prices, disclosing authorship and linking the repository. No unsolicited posts, no fake reviews and no n8n template submission, since Ben skipped n8n template submissions on 2026-10-06.
- Engine job watches Apify Actor runs for `webflow-templates-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count and user count for `webflow-templates-scraper` with the day 1 baseline (131 total runs before this job's live runs, 2 total users, 0 monthly users, 2 successful runs in the last 30 days, 0 failures, 0 reviews on 2026-12-19; 134 total runs after the job's three live probe runs) to check for referral runs.
- Engine job refreshes `data/actor.json` if Apify pricing, metadata or the input schema drifts.
- Engine job answers any GitHub issue about setup and fixes the workflow JSON, runner or CSV output if a real import error is reported.

## Measure

- GitHub repository views: at least 50 by day 7
- GitHub clones and release downloads: at least 10 by day 7
- New Apify runs for `webflow-templates-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
