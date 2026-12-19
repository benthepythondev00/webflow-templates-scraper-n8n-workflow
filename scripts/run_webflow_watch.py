#!/usr/bin/env python3
"""Run the Webflow Templates Scraper Apify Actor and save new or changed templates.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~webflow-templates-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/webflow-templates-scraper"
DEFAULT_SEARCH_URLS = "https://webflow.com/templates"
DEFAULT_MAX_RESULTS = 10
PRICING_MODES = ("all", "free", "paid")
NOISE_TITLES = ("", "view details", "details", "preview", "learn more", "see details")
MONTHS = {
    "january": "01",
    "february": "02",
    "march": "03",
    "april": "04",
    "may": "05",
    "june": "06",
    "july": "07",
    "august": "08",
    "september": "09",
    "october": "10",
    "november": "11",
    "december": "12",
}
PRICE_RE = re.compile(r"\$([0-9][0-9,]*(?:\.[0-9]+)?)\s*USD", re.I)
FREE_RE = re.compile(r"free(?=ecommerce|\b)", re.I)
DATE_RE = re.compile(
    r"(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+(\d{1,2}),\s+(\d{4})",
    re.I,
)
DESIGNER_RE = re.compile(
    r"\$[0-9][0-9,]*(?:\.[0-9]+)?\s*USD\s*(.+?)\s*"
    r"(?=(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2},\s+\d{4})",
    re.I,
)
SNAPSHOT_FIELDS = (
    "template_key",
    "slug",
    "name",
    "url",
    "price_usd",
    "is_free",
    "designer",
    "published_date",
    "description",
    "input_url",
    "source_url",
    "source",
    "kind",
)
TRACKED_FIELDS = ("price_usd", "is_free")
NUMERIC_FIELDS = ("price_usd", "previous_price_usd", "price_change_pct")
CHANGE_ORDER = {"new": 0, "price_changed": 1, "removed": 2}
CHANGE_LABELS = {
    "new": ("new template", "new templates"),
    "price_changed": ("price change", "price changes"),
    "removed": ("removed", "removed"),
}
CSV_FIELDS = (
    "change_type",
    "template_key",
    "name",
    "url",
    "price_usd",
    "previous_price_usd",
    "price_change_pct",
    "is_free",
    "designer",
    "published_date",
    "description",
    "input_url",
    "source_url",
    "first_seen",
    "last_seen",
)


def clean(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def parse_int(value: object, *, label: str, low: int, high: int, default: int = 0) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer between {low} and {high}")
    try:
        number = int(str(value).strip()) if isinstance(value, str) else int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer between {low} and {high}") from exc
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{label} must be an integer between {low} and {high}")
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return number


def parse_float(value: object, *, label: str, low: float, high: float, default: float = 0) -> int | float:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number between {low:g} and {high:g}")
    try:
        number = float(str(value).strip()) if isinstance(value, str) else float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number between {low:g} and {high:g}") from exc
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}")
    return int(number) if number.is_integer() else number


def num(value: object) -> int | float | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def money(value: object) -> int | float | None:
    number = num(value)
    if number is None:
        return None
    rounded = round(float(number), 2)
    return int(rounded) if rounded.is_integer() else rounded


def split_filter(value: object, *, label: str, limit: int = 20, item_limit: int = 80) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in re.split(r"[,\n;]+", str(value or ""))]
    items: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) > item_limit:
            raise ValueError(f"each {label} entry must be {item_limit} characters or fewer")
        if part.lower() not in [item.lower() for item in items]:
            items.append(part)
    if len(items) > limit:
        raise ValueError(f"{label} accepts at most {limit} entries per run")
    return items


def norm_url(value: object) -> str:
    text = clean(value).lower()
    text = re.split(r"[?#]", text, maxsplit=1)[0]
    return text.rstrip("/")


def build_input(
    *,
    search_urls: object = DEFAULT_SEARCH_URLS,
    max_results: object = DEFAULT_MAX_RESULTS,
) -> dict:
    urls = split_filter(search_urls, label="search_urls", limit=10, item_limit=500)
    if not urls:
        urls = [DEFAULT_SEARCH_URLS]
    for url in urls:
        if not re.match(r"^https?://", url, re.I):
            raise ValueError("each search url must start with http:// or https://")
    limit = parse_int(max_results, label="max_results", low=1, high=1000, default=DEFAULT_MAX_RESULTS)
    return {"searchUrls": urls, "maxResults": limit}


def build_settings(
    *,
    include_keywords: object = "",
    exclude_keywords: object = "",
    pricing: object = "all",
    min_price: object = 0,
    max_price: object = 0,
    retention_days: object = 30,
) -> dict:
    pricing_value = clean(pricing).lower() or "all"
    if pricing_value not in PRICING_MODES:
        raise ValueError("pricing must be " + ", ".join(PRICING_MODES))
    low = parse_float(min_price, label="min_price", low=0, high=1000000, default=0)
    high = parse_float(max_price, label="max_price", low=0, high=1000000, default=0)
    if low and high and low > high:
        raise ValueError("min_price cannot be greater than max_price")
    includes = split_filter(include_keywords, label="include_keywords")
    excludes = split_filter(exclude_keywords, label="exclude_keywords")
    days = parse_int(retention_days, label="retention_days", low=0, high=3650, default=30)
    return {
        "include_keywords": ", ".join(includes),
        "exclude_keywords": ", ".join(excludes),
        "pricing": pricing_value,
        "min_price": low,
        "max_price": high,
        "retention_days": days,
    }


def key_number(value: object) -> str:
    number = num(value)
    if number is None:
        return "0"
    return str(int(number)) if float(number).is_integer() else str(number)


def watch_key(payload: dict, settings: dict) -> str:
    urls = sorted({norm_url(item) for item in payload.get("searchUrls") or [] if clean(item)})
    includes = sorted({
        token.lower()
        for token in split_filter(settings.get("include_keywords", ""), label="include_keywords")
    })
    excludes = sorted({
        token.lower()
        for token in split_filter(settings.get("exclude_keywords", ""), label="exclude_keywords")
    })
    return (
        f"urls:{','.join(urls)}"
        f"|limit:{payload.get('maxResults', DEFAULT_MAX_RESULTS)}"
        f"|pricing:{settings.get('pricing', 'all')}"
        f"|min:{key_number(settings.get('min_price', 0))}"
        f"|max:{key_number(settings.get('max_price', 0))}"
        f"|days:{int(settings.get('retention_days', 30))}"
        f"|kw:{','.join(includes)}"
        f"|ex:{','.join(excludes)}"
    )


def extract_rows(response: object) -> list[object]:
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    return list(rows) if isinstance(rows, list) else []


def valid_rows(response: object) -> list[dict]:
    out: list[dict] = []
    for row in extract_rows(response):
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        if clean(row.get("url")) or clean(row.get("title")):
            out.append(row)
    return out


def template_key_of(row: dict) -> str:
    url = clean(row.get("url"))
    match = re.search(r"/templates/html/([^/?#]+)", url, re.I)
    if match:
        return match.group(1).strip().lower()
    path = re.split(r"[?#]", url, maxsplit=1)[0].rstrip("/").rsplit("/", 1)[-1]
    if path:
        return path.strip().lower()
    title = re.sub(r"[^a-z0-9]+", "-", clean(row.get("title")).lower()).strip("-")
    return title or norm_url(url).replace(":", "").replace("/", "-")


def humanize_slug(slug: str) -> str:
    base = re.sub(r"-website-template$", "", slug.strip().lower())
    words = [part for part in re.split(r"[-_]+", base) if part]
    return " ".join(word[:1].upper() + word[1:] for word in words)


def parse_template_fields(row: dict) -> dict:
    title = clean(row.get("title"))
    description = clean(row.get("description"))
    price_match = PRICE_RE.search(description) or PRICE_RE.search(title)
    price: int | float | None = None
    if price_match:
        price = money(price_match.group(1).replace(",", ""))
    elif FREE_RE.search(description) or FREE_RE.search(title):
        price = 0
    is_free = price == 0 if price is not None else False

    designer = ""
    designer_match = DESIGNER_RE.search(description)
    if designer_match:
        designer = clean(designer_match.group(1))

    published_date = ""
    date_match = DATE_RE.search(description)
    if date_match:
        month = MONTHS[date_match.group(1).lower()]
        day = int(date_match.group(2))
        published_date = f"{date_match.group(3)}-{month}-{day:02d}"

    key = template_key_of(row)
    name = ""
    if title.lower() not in NOISE_TITLES:
        name = title
    else:
        text = re.sub(r"^\s*view details\s*", "", description, flags=re.I)
        cuts = []
        for match in (PRICE_RE.search(text), FREE_RE.search(text), DATE_RE.search(text)):
            if match:
                cuts.append(match.start())
        candidate = clean(text[: min(cuts)]) if cuts else clean(text)
        if candidate and len(candidate) <= 120:
            name = candidate
        if not name:
            name = humanize_slug(key) or clean(row.get("title"))
    return {
        "name": name,
        "price_usd": price,
        "is_free": is_free,
        "designer": designer,
        "published_date": published_date,
    }


def normalize_row(row: dict, key: str, fetched_at: str = "") -> dict:
    url = clean(row.get("url"))
    parsed = parse_template_fields(row)
    return {
        "template_key": key,
        "slug": key,
        "name": parsed["name"],
        "url": url,
        "price_usd": parsed["price_usd"],
        "is_free": parsed["is_free"],
        "designer": parsed["designer"],
        "published_date": parsed["published_date"],
        "description": clean(row.get("description")),
        "input_url": clean(row.get("input_url")),
        "source_url": clean(row.get("source_url")),
        "source": clean(row.get("source")) or "webflow-templates-scraper",
        "kind": clean(row.get("kind")) or "templates",
        "fetched_at": clean(fetched_at) or clean(row.get("fetched_at")),
    }


def parse_templates(response: object, fetched_at: str = "") -> list[dict]:
    templates: list[dict] = []
    seen: set[str] = set()
    for row in valid_rows(response):
        key = template_key_of(row)
        if not key or key in seen:
            continue
        seen.add(key)
        templates.append(normalize_row(row, key, fetched_at))
    templates.sort(key=lambda item: (item["name"].lower(), item["template_key"]))
    return templates


def matches_filters(template: dict, settings: dict) -> bool:
    includes = [
        token.lower()
        for token in split_filter(settings.get("include_keywords", ""), label="include_keywords")
    ]
    excludes = [
        token.lower()
        for token in split_filter(settings.get("exclude_keywords", ""), label="exclude_keywords")
    ]
    haystack = " ".join(
        [
            clean(template.get("template_key")),
            clean(template.get("slug")),
            clean(template.get("name")),
            clean(template.get("url")),
            clean(template.get("description")),
            clean(template.get("designer")),
            clean(template.get("published_date")),
        ]
    ).lower()
    if includes and not any(token in haystack for token in includes):
        return False
    if excludes and any(token in haystack for token in excludes):
        return False
    price = template.get("price_usd")
    pricing = settings.get("pricing", "all")
    if pricing == "free" and price != 0:
        return False
    if pricing == "paid" and (not isinstance(price, (int, float)) or isinstance(price, bool) or price <= 0):
        return False
    low = float(settings.get("min_price", 0) or 0)
    high = float(settings.get("max_price", 0) or 0)
    if low or high:
        if not isinstance(price, (int, float)) or isinstance(price, bool):
            return False
        if low and price < low:
            return False
        if high and price > high:
            return False
    return True


def is_complete(raw_rows: list[dict], payload: dict) -> bool:
    rows = [row for row in raw_rows if isinstance(row, dict) and valid_rows([row])]
    if not rows:
        return False
    limit = int(payload.get("maxResults", DEFAULT_MAX_RESULTS))
    urls = {norm_url(url) for url in payload.get("searchUrls") or [] if clean(url)}
    if not urls:
        return False
    counts: dict[str, int] = {}
    for row in rows:
        source = norm_url(row.get("input_url")) or norm_url(row.get("source_url"))
        if source:
            counts[source] = counts.get(source, 0) + 1
    for url in urls:
        count = counts.get(url, 0)
        if count == 0 or count >= limit:
            return False
    return True


def load_state(path: object) -> dict:
    text = clean(path)
    if not text:
        return {"scopes": {}}
    state_path = pathlib.Path(text)
    if not state_path.is_file():
        return {"scopes": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"scopes": {}}
    scopes = data.get("scopes") if isinstance(data, dict) else None
    return {"scopes": copy.deepcopy(scopes)} if isinstance(scopes, dict) else {"scopes": {}}


def save_state(path: object, state: dict) -> None:
    text = clean(path)
    if not text:
        return
    state_path = pathlib.Path(text)
    if state_path.parent and not state_path.parent.exists():
        state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(state_path.name + ".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def field_value(field: str, row: dict) -> str:
    if not isinstance(row, dict):
        return ""
    value = row.get(field)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        number = float(value)
        return str(int(number)) if number.is_integer() else str(number)
    return clean(value)


def snapshot_of(row: dict) -> dict:
    snap: dict = {}
    for field in SNAPSHOT_FIELDS:
        snap[field] = row.get(field)
    snap["first_seen"] = clean(row.get("first_seen")) or clean(row.get("fetched_at"))
    snap["last_seen"] = clean(row.get("last_seen")) or clean(row.get("fetched_at"))
    return snap


def parse_iso(value: object) -> datetime | None:
    text = clean(value)
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def sort_changes(changes: list[dict]) -> list[dict]:
    return sorted(
        changes,
        key=lambda change: (
            CHANGE_ORDER.get(change.get("change_type", ""), 9),
            clean(change.get("name")).lower(),
            clean(change.get("template_key")),
        ),
    )


def detect_changes(
    candidates: list[dict],
    state: object,
    *,
    watch: str,
    raw_count: int,
    raw_keys: set[str],
    complete: bool,
    settings: dict,
    fetched_at: str,
) -> tuple[list[dict], dict]:
    scopes = dict(state.get("scopes") or {}) if isinstance(state, dict) else {}
    previous = dict(scopes.get(watch) or {}) if isinstance(scopes.get(watch), dict) else {}
    next_scope = copy.deepcopy(previous)
    changes: list[dict] = []
    candidate_keys: set[str] = set()
    for row in candidates:
        key = row["template_key"]
        candidate_keys.add(key)
        fetched = clean(row.get("fetched_at")) or fetched_at
        prev = previous.get(key)
        if not isinstance(prev, dict):
            change = dict(row)
            change.update(
                {
                    "change_type": "new",
                    "changed_fields": "",
                    "previous": {},
                    "previous_price_usd": None,
                    "price_change_pct": None,
                    "first_seen": fetched,
                    "last_seen": fetched,
                }
            )
            changes.append(change)
            next_scope[key] = snapshot_of({**row, "first_seen": fetched, "last_seen": fetched})
            continue
        changed = [field for field in TRACKED_FIELDS if field_value(field, prev) != field_value(field, row)]
        first_seen = clean(prev.get("first_seen")) or fetched
        snap = snapshot_of(row)
        snap["first_seen"] = first_seen
        snap["last_seen"] = fetched
        next_scope[key] = snap
        if not changed:
            continue
        prev_price = prev.get("price_usd")
        curr_price = row.get("price_usd")
        numeric_price = (
            isinstance(prev_price, (int, float))
            and not isinstance(prev_price, bool)
            and isinstance(curr_price, (int, float))
            and not isinstance(curr_price, bool)
        )
        price_change_pct: float | None = None
        if numeric_price and prev_price != 0:
            price_change_pct = round((curr_price - prev_price) / prev_price * 100, 2)
        change = dict(row)
        change.update(
            {
                "change_type": "price_changed",
                "changed_fields": ", ".join(changed),
                "previous": {field: prev.get(field) for field in changed},
                "previous_price_usd": prev_price if isinstance(prev_price, (int, float)) and not isinstance(prev_price, bool) else None,
                "price_change_pct": price_change_pct,
                "first_seen": first_seen,
                "last_seen": fetched,
            }
        )
        changes.append(change)

    if raw_count > 0 and complete:
        for key in list(previous.keys()):
            if key in raw_keys:
                continue
            prev = previous[key]
            if not isinstance(prev, dict):
                continue
            snap = snapshot_of(prev)
            change = {field: snap.get(field) for field in SNAPSHOT_FIELDS}
            change.update(
                {
                    "fetched_at": clean(snap.get("last_seen")),
                    "change_type": "removed",
                    "changed_fields": "",
                    "previous": snap,
                    "previous_price_usd": snap.get("price_usd"),
                    "price_change_pct": None,
                    "first_seen": clean(prev.get("first_seen")),
                    "last_seen": clean(prev.get("last_seen")),
                }
            )
            changes.append(change)
            next_scope.pop(key, None)

    days = int(settings.get("retention_days", 0) or 0)
    if days > 0 and fetched_at:
        cutoff = parse_iso(fetched_at)
        if cutoff:
            cutoff_seconds = cutoff.timestamp() - days * 86400
            for key in list(next_scope.keys()):
                snap = next_scope[key]
                if not isinstance(snap, dict):
                    continue
                last_seen = parse_iso(snap.get("last_seen"))
                if last_seen is not None and last_seen.timestamp() < cutoff_seconds:
                    next_scope.pop(key, None)

    return sort_changes(changes), {"scopes": {**scopes, watch: next_scope}}


def change_counts(changes: list[dict]) -> dict[str, int]:
    counts = {key: 0 for key in CHANGE_ORDER}
    for change in changes:
        kind = change.get("change_type")
        if kind in counts:
            counts[kind] += 1
    return counts


def count_label(kind: str, count: int) -> str:
    singular, plural = CHANGE_LABELS.get(kind, (kind, kind))
    return f"{count} {singular if count == 1 else plural}"


def format_subject(changes: list[dict]) -> str:
    if not changes:
        return "Webflow template watch: 0 changes"
    counts = change_counts(changes)
    parts = [
        count_label(label, counts[label])
        for label in ("new", "price_changed", "removed")
        if counts[label]
    ]
    return f"Webflow templates update: {', '.join(parts)}"


def format_money(value: object) -> str:
    number = num(value)
    return f"${float(number):.2f}" if number is not None else "(no price)"


def format_change_line(change: dict) -> str:
    kind = clean(change.get("change_type")) or "change"
    name = clean(change.get("name")) or clean(change.get("template_key")) or "Template"
    parts: list[str] = []
    if kind == "price_changed":
        detail = f"{format_money(change.get('previous_price_usd'))} -> {format_money(change.get('price_usd'))}"
        pct = change.get("price_change_pct")
        if isinstance(pct, (int, float)) and not isinstance(pct, bool):
            detail += f" ({float(pct):+.1f}%)"
        parts.append(detail)
    else:
        parts.append(f"price: {format_money(change.get('price_usd'))}")
    if clean(change.get("designer")):
        parts.append(f"designer: {clean(change.get('designer'))}")
    if clean(change.get("published_date")):
        parts.append(f"published: {clean(change.get('published_date'))}")
    label = {"new": "new", "price_changed": "price changed", "removed": "removed"}.get(kind, kind)
    return f"[{label}] {name} - " + " | ".join(parts)


def format_digest(changes: list[dict]) -> str:
    if not changes:
        return "Webflow template watch: 0 changes"
    lines = [format_subject(changes), ""]
    for index, change in enumerate(changes, start=1):
        lines.append(f"{index}. {format_change_line(change)}")
        if clean(change.get("url")):
            lines.append(f"   {clean(change.get('url'))}")
    lines.append("")
    lines.append(
        "Data from the Webflow Templates Scraper Actor at run time; template prices and availability can change."
    )
    lines.append(f"Powered by {ACTOR_URL}")
    return "\n".join(lines)


def change_csv_row(change: dict) -> dict:
    row = {}
    for field in CSV_FIELDS:
        value = change.get(field)
        if value is None:
            row[field] = ""
        elif isinstance(value, bool):
            row[field] = "true" if value else "false"
        else:
            row[field] = clean(value)
    return row


def write_outputs(
    changes: list[dict],
    digest: str,
    *,
    output_path: object,
    csv_path: object,
    digest_path: object,
) -> None:
    out = pathlib.Path(clean(output_path)) if clean(output_path) else None
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    csv_out = pathlib.Path(clean(csv_path)) if clean(csv_path) else None
    if csv_out:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with csv_out.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
            writer.writeheader()
            for change in changes:
                writer.writerow(change_csv_row(change))
    digest_out = pathlib.Path(clean(digest_path)) if clean(digest_path) else None
    if digest_out:
        digest_out.parent.mkdir(parents=True, exist_ok=True)
        digest_out.write_text(digest + "\n", encoding="utf-8")


def write_github_output(path: object, values: dict[str, object]) -> None:
    text = clean(path)
    if not text:
        return
    lines: list[str] = []
    for key, value in values.items():
        rendered = str(value)
        if "\n" in rendered:
            lines.append(f"{key}<<WEBFLOW_WATCH_EOF")
            lines.append(rendered)
            lines.append("WEBFLOW_WATCH_EOF")
        else:
            lines.append(f"{key}={rendered}")
    with pathlib.Path(text).open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def request_rows(
    endpoint: str,
    payload: dict,
    token: str,
    *,
    probe: bool = False,
    timeout: int = 300,
) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "webflow-templates-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"Apify request failed: HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify request failed: {exc.reason}") from exc
    try:
        return json.loads(body)
    except ValueError as exc:
        raise RuntimeError("Apify response was not valid JSON") from exc


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main() -> int:
    parser = argparse.ArgumentParser(description="Watch Webflow template listings for new and repriced templates")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("WEBFLOW_APIFY_TOKEN"))
    parser.add_argument("--search-urls", default=os.environ.get("WEBFLOW_WATCH_SEARCH_URLS", DEFAULT_SEARCH_URLS))
    parser.add_argument("--max-results", default=env_int("WEBFLOW_WATCH_MAX_RESULTS", DEFAULT_MAX_RESULTS))
    parser.add_argument("--include-keywords", default=os.environ.get("WEBFLOW_WATCH_INCLUDE_KEYWORDS", ""))
    parser.add_argument("--exclude-keywords", default=os.environ.get("WEBFLOW_WATCH_EXCLUDE_KEYWORDS", ""))
    parser.add_argument("--pricing", default=os.environ.get("WEBFLOW_WATCH_PRICING", "all"))
    parser.add_argument("--min-price", default=os.environ.get("WEBFLOW_WATCH_MIN_PRICE", "0"))
    parser.add_argument("--max-price", default=os.environ.get("WEBFLOW_WATCH_MAX_PRICE", "0"))
    parser.add_argument("--retention-days", default=env_int("WEBFLOW_WATCH_RETENTION_DAYS", 30))
    parser.add_argument("--state-file", default=os.environ.get("WEBFLOW_WATCH_STATE_FILE", "webflow-templates-state.json"))
    parser.add_argument("--output", default=os.environ.get("WEBFLOW_WATCH_OUTPUT_PATH", "webflow-template-changes.json"))
    parser.add_argument("--csv-output", default=os.environ.get("WEBFLOW_WATCH_CSV_PATH", "webflow-template-changes.csv"))
    parser.add_argument("--digest-output", default=os.environ.get("WEBFLOW_WATCH_DIGEST_PATH", "webflow-template-digest.txt"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("WEBFLOW_WATCH_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--now", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()

    try:
        payload = build_input(search_urls=args.search_urls, max_results=args.max_results)
        settings = build_settings(
            include_keywords=args.include_keywords,
            exclude_keywords=args.exclude_keywords,
            pricing=args.pricing,
            min_price=args.min_price,
            max_price=args.max_price,
            retention_days=args.retention_days,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    key = watch_key(payload, settings)

    if args.dry_run:
        print(json.dumps({
            "input": payload,
            "settings": settings,
            "watch_key": key,
            "state_file": args.state_file,
            "endpoint": args.endpoint,
        }, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    fetched_at = clean(args.now) or iso_now()
    try:
        response = request_rows(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    raw_rows = valid_rows(response)
    templates = parse_templates(response, fetched_at)
    filtered = [row for row in templates if matches_filters(row, settings)]
    raw_keys = {template_key_of(row) for row in raw_rows}
    complete = is_complete(raw_rows, payload)
    state = load_state(args.state_file)
    changes, next_state = detect_changes(
        filtered,
        state,
        watch=key,
        raw_count=len(raw_rows),
        raw_keys=raw_keys,
        complete=complete,
        settings=settings,
        fetched_at=fetched_at,
    )
    save_state(args.state_file, next_state)
    digest = format_digest(changes)
    write_outputs(
        changes,
        digest,
        output_path=args.output,
        csv_path=args.csv_output,
        digest_path=args.digest_output,
    )
    counts = change_counts(changes)
    write_github_output(args.github_output, {
        "count": len(changes),
        "new_count": counts["new"],
        "price_changed_count": counts["price_changed"],
        "removed_count": counts["removed"],
        "watch_key": key,
        "output_path": args.output,
        "csv_path": args.csv_output,
        "digest_path": args.digest_output,
        "state_path": args.state_file,
        "digest": digest,
    })
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
