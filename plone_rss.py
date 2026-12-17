"""Shared Plone REST API RSS feed generator for municipal and regional news sites."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
import sys
import time
from urllib.parse import urlparse, urlunparse

import requests
import rfeed


class ApiPrefix(str, Enum):
    """Supported Plone REST API URL path prefixes."""

    API = "/api"
    PLUS_API = "/++api++"


@dataclass(frozen=True)
class FeedConfig:
    """Configuration describing a Plone news source and its default feed metadata."""

    default_url: str
    default_feed_title: str
    portal_types: tuple[str, ...]
    api_prefix_order: tuple[ApiPrefix, ...]


FEED_TITLE_PREFIX = "Novità"
FEED_LANGUAGE = "it"
OUTPUT_ENCODING = "utf-8"

REQUEST_TIMEOUT_SECONDS = 30
MAX_FETCH_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2
MAX_ITEMS = 30

METADATA_FIELDS = ("effective", "Date")
SEARCH_ENDPOINT = "@search"
SORT_FIELD = "effective"
SORT_ORDER = "descending"

JSON_ACCEPT_HEADER = "application/json"
USER_AGENT = "pyRSS-Plone-FeedGenerator/1.0"
HEADER_ACCEPT = "Accept"
HEADER_USER_AGENT = "User-Agent"

PARAM_PORTAL_TYPE = "portal_type"
PARAM_SORT_ON = "sort_on"
PARAM_SORT_ORDER = "sort_order"
PARAM_BATCH_SIZE = "b_size"
PARAM_METADATA_FIELDS = "metadata_fields"

KEY_ITEMS = "items"
KEY_ID = "@id"
KEY_TITLE = "title"
KEY_DESCRIPTION = "description"
KEY_EFFECTIVE = "effective"
KEY_DATE = "Date"

UTC_Z_SUFFIX = "Z"
UTC_OFFSET_SUFFIX = "+00:00"
ROOT_PATH = "/"


def parse_pub_date(raw_date: str | None) -> datetime | None:
    """Parse an ISO-8601 Plone timestamp and normalize it to UTC for rfeed."""
    if not raw_date:
        return None

    # Python 3.10 fromisoformat does not accept a trailing 'Z', so normalize it first.
    normalized = raw_date.strip()
    if normalized.endswith(UTC_Z_SUFFIX):
        normalized = normalized[:-1] + UTC_OFFSET_SUFFIX

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None

    # rfeed formats pubDate with a literal GMT suffix, so convert aware timestamps to UTC.
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc)

    return parsed


def strip_api_prefix(item_url: str, prefixes: tuple[ApiPrefix, ...]) -> str:
    """Remove Plone API prefixes from an item URL so links point to the public page."""
    parsed = urlparse(item_url)

    for prefix in prefixes:
        prefix_slash = f"{prefix.value}{ROOT_PATH}"
        if parsed.path.startswith(prefix_slash):
            clean_path = parsed.path[len(prefix.value):]
            return urlunparse(parsed._replace(path=clean_path))

        if parsed.path == prefix.value:
            return urlunparse(parsed._replace(path=ROOT_PATH))

    return item_url


def build_feed_title(page_url: str, config: FeedConfig) -> str:
    """Return the configured title for the default host or derive one for custom URLs."""
    default_host = urlparse(config.default_url).netloc
    parsed = urlparse(page_url)
    if parsed.netloc == default_host:
        return config.default_feed_title

    return f"{FEED_TITLE_PREFIX} {parsed.netloc}"


def fetch_with_retries(
    api_url: str,
    params: dict[str, str | int | list[str]],
    headers: dict[str, str],
) -> dict:
    """Perform a GET request with bounded retries for transient network or 5xx errors."""
    last_error: requests.RequestException | None = None

    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            response = requests.get(
                api_url,
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_FETCH_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)

    raise RuntimeError(f"Request failed after {MAX_FETCH_ATTEMPTS} attempts: {api_url}") from last_error


def fetch_search_payload(page_url: str, config: FeedConfig) -> dict:
    """Fetch news JSON from the Plone search endpoint, trying fallback prefixes if needed."""
    parsed = urlparse(page_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    params: dict[str, str | int | list[str]] = {
        PARAM_PORTAL_TYPE: list(config.portal_types),
        PARAM_SORT_ON: SORT_FIELD,
        PARAM_SORT_ORDER: SORT_ORDER,
        PARAM_BATCH_SIZE: MAX_ITEMS,
        PARAM_METADATA_FIELDS: list(METADATA_FIELDS),
    }
    headers = {
        HEADER_ACCEPT: JSON_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }

    last_error: Exception | None = None

    # Try the configured primary API prefix first, falling back only on HTTP/request errors.
    for prefix in config.api_prefix_order:
        api_url = f"{base_url}{prefix.value}{ROOT_PATH}{SEARCH_ENDPOINT}"
        try:
            return fetch_with_retries(api_url, params, headers)
        except RuntimeError as exc:
            last_error = exc
            continue

    raise RuntimeError(f"Failed to fetch Plone search API for {page_url}") from last_error


def build_rss_items(payload: dict, prefixes: tuple[ApiPrefix, ...]) -> list[rfeed.Item]:
    """Convert Plone search result entries into rfeed Item objects."""
    items: list[rfeed.Item] = []

    for entry in payload.get(KEY_ITEMS, []):
        raw_link = entry.get(KEY_ID)
        title = entry.get(KEY_TITLE)
        if not raw_link or not title:
            continue

        public_link = strip_api_prefix(raw_link, prefixes)
        raw_date = entry.get(KEY_EFFECTIVE) or entry.get(KEY_DATE)

        items.append(
            rfeed.Item(
                title=title,
                link=public_link,
                description=entry.get(KEY_DESCRIPTION) or "",
                guid=rfeed.Guid(public_link),
                pubDate=parse_pub_date(raw_date),
            )
        )

    return items


def generate_rss(config: FeedConfig, page_url: str) -> str:
    """Fetch news items from Plone and serialize them as an RSS 2.0 XML string."""
    payload = fetch_search_payload(page_url, config)
    items = build_rss_items(payload, config.api_prefix_order)
    feed_title = build_feed_title(page_url, config)

    feed = rfeed.Feed(
        title=feed_title,
        description=feed_title,
        language=FEED_LANGUAGE,
        items=items,
        link=page_url,
    )
    return feed.rss()


def parse_args(config: FeedConfig) -> argparse.Namespace:
    """Parse CLI arguments while staying compatible with positional URL invocations."""
    parser = argparse.ArgumentParser(description=config.default_feed_title)
    parser.add_argument(
        "url",
        nargs="?",
        default=config.default_url,
        help="Optional Plone news page URL to query instead of the default.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the generated RSS XML (UTF-8).",
    )
    return parser.parse_args()


def run_cli(config: FeedConfig) -> None:
    """Generate the RSS feed and either write it to --output or print to stdout."""
    args = parse_args(config)
    rss_xml = generate_rss(config, args.url)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rss_xml, encoding=OUTPUT_ENCODING)
        return

    # Ensure UTF-8 stdout even on CI runners or cron environments with ASCII locale.
    sys.stdout.reconfigure(encoding=OUTPUT_ENCODING)
    print(rss_xml)
