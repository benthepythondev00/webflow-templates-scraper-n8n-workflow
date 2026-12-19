#!/usr/bin/env python3
"""Fetch public Apify Store metadata and input schema, then write or check data/actor.json."""
from __future__ import annotations

import argparse
import json
import pathlib
import urllib.request
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "actor.json"
API_URL = "https://api.apify.com/v2/acts/benthepythondev~webflow-templates-scraper"
BUILD_URL = API_URL + "/builds/default"
ACTOR_URL = "https://apify.com/benthepythondev/webflow-templates-scraper"


def _event_price(event: dict) -> float | None:
    if "eventPriceUsd" in event:
        return event.get("eventPriceUsd")
    tiers = event.get("eventTieredPricingUsd") or {}
    free = tiers.get("FREE") or {}
    return free.get("tieredEventPriceUsd")


def _event_tiers(event: dict) -> dict[str, float]:
    tiers = event.get("eventTieredPricingUsd") or {}
    out: dict[str, float] = {}
    for name, tier in tiers.items():
        if isinstance(tier, dict) and tier.get("tieredEventPriceUsd") is not None:
            out[name] = tier["tieredEventPriceUsd"]
    if not out and event.get("eventPriceUsd") is not None:
        out["FREE"] = event["eventPriceUsd"]
    return out


def _parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _get_json(url: str) -> dict:
    headers = {"User-Agent": "webflow-templates-scraper-n8n-workflow/1.0", "X-IE-Probe": "1"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_input_schema() -> dict:
    data = _get_json(BUILD_URL)["data"]
    schema = data.get("inputSchema")
    if isinstance(schema, str):
        schema = json.loads(schema)
    props = (schema or {}).get("properties") or {}
    search_prop = props.get("searchUrls") or {}
    max_prop = props.get("maxResults") or {}
    return {
        "properties": sorted(props.keys()),
        "search_urls": {
            "default": search_prop.get("default"),
            "prefill": search_prop.get("prefill"),
            "editor": search_prop.get("editor"),
        },
        "max_results": {
            "min": max_prop.get("minimum"),
            "max": max_prop.get("maximum"),
            "default": max_prop.get("default"),
        },
    }


def fetch_actor() -> dict:
    data = _get_json(API_URL)["data"]
    now = datetime.now(timezone.utc)
    active = None
    upcoming = None
    for info in data.get("pricingInfos") or []:
        started = info.get("startedAt")
        if not started or info.get("pricingModel") != "PAY_PER_EVENT":
            continue
        when = _parse_dt(started)
        if when <= now:
            if active is None or when > active[0]:
                active = (when, info)
        elif upcoming is None or when < upcoming[0]:
            upcoming = (when, info)

    def events(info: dict | None) -> list[dict]:
        if not info:
            return []
        out = []
        for name, event in ((info.get("pricingPerEvent") or {}).get("actorChargeEvents") or {}).items():
            out.append(
                {
                    "event": name,
                    "price_usd": _event_price(event),
                    "tiers_usd": _event_tiers(event),
                    "title": event.get("eventTitle"),
                    "is_one_time": bool(event.get("isOneTimeEvent")),
                }
            )
        return sorted(out, key=lambda row: row["event"])

    return {
        "actor": "benthepythondev/webflow-templates-scraper",
        "actor_id": data.get("id"),
        "name": data.get("name"),
        "title": data.get("title"),
        "description": data.get("description"),
        "categories": data.get("categories") or [],
        "store_url": ACTOR_URL,
        "markdown_url": ACTOR_URL + ".md",
        "mcp_url": "https://mcp.apify.com/?tools=benthepythondev/webflow-templates-scraper",
        "pricing_model": active[1].get("pricingModel") if active else None,
        "pricing_events": events(active[1] if active else None),
        "upcoming_pricing": {
            "starts_at": upcoming[0].isoformat().replace("+00:00", "Z"),
            "events": events(upcoming[1]),
        }
        if upcoming
        else None,
        "input_schema": fetch_input_schema(),
        "stats": {
            "total_runs": (data.get("stats") or {}).get("totalRuns"),
            "total_users": (data.get("stats") or {}).get("totalUsers"),
            "monthly_users": (data.get("stats") or {}).get("totalUsers30Days"),
            "review_count": (data.get("stats") or {}).get("actorReviewCount"),
            "review_rating": (data.get("stats") or {}).get("actorReviewRating"),
        },
        "generated_from": API_URL,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    snapshot = fetch_actor()
    text = json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.is_file():
            print("missing data/actor.json")
            return 1
        current = json.loads(OUT.read_text(encoding="utf-8"))
        for key in (
            "actor", "actor_id", "name", "title", "description", "categories",
            "store_url", "markdown_url", "mcp_url", "pricing_model", "pricing_events",
            "upcoming_pricing", "input_schema",
        ):
            if current.get(key) != snapshot[key]:
                print(f"drift in {key}: committed={current.get(key)!r} live={snapshot[key]!r}")
                return 1
        print(f"ok: {snapshot['title']} matches the committed snapshot ({snapshot['actor_id']})")
        return 0
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT}")
        return 0
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
