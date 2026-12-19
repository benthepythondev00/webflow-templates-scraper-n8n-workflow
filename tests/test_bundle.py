#!/usr/bin/env python3
"""Offline tests for the Webflow Template Watch n8n workflow, GitHub Action runner and bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "webflow-template-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/webflow-templates-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_webflow_watch.py"
RAW_ROWS = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
REAL_ROWS = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
DEFAULT_WATCH_KEY = "urls:https://webflow.com/templates|limit:10|pricing:all|min:0|max:0|days:30|kw:|ex:"
PROHIBITED = (
    "github.io",
    "stripe.com",
    "gumroad.com",
    "rapidapi.com",
    "api.market",
    "mcpize",
    "paypal.com",
    "lemonsqueezy",
    "apify_api_",
)


def load_runner():
    spec = importlib.util.spec_from_file_location("run_webflow_watch", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def parse(rows, fetched_at="2026-12-19T08:00:00Z", settings=None):
    runner = load_runner()
    templates = runner.parse_templates(rows, fetched_at)
    if settings is None:
        return templates
    return [row for row in templates if runner.matches_filters(row, settings)]


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Watch Webflow template price changes and new listings with Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "webflow-template-monitor-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run Webflow Templates Scraper",
            "Compare template snapshot",
            "Send Slack digest",
            "Split change rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Run Webflow Templates Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Webflow Templates Scraper"]["main"][0][0]["node"],
            "Compare template snapshot",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Compare template snapshot"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split change rows"])
        self.assertEqual(
            self.workflow["connections"]["Split change rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 5)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("webflowTemplatesSeen", all_text)
        self.assertIn("price_changed", all_text)
        self.assertIn("maxResults", all_text)
        self.assertIn("Webflow", all_text)
        self.assertIn("Acceptable Use Policy", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_defaults(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "searchUrls": ("string", "https://webflow.com/templates"),
            "maxResults": ("number", 10),
            "includeKeywords": ("string", ""),
            "excludeKeywords": ("string", ""),
            "pricing": ("string", "all"),
            "minPrice": ("number", 0),
            "maxPrice": ("number", 0),
            "retentionDays": ("number", 30),
        }
        for name, (value_type, value) in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
            self.assertEqual(assignments[name]["value"], value)
        self.assertIn("REPLACE/WITH/YOUR/WEBHOOK", assignments["slackWebhookUrl"]["value"])

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Webflow Templates Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~webflow-templates-scraper/run-sync-get-dataset-items?timeout=300&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        self.assertIn("$json", body)
        self.assertIn("searchUrls", body)
        self.assertIn("maxResults", body)
        self.assertIn("https://webflow.com/templates", body)

    def test_http_body_expression(self):
        body = self.nodes["Run Webflow Templates Scraper"]["parameters"]["body"]
        expression = body[body.index("={{") + 3 : body.rindex("}}")].strip()
        cases = [
            (
                {"searchUrls": "https://webflow.com/templates"},
                {"searchUrls": ["https://webflow.com/templates"], "maxResults": 10},
            ),
            (
                {
                    "searchUrls": "  https://webflow.com/templates\n"
                    "https://webflow.com/templates/category/portfolio,"
                    " https://webflow.com/templates/category/agency ",
                    "maxResults": 25,
                },
                {
                    "searchUrls": [
                        "https://webflow.com/templates",
                        "https://webflow.com/templates/category/portfolio",
                        "https://webflow.com/templates/category/agency",
                    ],
                    "maxResults": 25,
                },
            ),
            (
                {"searchUrls": "", "maxResults": "5"},
                {"searchUrls": ["https://webflow.com/templates"], "maxResults": 5},
            ),
            (
                {"searchUrls": "https://webflow.com/templates", "maxResults": 0},
                {"searchUrls": ["https://webflow.com/templates"], "maxResults": 10},
            ),
        ]
        for given, expected in cases:
            script = f"const $json = {json.dumps(given)}; console.log({expression});"
            proc = subprocess.run(
                ["node", "-e", script],
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout), expected)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", "tests/workflow_code_harness.mjs"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("workflow code harness: all checks passed", proc.stdout)

    def test_runner_build_input_and_settings(self):
        self.assertEqual(
            self.runner.build_input(),
            {"searchUrls": ["https://webflow.com/templates"], "maxResults": 10},
        )
        self.assertEqual(
            self.runner.build_input(
                search_urls="https://webflow.com/templates\nhttps://webflow.com/templates/category/portfolio",
                max_results=25,
            ),
            {
                "searchUrls": [
                    "https://webflow.com/templates",
                    "https://webflow.com/templates/category/portfolio",
                ],
                "maxResults": 25,
            },
        )
        self.assertEqual(
            self.runner.build_input(search_urls="", max_results=None),
            {"searchUrls": ["https://webflow.com/templates"], "maxResults": 10},
        )
        for kwargs in (
            {"search_urls": "webflow.com/templates"},
            {"max_results": 0},
            {"max_results": 1001},
            {"max_results": 1.5},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**kwargs)
        self.assertEqual(
            self.runner.build_settings(),
            {
                "include_keywords": "",
                "exclude_keywords": "",
                "pricing": "all",
                "min_price": 0,
                "max_price": 0,
                "retention_days": 30,
            },
        )
        self.assertEqual(
            self.runner.build_settings(
                include_keywords="studio, portfolio",
                exclude_keywords="", pricing="paid", min_price=10, max_price=200,
                retention_days=14,
            ),
            {
                "include_keywords": "studio, portfolio",
                "exclude_keywords": "",
                "pricing": "paid",
                "min_price": 10,
                "max_price": 200,
                "retention_days": 14,
            },
        )
        for kwargs in (
            {"pricing": "cheap"},
            {"min_price": 50, "max_price": 10},
            {"min_price": -1},
            {"max_price": -1},
            {"retention_days": -1},
            {"retention_days": 3651},
            {"include_keywords": "x" * 81},
            {"include_keywords": ",".join(f"kw{i}" for i in range(21))},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_settings(**kwargs)

    def test_watch_key_normalization(self):
        payload = self.runner.build_input()
        settings = self.runner.build_settings()
        self.assertEqual(self.runner.watch_key(payload, settings), DEFAULT_WATCH_KEY)
        payload = self.runner.build_input(
            search_urls="https://webflow.com/templates/category/portfolio\nHTTPS://Webflow.com/templates/?ref=1",
            max_results=25,
        )
        settings = self.runner.build_settings(
            include_keywords="Studio, Halvie",
            exclude_keywords="free",
            pricing="paid",
            min_price=10,
            max_price=200,
            retention_days=14,
        )
        self.assertEqual(
            self.runner.watch_key(payload, settings),
            "urls:https://webflow.com/templates,https://webflow.com/templates/category/portfolio"
            "|limit:25|pricing:paid|min:10|max:200|days:14|kw:halvie,studio|ex:free",
        )
        reordered = self.runner.build_settings(include_keywords="halvie; STUDIO")
        self.assertEqual(
            self.runner.watch_key(payload, reordered),
            "urls:https://webflow.com/templates,https://webflow.com/templates/category/portfolio"
            "|limit:25|pricing:all|min:0|max:0|days:30|kw:halvie,studio|ex:",
        )

    def test_runner_parse_and_normalization(self):
        templates = parse(RAW_ROWS)
        self.assertEqual(len(templates), 5)
        by_key = {row["template_key"]: row for row in templates}
        halvie = by_key["halvie-website-template"]
        self.assertEqual(halvie["name"], "Halvie")
        self.assertEqual(halvie["price_usd"], 169)
        self.assertEqual(halvie["is_free"], False)
        self.assertEqual(halvie["designer"], "Serevine Studio")
        self.assertEqual(halvie["published_date"], "2026-11-29")
        self.assertEqual(halvie["url"], "https://webflow.com/templates/html/halvie-website-template")
        self.assertEqual(halvie["fetched_at"], "2026-12-19T08:00:00Z")
        portfolio = by_key["portfolio-starter-website-template"]
        self.assertEqual(portfolio["name"], "Portfolio Starter")
        self.assertEqual(portfolio["price_usd"], 0)
        self.assertEqual(portfolio["is_free"], True)
        self.assertEqual(portfolio["designer"], "")
        self.assertEqual(portfolio["published_date"], "")

        synthetic = [
            {
                "title": "View details",
                "url": "https://webflow.com/templates/html/nova-website-template",
                "description": "View detailsNova$1,299 USDAtelier NineMarch 04, 2026",
                "input_url": "https://webflow.com/templates",
                "source_url": "https://webflow.com/templates",
            },
            {
                "title": "View details",
                "url": "https://webflow.com/templates/html/plain-website-template?x=1",
                "description": "View details",
            },
            {
                "title": "",
                "url": "https://webflow.com/templates/html/another-website-template",
                "description": "View detailsSome TemplateFreeEcommerce functionality built in.",
            },
        ]
        parsed = {row["template_key"]: row for row in parse(synthetic)}
        nova = parsed["nova-website-template"]
        self.assertEqual(nova["name"], "Nova")
        self.assertEqual(nova["price_usd"], 1299)
        self.assertEqual(nova["designer"], "Atelier Nine")
        self.assertEqual(nova["published_date"], "2026-03-04")
        plain = parsed["plain-website-template"]
        self.assertEqual(plain["name"], "Plain")
        self.assertIsNone(plain["price_usd"])
        self.assertFalse(plain["is_free"])
        another = parsed["another-website-template"]
        self.assertEqual(another["name"], "Some Template")
        self.assertEqual(another["price_usd"], 0)
        self.assertTrue(another["is_free"])

        structured = parse([{"title": "Raw Title", "url": "https://webflow.com/templates/html/raw-website-template", "description": "", "input_url": "https://webflow.com/templates", "source_url": "https://webflow.com/templates"}])
        self.assertEqual(structured[0]["name"], "Raw Title")
        self.assertIsNone(structured[0]["price_usd"])

    def test_runner_filters(self):
        settings = self.runner.build_settings(include_keywords="studio")
        self.assertEqual(
            [row["template_key"] for row in parse(RAW_ROWS, settings=settings)],
            ["halvie-website-template", "kryon-website-template"],
        )
        settings = self.runner.build_settings(exclude_keywords="kitpro")
        self.assertEqual(len(parse(RAW_ROWS, settings=settings)), 4)
        settings = self.runner.build_settings(pricing="free")
        self.assertEqual(
            [row["template_key"] for row in parse(RAW_ROWS, settings=settings)],
            ["portfolio-starter-website-template"],
        )
        settings = self.runner.build_settings(pricing="paid")
        self.assertEqual(len(parse(RAW_ROWS, settings=settings)), 4)
        settings = self.runner.build_settings(min_price=50, max_price=100)
        self.assertEqual(
            [row["template_key"] for row in parse(RAW_ROWS, settings=settings)],
            ["harvora-website-template", "second-unit-website-template"],
        )
        unknown = parse([
            {"title": "View details", "url": "https://webflow.com/templates/html/unknown-website-template", "description": "View detailsUnknown"},
        ])
        self.assertEqual(len(unknown), 1)
        self.assertIsNone(unknown[0]["price_usd"])
        self.assertEqual(
            [row for row in unknown if self.runner.matches_filters(row, self.runner.build_settings(pricing="paid"))],
            [],
        )
        self.assertEqual(
            [row for row in unknown if self.runner.matches_filters(row, self.runner.build_settings(pricing="free"))],
            [],
        )
        self.assertEqual(
            [row for row in unknown if self.runner.matches_filters(row, self.runner.build_settings(min_price=1))],
            [],
        )

    def test_runner_detect_changes(self):
        payload = self.runner.build_input()
        settings = self.runner.build_settings()
        key = self.runner.watch_key(payload, settings)
        templates = parse(RAW_ROWS, "2026-12-19T08:00:00Z")
        changes, state = self.runner.detect_changes(
            templates, {"scopes": {}}, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in templates}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:00:00Z",
        )
        self.assertEqual([c["change_type"] for c in changes], ["new"] * 5)
        self.assertEqual(self.runner.change_counts(changes)["new"], 5)
        self.assertEqual(
            self.runner.format_subject(changes),
            "Webflow templates update: 5 new templates",
        )
        self.assertEqual(len(state["scopes"][key]), 5)
        self.assertEqual(state["scopes"][key]["halvie-website-template"]["price_usd"], 169)

        changes, state = self.runner.detect_changes(
            templates, state, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in templates}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:05:00Z",
        )
        self.assertEqual(changes, [])
        self.assertEqual(len(state["scopes"][key]), 5)

        changed_rows = json.loads(json.dumps(RAW_ROWS))
        for row in changed_rows:
            if row["url"].endswith("/halvie-website-template"):
                row["description"] = "View detailsHalvie$149 USDSerevine StudioNovember 29, 202616918.07"
        changed = parse(changed_rows, "2026-12-19T08:10:00Z")
        changes, state = self.runner.detect_changes(
            changed, state, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in changed}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:10:00Z",
        )
        self.assertEqual([c["change_type"] for c in changes], ["price_changed"])
        self.assertEqual(changes[0]["template_key"], "halvie-website-template")
        self.assertEqual(changes[0]["previous_price_usd"], 169)
        self.assertEqual(changes[0]["price_usd"], 149)
        self.assertEqual(changes[0]["price_change_pct"], -11.83)
        self.assertEqual(changes[0]["changed_fields"], "price_usd")
        self.assertIn("$169.00 -> $149.00 (-11.8%)", self.runner.format_digest(changes))
        self.assertEqual(state["scopes"][key]["halvie-website-template"]["price_usd"], 149)

        free_rows = json.loads(json.dumps(RAW_ROWS))
        for row in free_rows:
            if row["url"].endswith("/portfolio-starter-website-template"):
                row["description"] = "Portfolio StarterPortfolio$29 USDStudio NineNovember 20, 202629"
        seeded = parse(RAW_ROWS, "2026-12-19T08:00:00Z")
        _, free_state = self.runner.detect_changes(
            seeded, {"scopes": {}}, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in seeded}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:00:00Z",
        )
        free_changed = parse(free_rows, "2026-12-19T08:05:00Z")
        changes, _ = self.runner.detect_changes(
            free_changed, free_state, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in free_changed}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:05:00Z",
        )
        self.assertEqual(changes[0]["change_type"], "price_changed")
        self.assertEqual(changes[0]["changed_fields"], "price_usd, is_free")
        self.assertEqual(changes[0]["previous_price_usd"], 0)
        self.assertIsNone(changes[0]["price_change_pct"])
        self.assertIn("$0.00 -> $29.00", self.runner.format_digest(changes))

        subset = changed[:3]
        changes, state = self.runner.detect_changes(
            subset, state, watch=key, raw_count=3,
            raw_keys={row["template_key"] for row in subset}, complete=True,
            settings=settings, fetched_at="2026-12-19T08:15:00Z",
        )
        self.assertEqual([c["change_type"] for c in changes], ["removed", "removed"])
        self.assertEqual(
            {c["template_key"] for c in changes},
            {"portfolio-starter-website-template", "second-unit-website-template"},
        )
        self.assertIn("[removed]", self.runner.format_digest(changes))
        self.assertNotIn("portfolio-starter-website-template", state["scopes"][key])

        capped_settings = self.runner.build_settings()
        capped_payload = self.runner.build_input(max_results=2)
        capped_key = self.runner.watch_key(capped_payload, capped_settings)
        _, capped_state = self.runner.detect_changes(
            templates, {"scopes": {}}, watch=capped_key, raw_count=5,
            raw_keys={row["template_key"] for row in templates}, complete=False,
            settings=capped_settings, fetched_at="2026-12-19T08:00:00Z",
        )
        changes, capped_state = self.runner.detect_changes(
            templates[:2], capped_state, watch=capped_key, raw_count=2,
            raw_keys={row["template_key"] for row in templates[:2]}, complete=False,
            settings=capped_settings, fetched_at="2026-12-19T08:05:00Z",
        )
        self.assertEqual(changes, [])
        self.assertEqual(len(capped_state["scopes"][capped_key]), 5)

        prune_state = {
            "scopes": {
                key: {
                    "old-website-template": {
                        "template_key": "old-website-template",
                        "name": "Old",
                        "last_seen": "2020-01-01T00:00:00Z",
                    }
                }
            }
        }
        _, prune_state = self.runner.detect_changes(
            templates, prune_state, watch=key, raw_count=5,
            raw_keys={row["template_key"] for row in templates}, complete=False,
            settings=settings, fetched_at="2026-12-19T08:00:00Z",
        )
        self.assertNotIn("old-website-template", prune_state["scopes"][key])
        self.assertEqual(len(prune_state["scopes"][key]), 5)

    def test_is_complete(self):
        payload = self.runner.build_input()
        self.assertTrue(self.runner.is_complete(RAW_ROWS, payload))
        self.assertFalse(self.runner.is_complete(RAW_ROWS, self.runner.build_input(max_results=5)))
        self.assertFalse(self.runner.is_complete([], payload))
        self.assertFalse(self.runner.is_complete([{"status": "no_results"}], payload))
        self.assertFalse(self.runner.is_complete(RAW_ROWS, self.runner.build_input(max_results=2)))
        multi = self.runner.build_input(
            search_urls="https://webflow.com/templates\nhttps://webflow.com/templates/category/portfolio"
        )
        self.assertFalse(self.runner.is_complete(RAW_ROWS, multi))
        second_page = [
            {**row, "input_url": "https://webflow.com/templates/category/portfolio"}
            for row in RAW_ROWS
        ]
        self.assertTrue(self.runner.is_complete(RAW_ROWS + second_page, multi))

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--search-urls", "https://webflow.com/templates\nhttps://webflow.com/templates/category/portfolio",
                "--max-results", "10",
                "--include-keywords", "studio, portfolio",
                "--exclude-keywords", "free",
                "--pricing", "paid",
                "--min-price", "10",
                "--max-price", "200",
                "--retention-days", "14",
                "--state-file", "webflow-state.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["input"], {
            "searchUrls": [
                "https://webflow.com/templates",
                "https://webflow.com/templates/category/portfolio",
            ],
            "maxResults": 10,
        })
        self.assertEqual(payload["settings"], {
            "include_keywords": "studio, portfolio",
            "exclude_keywords": "free",
            "pricing": "paid",
            "min_price": 10,
            "max_price": 200,
            "retention_days": 14,
        })
        self.assertEqual(
            payload["watch_key"],
            "urls:https://webflow.com/templates,https://webflow.com/templates/category/portfolio"
            "|limit:10|pricing:paid|min:10|max:200|days:14|kw:portfolio,studio|ex:free",
        )
        self.assertEqual(payload["state_file"], "webflow-state.json")
        for args in (
            ["--max-results", "0"],
            ["--max-results", "1001"],
            ["--pricing", "cheapest"],
            ["--min-price", "50", "--max-price", "10"],
            ["--retention-days", "-1"],
            ["--search-urls", "webflow.com/templates"],
        ):
            proc = subprocess.run(
                [sys.executable, str(RUNNER_PATH), "--dry-run", *args],
                cwd=ROOT, text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 2, args)
            self.assertIn("Invalid input", proc.stderr)

    def test_cli_against_mock_apify_endpoint(self):
        captured: list[dict] = []
        responses: list[tuple[int, object]] = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8")
                captured.append({
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": json.loads(raw) if raw else None,
                    "probe": self.headers.get("X-IE-Probe"),
                })
                status, payload = responses.pop(0) if responses else (200, [])
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        endpoint = f"http://127.0.0.1:{server.server_port}/run-sync"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = pathlib.Path(tmp)
                state_file = tmp_path / "state.json"
                output_file = tmp_path / "out.json"
                csv_file = tmp_path / "out.csv"
                digest_file = tmp_path / "digest.txt"
                github_file = tmp_path / "github.txt"
                base_args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", endpoint,
                    "--search-urls", "https://webflow.com/templates",
                    "--max-results", "10",
                    "--state-file", str(state_file),
                    "--output", str(output_file),
                    "--csv-output", str(csv_file),
                    "--digest-output", str(digest_file),
                    "--github-output", str(github_file),
                    "--now", "2026-12-19T08:00:00Z",
                ]

                responses.append((200, RAW_ROWS))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured[0]["authorization"], "Bearer test-token")
                self.assertIn("timeout=300&format=json&clean=true", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {
                    "searchUrls": ["https://webflow.com/templates"],
                    "maxResults": 10,
                })
                self.assertIsNone(captured[0]["probe"])
                rows = json.loads(output_file.read_text(encoding="utf-8"))
                self.assertEqual(len(rows), 5)
                self.assertEqual(rows[0]["change_type"], "new")
                self.assertIn("Webflow templates update: 5 new templates", digest_file.read_text(encoding="utf-8"))
                csv_text = csv_file.read_text(encoding="utf-8")
                self.assertIn("change_type,template_key,name,url,price_usd", csv_text)
                self.assertIn("halvie-website-template", csv_text)
                gh = github_file.read_text(encoding="utf-8")
                self.assertIn("count=5", gh)
                self.assertIn("new_count=5", gh)
                self.assertIn("price_changed_count=0", gh)
                self.assertIn("state_path=" + str(state_file), gh)
                self.assertIn("digest<<WEBFLOW_WATCH_EOF", gh)
                self.assertIn(f"watch_key={DEFAULT_WATCH_KEY}", gh)
                self.assertEqual(len(json.loads(state_file.read_text(encoding="utf-8"))["scopes"]), 1)

                modified = json.loads(json.dumps(RAW_ROWS))
                for row in modified:
                    if row["url"].endswith("/halvie-website-template"):
                        row["description"] = "View detailsHalvie$149 USDSerevine StudioNovember 29, 202616918.07"
                modified.pop()
                responses.append((200, modified))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                rows = json.loads(output_file.read_text(encoding="utf-8"))
                self.assertEqual(sorted(row["change_type"] for row in rows), ["price_changed", "removed"])
                self.assertIn("1 price change, 1 removed", proc.stdout)
                self.assertIn("$169.00 -> $149.00 (-11.8%)", proc.stdout)

                responses.append((200, [{"status": "no_results"}]))
                proc = subprocess.run(base_args + ["--probe"], cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured[2]["probe"], "1")
                self.assertEqual(json.loads(output_file.read_text(encoding="utf-8")), [])
                self.assertIn("Webflow template watch: 0 changes", proc.stdout)

                responses.append((500, {"error": "boom"}))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_requires_token(self):
        env = dict(os.environ)
        env.pop("APIFY_TOKEN", None)
        env.pop("WEBFLOW_APIFY_TOKEN", None)
        proc = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--max-results", "5"],
            cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("APIFY_TOKEN", proc.stderr)

    def test_action_yaml_matches_runner(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in (
            "using: composite",
            "apify_token",
            "search_urls",
            "max_results",
            "include_keywords",
            "exclude_keywords",
            "pricing",
            "min_price",
            "max_price",
            "retention_days",
            "state_file",
            "output_path",
            "csv_path",
            "digest_path",
            "WEBFLOW_WATCH_SEARCH_URLS",
            "WEBFLOW_WATCH_MAX_RESULTS",
            "WEBFLOW_WATCH_INCLUDE_KEYWORDS",
            "WEBFLOW_WATCH_EXCLUDE_KEYWORDS",
            "WEBFLOW_WATCH_PRICING",
            "WEBFLOW_WATCH_MIN_PRICE",
            "WEBFLOW_WATCH_MAX_PRICE",
            "WEBFLOW_WATCH_RETENTION_DAYS",
            "WEBFLOW_WATCH_STATE_FILE",
            "scripts/run_webflow_watch.py",
            "github.action_path",
        ):
            self.assertIn(needle, action)
        for output in (
            "count",
            "new_count",
            "price_changed_count",
            "removed_count",
            "digest",
            "output_path",
            "csv_path",
            "state_path",
        ):
            self.assertIn(f"steps.run.outputs.{output}", action)

    def test_committed_real_run_and_snapshot(self):
        self.assertEqual(len(RAW_ROWS), 5)
        self.assertEqual(
            {row["url"].rsplit("/", 1)[-1] for row in RAW_ROWS},
            {
                "portfolio-starter-website-template",
                "halvie-website-template",
                "kryon-website-template",
                "harvora-website-template",
                "second-unit-website-template",
            },
        )
        self.assertEqual(len(REAL_ROWS), 5)
        names = {row["template_key"]: row["name"] for row in REAL_ROWS}
        self.assertEqual(names["halvie-website-template"], "Halvie")
        self.assertEqual(names["kryon-website-template"], "Kryon")
        self.assertEqual(names["portfolio-starter-website-template"], "Portfolio Starter")
        prices = {row["template_key"]: row["price_usd"] for row in REAL_ROWS}
        self.assertEqual(prices["halvie-website-template"], 169)
        self.assertEqual(prices["portfolio-starter-website-template"], 0)
        input_row = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_row, {"searchUrls": ["https://webflow.com/templates"], "maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/webflow-templates-scraper")
        self.assertEqual(snapshot["actor_id"], "CyNZs6qrTgUer35dJ")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        self.assertEqual(snapshot["mcp_url"], "https://mcp.apify.com/?tools=benthepythondev/webflow-templates-scraper")
        prices = {event["event"]: event for event in snapshot["pricing_events"]}
        self.assertEqual(prices["apify-actor-start"]["price_usd"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"]["price_usd"], 0.002)
        self.assertEqual(prices["apify-default-dataset-item"]["tiers_usd"]["GOLD"], 0.0016)
        self.assertEqual(snapshot["input_schema"]["properties"], ["maxResults", "searchUrls"])
        self.assertEqual(snapshot["input_schema"]["max_results"]["default"], 10)
        self.assertEqual(snapshot["input_schema"]["search_urls"]["default"], ["https://webflow.com/templates"])

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "Webflow Template Price and New Listing Watch",
            ACTOR_URL,
            "Import from File",
            "Authorization: Bearer",
            "GitHub Action",
            "FAQ",
            "$2.00",
            "$1.60",
            "$0.00005",
            "$0.002",
            "price_changed",
            "webflowTemplatesSeen",
            "Acceptable Use Policy",
            "not affiliated with or endorsed by Webflow or Apify",
            "How it compares",
            "docs/listing-research.md",
        ):
            self.assertIn(needle, readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        for needle in ("Webflow Template Watch", ACTOR_URL, "webflow-template-monitor.json", "Price:"):
            self.assertIn(needle, llms)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search (GEO/AEO)", "## Rank after live"):
            self.assertIn(needle, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(needle, launch)
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
        self.assertIn("webflow-template-monitor-v1", workflow_text)
        for path in (ROOT / "README.md", ROOT / "action.yml", ROOT / "llms.txt", ROOT / "docs" / "listing-research.md", ROOT / "docs" / "launch-plan.md"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, path.name)
            self.assertNotIn("\u2013", text, path.name)

    def test_no_prohibited_links_or_credentials(self):
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts or "tests" in path.parts:
                continue
            if path.suffix in (".pyc",):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in PROHIBITED:
                self.assertNotIn(bad, text.lower(), f"{bad!r} in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
