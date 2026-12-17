"""Shared RSS 2.0 feed generator for Italian municipal and regional portals."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
import sys
import time
from urllib.parse import urljoin, urlparse, urlunparse

import requests
import rfeed


class ApiPrefix(str, Enum):
    """Supported Plone REST API URL path prefixes."""

    PLUS_API = "/++api++"
    API = "/api"


class SourceMode(str, Enum):
    """Backend extraction modes supported for municipal portals."""

    AUTO = "auto"
    PLONE_API = "plone_api"
    BOOTSTRAP_HTML = "bootstrap_html"


class NonRetryableHttpError(RuntimeError):
    """Raised when an HTTP response fails permanently or returns non-JSON content."""


FEED_TITLE_PREFIX = "Novità"
FEED_LANGUAGE = "it"
OUTPUT_ENCODING = "utf-8"
HTML_PARSER = "html.parser"

REQUEST_TIMEOUT_SECONDS = 30
MAX_FETCH_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2
DEFAULT_MAX_ITEMS = 30
SAMPLE_TITLE_COUNT = 3
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVER_ERROR_MIN = 500

DEFAULT_PORTAL_TYPES = ("News Item",)
DEFAULT_API_PREFIX_ORDER = (ApiPrefix.PLUS_API, ApiPrefix.API)
METADATA_FIELDS = ("effective", "Date")
SEARCH_ENDPOINT = "@search"
SORT_FIELD = "effective"
SORT_ORDER = "descending"

JSON_ACCEPT_HEADER = "application/json"
HTML_ACCEPT_HEADER = "text/html,application/xhtml+xml"
USER_AGENT = "pyRSS-FeedGenerator/2.0"
HEADER_ACCEPT = "Accept"
HEADER_USER_AGENT = "User-Agent"

PARAM_PORTAL_TYPE = "portal_type"
PARAM_SORT_ON = "sort_on"
PARAM_SORT_ORDER = "sort_order"
PARAM_BATCH_SIZE = "b_size"
PARAM_METADATA_FIELDS = "metadata_fields"
PARAM_PATH_QUERY = "path.query"

KEY_ITEMS = "items"
KEY_ID = "@id"
KEY_TITLE = "title"
KEY_DESCRIPTION = "description"
KEY_EFFECTIVE = "effective"
KEY_DATE = "Date"

SELECTOR_CARD = ".card"
SELECTOR_CARD_TITLE = ".card-title"
SELECTOR_CARD_TEXT = ".card-text"
TAG_LINK = "a"
TAG_TIME = "time"
ATTR_HREF = "href"
ATTR_DATETIME = "datetime"
SKELETON_PLACEHOLDER = "-"

UTC_Z_SUFFIX = "Z"
UTC_OFFSET_SUFFIX = "+00:00"
ROOT_PATH = "/"
EMPTY_STRING = ""


@dataclass(frozen=True)
class FeedConfig:
    """Configuration describing a portal source and its RSS feed metadata."""

    default_url: str
    default_feed_title: str
    slug: str = EMPTY_STRING
    language: str = FEED_LANGUAGE
    portal_types: tuple[str, ...] = DEFAULT_PORTAL_TYPES
    api_prefix_order: tuple[ApiPrefix, ...] = DEFAULT_API_PREFIX_ORDER
    max_items: int = DEFAULT_MAX_ITEMS
    path_query: str | None = None
    mode: SourceMode = SourceMode.AUTO


@dataclass(frozen=True)
class FeedGenerationResult:
    """Result returned after fetching and serializing a feed."""

    rss_xml: str
    item_count: int
    source_mode: SourceMode
    matched_api_prefix: ApiPrefix | None
    sample_titles: tuple[str, ...]


def parse_pub_date(raw_date: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp and normalize aware datetimes to UTC for rfeed."""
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


def is_retryable_status(status_code: int) -> bool:
    """Return True when an HTTP status code warrants a transient retry."""
    if status_code == HTTP_TOO_MANY_REQUESTS:
        return True

    return status_code >= HTTP_SERVER_ERROR_MIN


def request_with_retries(
    url: str,
    headers: dict[str, str],
    params: dict[str, str | int | list[str]] | None = None,
) -> requests.Response:
    """Perform a GET request, retrying only transient network, 429, or 5xx errors."""
    last_error: requests.RequestException | None = None

    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            response = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.ok:
                return response

            if not is_retryable_status(response.status_code):
                raise NonRetryableHttpError(
                    f"HTTP {response.status_code} from {response.url}"
                )

            response.raise_for_status()
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_FETCH_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)

    raise RuntimeError(f"Request failed after {MAX_FETCH_ATTEMPTS} attempts: {url}") from last_error


def fetch_plone_json(
    api_url: str,
    params: dict[str, str | int | list[str]],
    headers: dict[str, str],
) -> dict:
    """Fetch and decode JSON from a Plone REST API endpoint."""
    response = request_with_retries(api_url, headers=headers, params=params)

    try:
        payload = response.json()
    except ValueError as exc:
        raise NonRetryableHttpError(f"Non-JSON response from {response.url}") from exc

    if not isinstance(payload, dict):
        raise NonRetryableHttpError(f"Unexpected JSON payload type from {response.url}")

    return payload


def fetch_plone_items(page_url: str, config: FeedConfig) -> tuple[list[rfeed.Item], ApiPrefix]:
    """Query Plone REST API prefixes in order and convert results into RSS items."""
    parsed = urlparse(page_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    params: dict[str, str | int | list[str]] = {
        PARAM_PORTAL_TYPE: list(config.portal_types),
        PARAM_SORT_ON: SORT_FIELD,
        PARAM_SORT_ORDER: SORT_ORDER,
        PARAM_BATCH_SIZE: config.max_items,
        PARAM_METADATA_FIELDS: list(METADATA_FIELDS),
    }

    if config.path_query:
        params[PARAM_PATH_QUERY] = config.path_query

    headers = {
        HEADER_ACCEPT: JSON_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }

    last_error: Exception | None = None

    # Try each configured prefix in order; non-retryable 404/HTML responses fall back immediately.
    for prefix in config.api_prefix_order:
        api_url = f"{base_url}{prefix.value}{ROOT_PATH}{SEARCH_ENDPOINT}"
        try:
            payload = fetch_plone_json(api_url, params, headers)
            items = build_plone_rss_items(payload, config.api_prefix_order)
            return items, prefix
        except (NonRetryableHttpError, RuntimeError) as exc:
            last_error = exc
            continue

    raise RuntimeError(f"Failed to fetch Plone search API for {page_url}") from last_error


def build_plone_rss_items(payload: dict, prefixes: tuple[ApiPrefix, ...]) -> list[rfeed.Item]:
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
                description=entry.get(KEY_DESCRIPTION) or EMPTY_STRING,
                guid=rfeed.Guid(public_link),
                pubDate=parse_pub_date(raw_date),
            )
        )

    return items


def build_card_item(
    title_node,
    text_node,
    time_node,
    page_url: str,
) -> rfeed.Item | None:
    """Extract one RSS item from Bootstrap Italia card title/text/time nodes."""
    if title_node is None:
        return None

    anchor = title_node.find(TAG_LINK)
    if anchor is None:
        return None

    href = anchor.get(ATTR_HREF)
    title_text = anchor.get_text(" ", strip=True)
    if not href or not title_text or title_text == SKELETON_PLACEHOLDER:
        return None

    full_link = urljoin(page_url, href)
    description = text_node.get_text(" ", strip=True) if text_node is not None else EMPTY_STRING
    raw_date = time_node.get(ATTR_DATETIME) if time_node is not None else None

    return rfeed.Item(
        title=title_text,
        link=full_link,
        description=description,
        guid=rfeed.Guid(full_link),
        pubDate=parse_pub_date(raw_date),
    )


def parse_bootstrap_html(html_text: str, page_url: str, max_items: int) -> list[rfeed.Item]:
    """Parse server-rendered Bootstrap Italia cards into RSS items."""
    # Lazy import keeps Plone-only environments functional without BeautifulSoup installed.
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text, HTML_PARSER)
    items: list[rfeed.Item] = []

    cards = soup.select(SELECTOR_CARD)
    if cards:
        for card in cards:
            item = build_card_item(
                card.select_one(SELECTOR_CARD_TITLE),
                card.select_one(SELECTOR_CARD_TEXT),
                card.find(TAG_TIME),
                page_url,
            )
            if item is None:
                continue

            items.append(item)
            if len(items) >= max_items:
                return items

        return items

    # Fall back to pairing flat .card-title / .card-text lists if no .card wrappers exist.
    titles = soup.select(SELECTOR_CARD_TITLE)
    descriptions = soup.select(SELECTOR_CARD_TEXT)
    for index, title_node in enumerate(titles):
        text_node = descriptions[index] if index < len(descriptions) else None
        item = build_card_item(title_node, text_node, None, page_url)
        if item is None:
            continue

        items.append(item)
        if len(items) >= max_items:
            return items

    return items


def fetch_bootstrap_html_items(page_url: str, config: FeedConfig) -> list[rfeed.Item]:
    """Fetch a server-rendered Bootstrap Italia page and extract card items."""
    headers = {
        HEADER_ACCEPT: HTML_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }
    response = request_with_retries(page_url, headers=headers)
    return parse_bootstrap_html(response.text, page_url, config.max_items)


def serialize_rss(config: FeedConfig, page_url: str, items: list[rfeed.Item]) -> str:
    """Serialize a list of rfeed Items into an RSS 2.0 XML string."""
    feed_title = build_feed_title(page_url, config)
    feed = rfeed.Feed(
        title=feed_title,
        description=feed_title,
        language=config.language,
        items=items,
        link=page_url,
    )
    return feed.rss()


def fetch_items_for_mode(
    config: FeedConfig,
    page_url: str,
) -> tuple[list[rfeed.Item], SourceMode, ApiPrefix | None]:
    """Fetch feed items using the configured extraction mode."""
    if config.mode == SourceMode.PLONE_API:
        items, prefix = fetch_plone_items(page_url, config)
        return items, SourceMode.PLONE_API, prefix

    if config.mode == SourceMode.BOOTSTRAP_HTML:
        items = fetch_bootstrap_html_items(page_url, config)
        return items, SourceMode.BOOTSTRAP_HTML, None

    # Auto mode prefers the Plone REST API and falls back to Bootstrap Italia HTML if needed.
    plone_error: Exception | None = None
    try:
        items, prefix = fetch_plone_items(page_url, config)
        if items:
            return items, SourceMode.PLONE_API, prefix
    except Exception as exc:
        plone_error = exc

    try:
        html_items = fetch_bootstrap_html_items(page_url, config)
    except Exception as html_exc:
        if plone_error is not None:
            raise RuntimeError(
                f"Both Plone API and HTML scraping failed for {page_url}"
            ) from plone_error
        raise RuntimeError(f"HTML scraping failed for {page_url}") from html_exc

    if html_items:
        return html_items, SourceMode.BOOTSTRAP_HTML, None

    raise RuntimeError(f"No items found at {page_url} using Plone API or Bootstrap HTML")


def generate_feed_result(config: FeedConfig, page_url: str) -> FeedGenerationResult:
    """Fetch items and build a complete FeedGenerationResult."""
    items, detected_mode, matched_prefix = fetch_items_for_mode(config, page_url)
    rss_xml = serialize_rss(config, page_url, items)
    sample_titles = tuple(item.title for item in items[:SAMPLE_TITLE_COUNT] if item.title)

    return FeedGenerationResult(
        rss_xml=rss_xml,
        item_count=len(items),
        source_mode=detected_mode,
        matched_api_prefix=matched_prefix,
        sample_titles=sample_titles,
    )


def generate_rss(config: FeedConfig, page_url: str) -> str:
    """Fetch items from the configured source and serialize them as RSS 2.0 XML."""
    return generate_feed_result(config, page_url).rss_xml


def parse_args(config: FeedConfig) -> argparse.Namespace:
    """Parse CLI arguments while staying compatible with positional URL invocations."""
    parser = argparse.ArgumentParser(description=config.default_feed_title)
    parser.add_argument(
        "url",
        nargs="?",
        default=config.default_url,
        help="Optional portal news page URL to query instead of the default.",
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
