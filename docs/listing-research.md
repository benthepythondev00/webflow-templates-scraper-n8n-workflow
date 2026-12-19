# Listing research: Webflow Template Price and New Listing Watch (github)

Date: 2026-12-19
Store: github

## Search terms

- Apify Store `webflow templates scraper`: rank before: #5 of 100 returned (Apify Store API 2026-12-19)
- Apify Store `webflow template scraper`: rank before: #8 of 100 returned (2026-12-19)
- Apify Store `webflow templates`: rank before: #10 of 100 returned (2026-12-19)
- Apify Store `website templates scraper`: rank before: #40 of 100 returned (2026-12-19)
- Apify Store `template scraper`: rank before: #60 of 100 returned (2026-12-19)
- Apify Store `webflow scraper` and `webflow marketplace`: rank before: not found of 100 returned (2026-12-19)
- GitHub repository search `webflow n8n`: target not found of 1,475 repositories before publish (2026-12-19; target repository answered 404)
- GitHub repository search `webflow templates scraper`: target not found of 724 repositories (2026-12-19)
- GitHub repository search `webflow template monitor`: target not found of 1,713 repositories (2026-12-19)
- GitHub repository search `apify n8n workflow`: target not found of 6,520 repositories (2026-12-19)
- Target repository name `benthepythondev00/webflow-templates-scraper-n8n-workflow` was free on 2026-12-19 (`gh api repos/benthepythondev00/webflow-templates-scraper-n8n-workflow` answered 404)

## Rivals

- [b2b_lead_generation/webflow-templates-scraper](https://apify.com/b2b_lead_generation/webflow-templates-scraper): "Webflow Templates Scraper"; from `$2.99` per 1,000 results (`$0.00599` per result on Free); 3 total users, 2 monthly users, 15 successful runs in the last 30 days, no ratings; leads with structured template rows including price, creator name and profile, capture dates and category groups; no n8n workflow, GitHub Action, snapshot diff, Slack digest or Google Sheets rows.
- [coolinbex/webflow-template-scraper](https://apify.com/coolinbex/webflow-template-scraper): "Webflow Template Scraper"; from `$8.00` per 1,000 results (`$0.008` per result plus `$0.00005` start on Free); 2 total users, 1 monthly user, 29 successful runs in the last 30 days, no ratings; leads with search terms, marketplace, category or template URLs and styles, features, images and preview links; no n8n workflow, GitHub Action, snapshot diff, Slack or Sheets delivery.
- [parsebird/framer-templates-scraper](https://apify.com/parsebird/framer-templates-scraper): "Framer Templates Scraper - Extract Marketplace Data"; from `$3.00` per 1,000 template listed (`$0.005` per listing on Free plus a separate detail event); 29 total users, 1 monthly user, 291 total runs, 5.0/5 from 1 review; leads with Framer Marketplace categories, pricing filter, search, detail pages and creator email; no n8n workflow, GitHub Action, snapshot diff, Slack or Sheets delivery.
- [n8n template 9191](https://n8n.io/workflows/9191/): "Generate SEO blog posts from a keyword list and publish to Webflow"; free n8n template, 1,212 views; leads with OpenAI blog generation and Webflow publishing, not template marketplace monitoring.
- [n8n template 5067](https://n8n.io/workflows/5067/): "Website Monitoring, Scheduling, and Email Alerts Template"; free n8n template, 292 views; leads with generic website change checks and email alerts, not Webflow template prices or snapshots.
- [n8n template search for webflow](https://api.n8n.io/api/templates/search?search=webflow): 23 workflows on 2026-12-19; the top results cover Webflow forms, CMS, Pipedrive and blog publishing, and none monitors the Webflow template marketplace.

## Applied

- Title: `Webflow Template Price and New Listing Watch: n8n Workflow and GitHub Action`
- Repository: `benthepythondev00/webflow-templates-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/webflow-templates-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Webflow Templates Scraper Apify Actor on a schedule, parse the listing price, designer and publish date, keep a 30-day snapshot, and report only new, repriced or removed templates to Slack and Google Sheets.
- Description: Leads with the concrete output (change rows with `new`, `price_changed` and `removed`, previous price and percentage, digest and Sheets rows), both delivery paths (n8n and GitHub Action), dated Apify cost facts, Webflow terms and limits, and FAQ answers in plain sentences.
- Why: The three Webflow template Actors return structured rows, but none ships an n8n workflow, composite GitHub Action, snapshot diff, Slack digest or Google Sheets append. The 23 n8n Webflow templates cover forms, CMS and blog publishing, not template marketplace monitoring. The target repository and release tag were free on 2026-12-19. The package is an automation layer on the existing Actor, not a new scraper; its README states plainly where b2b_lead_generation, coolinbex and parsebird return richer fields.

## Feature baseline

- Structured template rows: baseline (3 of 6 rivals: b2b_lead_generation, coolinbex and parsebird return structured template rows; the two n8n templates do not); ours: partial (price, designer and publish date parsed from the Actor description when present; category, CMS, feature, image and preview fields missing), tested by `test_runner_parse_and_normalization`, `test_committed_real_run_and_snapshot`
- Keyword, category URL and price filters: baseline (3 of 6 rivals: b2b category, coolinbex search terms and price range, parsebird category and pricing); ours: yes (any Webflow template list or category URL, plus local include, exclude, pricing and price-range filters), tested by `test_runner_filters`, `test_http_body_expression`, `test_code_node_harness`
- Scheduled runs: baseline (6 of 6 rivals can be scheduled on Apify or ship an n8n workflow trigger); ours: yes (n8n daily schedule and GitHub Action cron example), tested by `test_workflow_shape`, `test_action_yaml_matches_runner`
- JSON and CSV export: baseline (3 of 6 rivals: the three Apify Actors export Apify dataset formats); ours: yes (change JSON, change CSV and digest files plus Google Sheets rows), tested by `test_cli_against_mock_apify_endpoint`, `test_cli_dry_run`
- One-token setup without a Webflow login: baseline (3 of 6 rivals: the three Apify Actors run on an Apify token); ours: yes (one Apify token in a Header Auth credential, no Webflow login or API key), tested by `test_notes_and_no_embedded_credentials`, `test_http_node_maps_inputs_to_actor`
- Category, CMS, style, feature, image, preview and creator-email fields: baseline (3 of 6 rivals: b2b_lead_generation, coolinbex and parsebird return richer metadata); ours: missing (the underlying Actor does not return these fields; README states the gap)
- Snapshot change detection for new, price_changed and removed templates with capped-run removal protection: differentiator (0 of 6 rivals); ours: yes, tested by `test_runner_detect_changes`, `test_is_complete`, `test_code_node_harness`, `test_cli_against_mock_apify_endpoint`
- Slack digest plus Google Sheets append in one package: differentiator (0 of 6 rivals); ours: yes, tested by `test_workflow_shape`, `test_notes_and_no_embedded_credentials`
- Composite GitHub Action with JSON, CSV, digest and JSON state file: differentiator (0 of 6 rivals); ours: yes, tested by `test_action_yaml_matches_runner`, `test_cli_against_mock_apify_endpoint`
- Price, designer and publish date parsing from listing description text: differentiator (0 of 6 rivals parse this Actor's description text); ours: yes, tested by `test_runner_parse_and_normalization`, `test_code_node_harness`

## AI search (GEO/AEO)

- "Is there an n8n workflow that monitors Webflow template prices and new listings?": answered by the README title, intro and FAQ "Is there an n8n workflow that monitors Webflow template prices and new listings?"
- "How do I track new Webflow templates without writing a scraper?": answered by the README "Quick start in n8n" and FAQ of the same name, plus the repository quick-start steps and sticky note "Configure your watch"
- "How much does the Webflow Templates Scraper Apify Actor cost per run?": answered by the README "Cost and data source" and FAQ with dated Free, Bronze, Silver and Gold rates and the Actor page link
- "Does the Webflow Templates Scraper need a Webflow login or API key?": answered by the README intro, "Quick start in n8n" and FAQ
- "Can I run a Webflow template monitor from GitHub Actions without n8n?": answered by the README "GitHub Action" section, `action.yml` and FAQ
- "Does the Actor return prices and designers as separate fields?": answered by the README "Price parsing and snapshot diff" and FAQ, which state what is parsed and what is missing
- "Is scraping Webflow templates allowed?": answered by the README "Data source terms and limits" and FAQ with exact Acceptable Use Policy and Terms of Service quotes and source links

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
