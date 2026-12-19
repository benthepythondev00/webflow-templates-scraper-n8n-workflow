# Webflow Template Price and New Listing Watch: n8n Workflow and GitHub Action

An importable **n8n workflow** and matching **GitHub Action** that run the [Webflow Templates Scraper](https://apify.com/benthepythondev/webflow-templates-scraper) Apify Actor on a schedule, compare each run with the previous snapshot, and report only the templates that are new, changed price or disappeared. It sends a plain-text digest to Slack and appends the same change rows to Google Sheets. It is built for Webflow template designers and studios tracking competitor prices, agency buyers watching new template releases, and n8n users who want a Webflow marketplace watch without writing their own crawler.

The workflow calls the Apify Actor with one API token. It needs no Webflow login, no cookie, no Webflow API key, no LLM key and no database. If nothing changed between two runs, the Code node returns no items and the Slack and Google Sheets nodes are skipped.

## What is in this repository

- `workflows/webflow-template-monitor.json`: importable n8n workflow with five sticky notes, a Set node for every watch setting, an HTTP Request to the Actor run-sync endpoint, a Code node that normalizes rows, extracts the listing price, designer and publish date, filters locally, diffs the snapshot in `webflowTemplatesSeen` static data, builds a digest, a Slack HTTP node, a Split Out node and a Google Sheets append node.
- `action.yml` and `scripts/run_webflow_watch.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, apply the same filters and snapshot diff, and write change JSON, change CSV and a digest. The snapshot lives in a JSON state file for scheduled Actions.
- `examples/raw-run.json`: five raw rows returned by the Actor on 19 December 2026 for `https://webflow.com/templates` with `maxResults` 5.
- `examples/real-run.json`: the five normalized change rows built from that run.
- `examples/input-real-run.json`: the Actor input used for that run.
- `data/actor.json`: snapshot of the public Apify Store metadata, active pricing events and input schema, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the mock Apify endpoint, the committed real-run fixtures and the docs.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header is `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/webflow-template-monitor.json`.
3. Open **Set watch settings** and edit the values. The defaults watch `https://webflow.com/templates`, request up to 10 rows, keep every price and leave the Slack webhook placeholder.
4. Select your Header Auth credential on **Run Webflow Templates Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Create a tab named `Webflow Template Changes` or change the tab name on the node. Disable either destination if you only need one.
6. Click **Execute workflow** once to confirm rows and the digest, then activate the **Daily schedule** (08:00).

On the first run every returned template is reported as new. On later runs only changes are returned. If the Actor returns no rows or the `no_results` marker, the Code node returns no items and keeps the previous snapshot.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `searchUrls` | `https://webflow.com/templates` | One Webflow template list, category or search URL per line or comma-separated, up to 10 URLs. Use the URL you would open in a browser, for example `https://webflow.com/templates/category/portfolio`. |
| `maxResults` | `10` | Maximum rows the Actor returns per URL, 1 to 1000. This is the per-run billing cap and the capped-run threshold for removal alerts. |
| `includeKeywords` | empty | Comma-separated keywords; a template is kept when any appears in its name, designer, URL or description. Up to 20 entries. |
| `excludeKeywords` | empty | Comma-separated keywords; any match drops the template. Up to 20 entries. |
| `pricing` | `all` | `all`, `free` or `paid`. `paid` requires a parsed price above 0; `free` requires a parsed price of 0. |
| `minPrice` | `0` | Minimum parsed price in USD. `0` means no lower bound. |
| `maxPrice` | `0` | Maximum parsed price in USD. `0` means no upper bound. |
| `retentionDays` | `30` | Days an unseen template stays in the snapshot before it may alert again. `0` keeps entries indefinitely. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The Actor input schema accepts only `searchUrls` and `maxResults`. The workflow sends those two fields to the Actor; keyword and price filters run in the Code node after the Actor saves rows. Because the Actor bills per saved result, a filtered-out row still costs its `$0.002` Free-plan result fee unless you narrow `searchUrls` or lower `maxResults`.

## Output fields

Each change becomes one flat row for Slack, Google Sheets, JSON and CSV.

| Field | Example from `examples/real-run.json` |
|---|---|
| `change_type` | `new`, `price_changed` or `removed` |
| `template_key` | `halvie-website-template` |
| `name` | `Halvie` |
| `url` | `https://webflow.com/templates/html/halvie-website-template` |
| `price_usd` | `169` |
| `previous_price_usd` | `null`, or the prior price on `price_changed` |
| `price_change_pct` | `null`, or `-11.83` on a price change from 169 to 149 |
| `is_free` | `false`, or `true` when the parsed price is 0 |
| `designer` | `Serevine Studio` |
| `published_date` | `2026-11-29` |
| `description` | the listing text returned by the Actor |
| `input_url` | `https://webflow.com/templates` |
| `source_url` | `https://webflow.com/templates` |
| `first_seen` | `2026-12-19T09:23:00Z` |
| `last_seen` | `2026-12-19T09:23:00Z` |

## Price parsing and snapshot diff

The Actor returns rows with `title`, `url`, `description`, `input_url` and `source_url`. On 19 December 2026, paid template rows used the title `View details` and carried the template name, price, designer and publish date inside `description`, for example `View detailsHalvie$169 USDSerevine StudioNovember 29, 202616918.07`. Free template rows looked like `Portfolio Starter` with `FreeEcommerce functionality built in.` in the description.

The Code node and Python runner:

- derive `template_key` from the `/templates/html/` URL slug, so duplicate rows for the same template collapse to one entry;
- replace the `View details` title with the template name from the description, or a readable name from the URL slug when the description has no name;
- parse `$169 USD` into `price_usd`; detect `FreeEcommerce` or a `Free` word as `0`; leave `price_usd` empty when the listing text has no price;
- parse the designer text between `USD` and the date when both are present, and parse `November 29, 2026` into `2026-11-29`.

The parsed fields are only as reliable as the listing text on the page that day. The Actor does not return separate category, CMS, Ecommerce, image, preview URL or designer profile fields, so this workflow does not claim them. If a listing changes its text layout, `price_usd` may become empty; the README FAQ and `data/actor.json` record the observed shape.

The snapshot stores each template key with its name, URL, price, free flag, designer, publish date and first/last seen timestamps in n8n workflow static data (`webflowTemplatesSeen`) or in `state_path` for the GitHub Action. A run reports:

- `new` when the template key was not in the snapshot;
- `price_changed` when `price_usd` or `is_free` differs from the snapshot, with `previous_price_usd` and `price_change_pct`;
- `removed` when the template was in the snapshot and is missing from a complete run.

A run is complete only when every configured `searchUrls` entry returned at least one row and fewer than `maxResults` rows. A capped run (`rows == maxResults`) or an empty run never reports removals. Only templates that pass the filters enter the snapshot, and entries unseen for `retentionDays` are pruned.

## GitHub Action

```yaml
name: Webflow template watch
on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  watch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/cache@v4
        with:
          path: webflow-templates-state.json
          key: webflow-templates-state
      - uses: benthepythondev00/webflow-templates-scraper-n8n-workflow@v1.0.0
        id: watch
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          search_urls: https://webflow.com/templates
          max_results: "10"
          pricing: all
          retention_days: "30"
      - run: echo "${{ steps.watch.outputs.digest }}"
```

The Action exposes `count`, `new_count`, `price_changed_count`, `removed_count`, `digest`, `output_path`, `csv_path` and `state_path` outputs. It accepts `apify_token`, `search_urls`, `max_results`, `include_keywords`, `exclude_keywords`, `pricing`, `min_price`, `max_price`, `retention_days`, `state_file`, `output_path`, `csv_path` and `digest_path` inputs.

The runner works on its own:

```bash
APIFY_TOKEN=your_token python3 scripts/run_webflow_watch.py \
  --search-urls https://webflow.com/templates --max-results 10 \
  --output webflow-template-changes.json --csv-output webflow-template-changes.csv \
  --digest-output webflow-template-digest.txt
```

Use `--dry-run` to print the Actor input, settings and watch key without a request. Use `--probe` to add the `X-IE-Probe: 1` header on a live QA call. The runner exits 0 on an empty result and writes empty JSON and header-only CSV files.

## Cost and data source

The Actor uses Apify pay-per-event pricing. On 19 December 2026 the Free plan charged `$0.00005` per run start and `$0.002` per saved result (`$2.00` per 1,000 results). Bronze charged `$0.0018` per result (`$1.80` per 1,000), Silver `$0.0017` (`$1.70` per 1,000) and Gold `$0.0016` (`$1.60` per 1,000); the Apify Store page listed from `$1.60` per 1,000 results on that date. Check the [Actor page](https://apify.com/benthepythondev/webflow-templates-scraper) for current rates.

Dated examples on the Free plan: 5 saved results cost about `$0.01005`, 10 saved results about `$0.02005`, and a daily run with `maxResults` 10 costs about `$0.60` for 30 days before any results are filtered out. Local keyword, price and snapshot checks run after the Actor saves rows, so they do not reduce the per-result bill. Lower `maxResults` or watch one category URL to control cost.

The Actor reads public Webflow template marketplace pages at `webflow.com/templates` and saves the listing text. The workflow calls the Actor, not Webflow directly. The repository is not affiliated with or endorsed by Webflow or Apify.

## Data source terms and limits

Webflow's **Acceptable Use Policy** at https://webflow.com/legal/aup (read 19 December 2026) says under "Unauthorized Automated Access": "Do not use any automated or manual process, including 'deep-linking,' 'page-scraping,' robots, spiders, or similar tools, to access, copy, monitor, or obtain materials from the Platform or Webflow IP outside of what is intentionally made available."

Webflow's **Terms of Service** at https://webflow.com/legal/terms (effective and last modified 15 November 2023, read 19 December 2026) say that except as expressly provided, no part of the Platform or Webflow IP may be copied, reproduced, sold, republished, transmitted, displayed, reposted or otherwise distributed for public or commercial purposes, and that users may not sublicense or resell access to the Platform without prior written consent.

Webflow's `robots.txt` at https://webflow.com/robots.txt (read 19 December 2026) disallows `/admin/`, `/template/`, `/design/`, `/dashboard/`, `/api/`, `/login` and `/forgot`, and does not disallow `/templates/`; it also states `Content-Signal: ai-train=yes, search=yes, ai-input=yes`.

The **Template Licenses** page at https://webflow.com/templates/template-licenses (read 19 December 2026) says purchased templates carry a Single-Use License and free templates a Free Template License, and that template content cannot be resold or redistributed as a template or extracted as a component for resale.

This repository packages an automation workflow for an existing Apify Actor. It does not grant any right to scrape Webflow or to republish Webflow template content. Whether your use is permitted depends on Webflow's terms and your own legal review; the workflow and README make no claim of Webflow approval or partnership. Keep the Actor's output to the fields you need, do not republish template designs or assets, and keep `maxResults` small.

## How it compares

Prices, users and run counts checked 19 December 2026 on the Apify Store and n8n template library.

| Alternative | Price | What it does | What this bundle adds |
|---|---|---|---|
| [b2b_lead_generation Webflow Templates Scraper](https://apify.com/b2b_lead_generation/webflow-templates-scraper) | From `$2.99` per 1,000 results; 3 total users, 2 monthly, 15 successful runs in the last 30 days; no ratings | Returns structured template rows with price, creator name and profile, capture dates and category groups; no n8n workflow, GitHub Action, snapshot diff, Slack digest or Google Sheets rows | Adds the automation layer: scheduled n8n workflow and composite Action, change detection, Slack digest and Google Sheets append; this bundle's Actor costs `$2.00` per 1,000 results on Free; README states b2b's richer fields as its advantage |
| [coolinbex Webflow Template Scraper](https://apify.com/coolinbex/webflow-template-scraper) | From `$8.00` per 1,000 results (`$0.008` per result plus `$0.00005` start); 2 total users, 1 monthly, 29 successful runs in the last 30 days; no ratings | Scrapes search terms, marketplace, category or template URLs and structured fields including styles, features, images and preview links; no n8n workflow, GitHub Action, snapshot diff, Slack or Sheets delivery | Same task with a workflow, Action, stateful change alerts and CSV/JSON/digest output; README states coolinbex's richer feature, style and image metadata as its advantage |
| [parsebird Framer Templates Scraper](https://apify.com/parsebird/framer-templates-scraper) | From `$3.00` per 1,000 template listed (`$0.005` per listing on Free, plus a separate detail-page event); 29 total users, 1 monthly, 291 total runs; 5.0/5 from 1 review | Scrapes the Framer Marketplace with categories, pricing filter, search, detail pages and creator email; no n8n workflow, GitHub Action, snapshot diff, Slack or Sheets | Covers Webflow rather than Framer and ships the monitoring layer; README states parsebird's 29 users and richer Framer detail fields as its advantage |
| [n8n template 9191](https://n8n.io/workflows/9191/) | Free n8n template, 1,212 views | Generates SEO blog posts from a keyword list and publishes them to Webflow | Not a template marketplace scraper; this bundle watches Webflow template prices and new listings, with no LLM or Webflow API key |
| [n8n template 5067](https://n8n.io/workflows/5067/) | Free n8n template, 292 views | Generic website monitoring with scheduled checks and email alerts | Monitors Webflow template listings through the Apify Actor with price parsing, snapshot diff, Slack digest and Sheets rows instead of raw page checks |

## FAQ

**Is there an n8n workflow that monitors Webflow template prices and new listings?** Yes. `workflows/webflow-template-monitor.json` runs the Webflow Templates Scraper Actor daily, compares the result with the previous snapshot, and reports new templates, price changes and removed templates to Slack and Google Sheets.

**How do I track new Webflow templates without writing a scraper?** Import the workflow, add an Apify API token in a Header Auth credential, set `searchUrls` to the template list or category URL you follow, and activate the schedule. The Actor reads the public listing pages and the Code node handles the rest.

**How much does the Webflow Templates Scraper Apify Actor cost per run?** On 19 December 2026 the Apify Free plan charged `$0.00005` per run start plus `$0.002` per saved result, so 10 saved results cost about `$0.02005`. Higher plans listed `$1.60` to `$1.80` per 1,000 results. Check the Actor page for current pricing.

**Does the Webflow Templates Scraper need a Webflow login or API key?** No Webflow login or API key. The workflow needs one Apify API token in a Header Auth credential.

**Can I run a Webflow template monitor from GitHub Actions without n8n?** Yes. `action.yml` and `scripts/run_webflow_watch.py` run the same Actor, filters and snapshot diff, then write change JSON, change CSV and a digest. Cache the state file between runs to keep change detection.

**What happens when a template is missing because the run hit `maxResults`?** No removal is reported. A removal requires a complete run where every configured URL returned at least one row and fewer than `maxResults` rows.

**Does the Actor return prices and designers as separate fields?** Not always. On 19 December 2026 paid rows carried the template name, price, designer and date inside the `description` text. The workflow parses them when the pattern is present and leaves `price_usd` empty when no price is visible. It does not return categories, CMS flags, images or preview URLs.

**Is scraping Webflow templates allowed?** Webflow's Acceptable Use Policy prohibits page-scraping and similar automated processes outside what is intentionally made available, and its Terms of Service restrict copying and redistributing Webflow IP. Review those terms and your own use case before running the workflow. This project is not affiliated with or endorsed by Webflow or Apify.

## License

MIT. See `LICENSE`.
