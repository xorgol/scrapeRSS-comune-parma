"""Shared RSS 2.0 feed generator for Italian municipal and regional portals."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from enum import Enum
import html
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, quote, urljoin, urlparse, urlunparse
import xml.etree.ElementTree as ET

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
    OPENCITY_API = "opencity_api"
    MYPORTAL_API = "myportal_api"
    WP_API = "wp_api"
    BOOTSTRAP_HTML = "bootstrap_html"
    HALLEY_ALBO = "halley_albo"
    NATIVE_RSS = "native_rss"


class NonRetryableHttpError(RuntimeError):
    """Raised when an HTTP response fails permanently or returns non-JSON content."""


FEED_TITLE_PREFIX = "Novità"
FEED_LANGUAGE = "it"
DEFAULT_REGION = "Emilia-Romagna"
OUTPUT_ENCODING = "utf-8"
HTML_PARSER = "html.parser"

REQUEST_TIMEOUT_SECONDS = 30
# Fail fast on hosts that silently drop connections (e.g. geo-blocked portals).
CONNECT_TIMEOUT_SECONDS = 6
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

OPENCITY_SEARCH_PREFIX = "/api/opendata/v2/content/search/"
OPENCITY_OBJECT_PREFIX = "/openpa/object/"
OPENCITY_NODE_PREFIX = "/content/view/full/"
OPENCITY_DEFAULT_LANG = "ita-IT"
OPENCITY_QUERY_TEMPLATE = "classes [article] sort [published=>desc] limit {limit}"

MYPORTAL_TENANT_PATTERN = re.compile(r"/tenants/([A-Za-z0-9_-]+)/")
MYPORTAL_PREFIX = "/myportal/"
MYPORTAL_CONTENT_SUFFIX = "/api/content"
MYPORTAL_DEFAULT_TYPES = ("rer_news", "rve_news", "pnrr_news")
MYPORTAL_PARAM_TYPE = "type"
MYPORTAL_PARAM_PAGE = "pageIndex"
MYPORTAL_PARAM_NOT_HIDDEN = "onlyNotHidden"
MYPORTAL_PARAM_SORT_BY = "sortBy"
MYPORTAL_PARAM_DESC = "desc"
MYPORTAL_SORT_FIELD = "firstPublishedAt"
MYPORTAL_TRUE = "true"
MYPORTAL_PAGE_FIRST = 1

WP_API_PREFIX = "/wp-json/wp/v2/"
WP_DEFAULT_ENDPOINTS = ("posts", "news", "comunicato_stampa")
WP_PARAM_PER_PAGE = "per_page"
WP_KEY_RENDERED = "rendered"
WP_KEY_EXCERPT = "excerpt"
WP_KEY_DATE_GMT = "date_gmt"
WP_KEY_DATE = "date"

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

KEY_SEARCH_HITS = "searchHits"
KEY_METADATA = "metadata"
KEY_DATA = "data"
KEY_NAME = "name"
KEY_PUBLISHED = "published"
KEY_OBJECT_ID = "id"
KEY_MAIN_NODE_ID = "mainNodeId"
KEY_ABSTRACT = "abstract"

# Bootstrap Italia 1.x uses .card*, 2.x uses <article class="it-card"> with .it-card-*.
SELECTOR_CARD = ".card, .it-card"
SELECTOR_CARD_TITLE = ".card-title, .it-card-title"
SELECTOR_DESIGN_COMUNI_TITLE = (
    "h3.title-small-semi-bold-big, h4.title-small-semi-bold-big, "
    ".cmp-list-card-img__body-title, .card__title, h3.text-break"
)
SELECTOR_CARD_TEXT = ".card-text, .it-card-text"
SELECTOR_CARD_DESCRIPTION = ".card-description, .cmp-list-card-img__body-description"
SELECTOR_CARD_DATE = ".data"
SELECTOR_CARD_CALENDAR = ".card-calendar"
SELECTOR_CATEGORY_TOP = ".category-top"
CATEGORY_FILTER_QUERY_KEY = "tipo"
MIN_DATED_ITEMS_FOR_SORT = 2
FUTURE_DATE_GRACE_DAYS = 1
TAG_LINK = "a"
TAG_TIME = "time"
ATTR_HREF = "href"
ATTR_DATETIME = "datetime"
SKELETON_PLACEHOLDER = "-"

TWO_DIGIT_YEAR_THRESHOLD = 100
CENTURY_BASE_YEAR = 2000
ITALIAN_MONTHS = {
    "gen": 1,
    "gennaio": 1,
    "feb": 2,
    "febbraio": 2,
    "mar": 3,
    "marzo": 3,
    "apr": 4,
    "aprile": 4,
    "mag": 5,
    "maggio": 5,
    "giu": 6,
    "giugno": 6,
    "lug": 7,
    "luglio": 7,
    "ago": 8,
    "agosto": 8,
    "set": 9,
    "settembre": 9,
    "ott": 10,
    "ottobre": 10,
    "nov": 11,
    "novembre": 11,
    "dic": 12,
    "dicembre": 12,
}

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
WHITESPACE_PATTERN = re.compile(r"\s+")
XML_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
ITALIAN_DATE_PATTERN = re.compile(r"\b(\d{2})[-/](\d{2})[-/](\d{4})\b")
ITALIAN_TEXT_DATE_PATTERN = re.compile(r"\b(\d{1,2})\s+([a-z]{3,9})\s+(\d{2,4})\b", re.IGNORECASE)
META_CHARSET_UTF8_PATTERN = re.compile(rb'<meta[^>]+charset=["\']?\s*utf-8', re.IGNORECASE)

BROKEN_APOSTROPHE_CHAR = "\x19"
ASCII_APOSTROPHE = "'"
UTF8_ENCODING = "utf-8"
LATIN1_ENCODING = "iso-8859-1"
HEADER_SNIFF_BYTES = 4096
MAX_PREVIEW_DESCRIPTION_CHARS = 420
ELLIPSIS_SUFFIX = "..."

XML_TAG_ITEM = "item"
XML_TAG_ENTRY = "entry"
XML_TAG_TITLE = "title"
XML_TAG_LINK = "link"
XML_TAG_GUID = "guid"
XML_TAG_DESCRIPTION = "description"
XML_TAG_SUMMARY = "summary"
XML_TAG_CONTENT = "content"
XML_TAG_PUB_DATE = "pubdate"
XML_TAG_PUBLISHED = "published"
XML_TAG_UPDATED = "updated"
XML_TAG_DATE = "date"
ATOM_REL_ATTR = "rel"
ATOM_REL_ALTERNATE = "alternate"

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
    province: str = EMPTY_STRING
    region: str = DEFAULT_REGION
    language: str = FEED_LANGUAGE
    portal_types: tuple[str, ...] = DEFAULT_PORTAL_TYPES
    api_prefix_order: tuple[ApiPrefix, ...] = DEFAULT_API_PREFIX_ORDER
    max_items: int = DEFAULT_MAX_ITEMS
    path_query: str | None = None
    mode: SourceMode = SourceMode.AUTO
    feed_url: str | None = None
    tenant: str | None = None
    wp_endpoint: str | None = None
    geo_restricted: bool = False
    cms: str | None = None


@dataclass(frozen=True)
class NormalizedItem:
    """Normalized news entry used for both RSS generation and the static JSON viewer."""

    title: str
    link: str
    description: str
    pub_date: datetime | None = None


@dataclass(frozen=True)
class FeedGenerationResult:
    """Result returned after fetching and serializing a feed."""

    rss_xml: str
    item_count: int
    source_mode: SourceMode
    matched_api_prefix: ApiPrefix | None
    sample_titles: tuple[str, ...]
    items: tuple[NormalizedItem, ...] = ()
    matched_tenant: str | None = None
    matched_wp_endpoint: str | None = None


def sanitize_xml_text(raw_text: str) -> str:
    """Normalize broken Windows/CP1252 apostrophes and strip illegal XML 1.0 chars."""
    if not raw_text:
        return EMPTY_STRING

    cleaned = raw_text.replace(BROKEN_APOSTROPHE_CHAR, ASCII_APOSTROPHE)
    return XML_CONTROL_CHAR_PATTERN.sub(EMPTY_STRING, cleaned)


def decode_html_response(response: requests.Response) -> str:
    """Decode HTML as UTF-8 when headers default to ISO-8859-1 on UTF-8 pages."""
    reported = (response.encoding or EMPTY_STRING).lower()
    if not reported or reported == LATIN1_ENCODING:
        head_bytes = response.content[:HEADER_SNIFF_BYTES]
        apparent = (response.apparent_encoding or EMPTY_STRING).lower()
        if META_CHARSET_UTF8_PATTERN.search(head_bytes) or apparent == UTF8_ENCODING:
            return response.content.decode(UTF8_ENCODING, errors="replace")

    return response.text


def parse_italian_date(raw_text: str | None) -> datetime | None:
    """Parse numeric or Italian-month dates into UTC midnight datetimes."""
    if not raw_text:
        return None

    # Prefer DD-MM-YYYY / DD/MM/YYYY before falling back to short month names.
    match = ITALIAN_DATE_PATTERN.search(raw_text)
    if match is not None:
        day, month, year = (int(part) for part in match.groups())
        try:
            return datetime(year, month, day, tzinfo=timezone.utc)
        except ValueError:
            return None

    # Design Comuni Italia WordPress themes format dates as "17 DIC 26".
    text_match = ITALIAN_TEXT_DATE_PATTERN.search(raw_text)
    if text_match is None:
        return None

    day_str, month_name, year_str = text_match.groups()
    month = ITALIAN_MONTHS.get(month_name.lower())
    if month is None:
        return None

    year = int(year_str)
    if year < TWO_DIGIT_YEAR_THRESHOLD:
        year += CENTURY_BASE_YEAR

    try:
        return datetime(year, month, int(day_str), tzinfo=timezone.utc)
    except ValueError:
        return None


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

    # Date-only values (e.g. datetime="2018-01-31") are naive: treat them as UTC
    # so they can be sorted alongside timezone-aware dates.
    return parsed.replace(tzinfo=timezone.utc)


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


GEO_PROXY_ENV = "EU_PROXY_URL"
_GEO_RESTRICTED_HOSTS: set[str] = set()


class GeoRestrictedError(NonRetryableHttpError):
    """Raised when a geo-restricted host is requested without a proxy configured."""


def register_geo_restricted_urls(urls: list[str]) -> None:
    """Mark the hosts of these URLs as reachable only through the EU proxy."""
    for url in urls:
        host = (urlparse(url).hostname or EMPTY_STRING).lower()
        if host:
            _GEO_RESTRICTED_HOSTS.add(host)


def is_geo_restricted_url(url: str) -> bool:
    """Return True when the URL's host was registered as geo-restricted."""
    return (urlparse(url).hostname or EMPTY_STRING).lower() in _GEO_RESTRICTED_HOSTS


def geo_proxies_for_url(url: str) -> dict[str, str] | None:
    """Return requests proxies for geo-restricted hosts, or None for direct access.

    Raises GeoRestrictedError when the host is restricted but no proxy is set,
    so the caller skips straight to its fallback instead of waiting on timeouts.
    """
    if not is_geo_restricted_url(url):
        return None

    proxy_url = os.environ.get(GEO_PROXY_ENV, EMPTY_STRING).strip()
    if not proxy_url:
        raise GeoRestrictedError(
            f"Geo-restricted host and {GEO_PROXY_ENV} is not set: {url}"
        )

    return {"http": proxy_url, "https": proxy_url}


def request_with_retries(
    url: str,
    headers: dict[str, str],
    params: dict[str, str | int | list[str]] | None = None,
    timeout_seconds: int = REQUEST_TIMEOUT_SECONDS,
) -> requests.Response:
    """Perform a GET request, retrying only transient network, 429, or 5xx errors."""
    last_error: requests.RequestException | None = None
    proxies = geo_proxies_for_url(url)

    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            response = requests.get(
                url,
                params=params,
                headers=headers,
                timeout=(min(CONNECT_TIMEOUT_SECONDS, timeout_seconds), timeout_seconds),
                proxies=proxies,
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


def fetch_json_endpoint(
    api_url: str,
    headers: dict[str, str],
    params: dict[str, str | int | list[str]] | None = None,
) -> dict:
    """Fetch and decode a JSON dictionary response from an HTTP endpoint."""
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
            payload = fetch_json_endpoint(api_url, headers=headers, params=params)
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
        clean_title = sanitize_xml_text(str(title))
        clean_desc = sanitize_xml_text(str(entry.get(KEY_DESCRIPTION) or EMPTY_STRING))

        items.append(
            rfeed.Item(
                title=clean_title,
                link=public_link,
                description=clean_desc,
                guid=rfeed.Guid(public_link),
                pubDate=parse_pub_date(raw_date),
            )
        )

    return items


def extract_localized_dict(data_map: object) -> dict:
    """Pick the Italian translation block from an OpenCity payload, or the first available."""
    if not isinstance(data_map, dict) or not data_map:
        return {}

    if isinstance(data_map.get(OPENCITY_DEFAULT_LANG), dict):
        return data_map[OPENCITY_DEFAULT_LANG]

    for value in data_map.values():
        if isinstance(value, dict):
            return value

    return {}


def extract_localized_text(value_map: object) -> str:
    """Pick a localized string from an OpenCity metadata dictionary."""
    if isinstance(value_map, str):
        return value_map.strip()

    if not isinstance(value_map, dict):
        return EMPTY_STRING

    preferred = value_map.get(OPENCITY_DEFAULT_LANG)
    if isinstance(preferred, str) and preferred.strip():
        return preferred.strip()

    for candidate in value_map.values():
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()

    return EMPTY_STRING


def clean_html_fragment(raw_text: object) -> str:
    """Strip inline HTML tags and normalize whitespace for RSS descriptions."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        return EMPTY_STRING

    no_tags = HTML_TAG_PATTERN.sub(" ", raw_text)
    return WHITESPACE_PATTERN.sub(" ", no_tags).strip()


def build_opencity_rss_items(payload: dict, base_url: str) -> list[rfeed.Item]:
    """Convert OpenCity opendata v2 searchHits into rfeed Item objects."""
    items: list[rfeed.Item] = []

    for hit in payload.get(KEY_SEARCH_HITS, []):
        if not isinstance(hit, dict):
            continue

        metadata = hit.get(KEY_METADATA) or {}
        lang_data = extract_localized_dict(hit.get(KEY_DATA))

        title = clean_html_fragment(lang_data.get(KEY_TITLE)) or extract_localized_text(
            metadata.get(KEY_NAME)
        )
        if not title:
            continue

        object_id = metadata.get(KEY_OBJECT_ID)
        main_node_id = metadata.get(KEY_MAIN_NODE_ID)
        if object_id:
            link = f"{base_url}{OPENCITY_OBJECT_PREFIX}{object_id}"
        elif main_node_id:
            link = f"{base_url}{OPENCITY_NODE_PREFIX}{main_node_id}"
        else:
            continue

        description = sanitize_xml_text(clean_html_fragment(lang_data.get(KEY_ABSTRACT)))
        clean_title = sanitize_xml_text(title)
        pub_date = parse_pub_date(metadata.get(KEY_PUBLISHED))

        items.append(
            rfeed.Item(
                title=clean_title,
                link=link,
                description=description,
                guid=rfeed.Guid(link),
                pubDate=pub_date,
            )
        )

    return items


def fetch_opencity_items(page_url: str, config: FeedConfig) -> list[rfeed.Item]:
    """Query an OpenCity Italia / OpenPA v2 search endpoint for recent articles."""
    parsed = urlparse(page_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    query_str = OPENCITY_QUERY_TEMPLATE.format(limit=config.max_items)
    api_url = f"{base_url}{OPENCITY_SEARCH_PREFIX}{quote(query_str, safe=EMPTY_STRING)}"
    headers = {
        HEADER_ACCEPT: JSON_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }

    payload = fetch_json_endpoint(api_url, headers=headers)
    return build_opencity_rss_items(payload, base_url)


def is_category_filter_link(full_link: str, page_url: str) -> bool:
    """Return True if link merely filters the current page by ?tipo= category."""
    parsed_link = urlparse(full_link)
    parsed_page = urlparse(page_url)

    same_host = parsed_link.netloc.lower() == parsed_page.netloc.lower()
    same_path = parsed_link.path.rstrip("/") == parsed_page.path.rstrip("/")
    if not (same_host and same_path):
        return False

    return CATEGORY_FILTER_QUERY_KEY in parse_qs(parsed_link.query)


def extract_card_anchor_and_title(title_node) -> tuple[object | None, str]:
    """Resolve the link element and title text across Bootstrap card variants."""
    if title_node is None:
        return None, EMPTY_STRING

    # Variant 1: <a class="card-title">Title</a> (e.g., Comune di Ferrara).
    if title_node.name == TAG_LINK:
        return title_node, sanitize_xml_text(title_node.get_text(" ", strip=True))

    # Variant 2: <h3 class="card-title"><a href="...">Title</a></h3>.
    child_anchor = title_node.find(TAG_LINK)
    if child_anchor is not None:
        return child_anchor, sanitize_xml_text(child_anchor.get_text(" ", strip=True))

    # Variant 3: <a href="..."><h3 class="card-title">Title</h3></a>.
    parent_anchor = title_node.find_parent(TAG_LINK)
    if parent_anchor is not None:
        return parent_anchor, sanitize_xml_text(title_node.get_text(" ", strip=True))

    return None, EMPTY_STRING


def sort_items_newest_first(items: list[rfeed.Item]) -> list[rfeed.Item]:
    """Sort card items newest-first when dated, keeping future typos after current news."""
    dated_items = [item for item in items if item.pubDate is not None]
    if len(dated_items) < MIN_DATED_ITEMS_FOR_SORT:
        return items

    max_date = datetime.now(timezone.utc) + timedelta(days=FUTURE_DATE_GRACE_DAYS)
    current_items = [item for item in dated_items if item.pubDate <= max_date]
    future_items = [item for item in dated_items if item.pubDate > max_date]
    undated_items = [item for item in items if item.pubDate is None]

    current_items.sort(key=lambda item: item.pubDate.timestamp(), reverse=True)
    future_items.sort(key=lambda item: item.pubDate.timestamp())
    return current_items + future_items + undated_items


def build_card_item(
    title_node,
    text_node,
    time_node,
    page_url: str,
    fallback_date_node=None,
) -> rfeed.Item | None:
    """Extract one RSS item from Bootstrap Italia card title/text/date nodes."""
    anchor, title_text = extract_card_anchor_and_title(title_node)
    if anchor is None:
        return None

    href = anchor.get(ATTR_HREF)
    if not href or not title_text or title_text == SKELETON_PLACEHOLDER:
        return None

    full_link = urljoin(page_url, href)
    if is_category_filter_link(full_link, page_url):
        return None

    description = (
        sanitize_xml_text(text_node.get_text(" ", strip=True))
        if text_node is not None
        else EMPTY_STRING
    )
    raw_date = time_node.get(ATTR_DATETIME) if time_node is not None else None
    pub_date = parse_pub_date(raw_date)
    if pub_date is None and fallback_date_node is not None:
        pub_date = parse_italian_date(fallback_date_node.get_text(" ", strip=True))

    return rfeed.Item(
        title=title_text,
        link=full_link,
        description=description,
        guid=rfeed.Guid(full_link),
        pubDate=pub_date,
    )


HALLEY_NEWS_LINK_SELECTOR = 'a[href*="mostra_news.php"]'


WEMAPP_CARD_SELECTOR = "[id^=MainContent_CardView_tccv]"
WEMAPP_TITLE_SELECTOR = ".text-truncatetitle a[href]"
WEMAPP_DESCRIPTION_SELECTOR = ".text-truncatedesc"
WEMAPP_PUBLISHED_PATTERN = re.compile(r"Pubblicat[ao] il\s*-?\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)


def parse_wemapp_cards(soup, page_url: str, max_items: int) -> list[rfeed.Item]:
    """Parse Wemapp PA (DevExpress CardView) /pageicardext/ news listings into RSS items."""
    items: list[rfeed.Item] = []
    seen_links: set[str] = set()

    for card in soup.select(WEMAPP_CARD_SELECTOR):
        anchor = card.select_one(WEMAPP_TITLE_SELECTOR)
        if anchor is None:
            continue

        title_text = sanitize_xml_text(anchor.get_text(" ", strip=True))
        full_link = urljoin(page_url, anchor.get(ATTR_HREF))
        if not title_text or full_link in seen_links:
            continue

        description_node = card.select_one(WEMAPP_DESCRIPTION_SELECTOR)
        description = (
            sanitize_xml_text(description_node.get_text(" ", strip=True))
            if description_node is not None
            else EMPTY_STRING
        )
        date_match = WEMAPP_PUBLISHED_PATTERN.search(card.get_text(" ", strip=True))
        pub_date = parse_italian_date(date_match.group(1)) if date_match else None

        seen_links.add(full_link)
        items.append(
            rfeed.Item(
                title=title_text,
                link=full_link,
                description=description,
                guid=rfeed.Guid(full_link),
                pubDate=pub_date,
            )
        )

    return sort_items_newest_first(items)[:max_items]


def parse_halley_news_html(soup, page_url: str, max_items: int) -> list[rfeed.Item]:
    """Parse Halley Informatica elenco_news.php pages into RSS items."""
    items: list[rfeed.Item] = []
    seen_links: set[str] = set()

    for anchor in soup.select(HALLEY_NEWS_LINK_SELECTOR):
        href = anchor.get(ATTR_HREF)
        title_text = sanitize_xml_text(anchor.get_text(" ", strip=True))
        if not href or not title_text:
            continue

        full_link = urljoin(page_url, href)
        if full_link in seen_links:
            continue

        container = anchor.find_parent(["div", "article", "li"])
        time_node = None
        if container is not None:
            time_node = container.find(TAG_TIME)
            if time_node is None and container.parent is not None:
                time_node = container.parent.find(TAG_TIME)

        raw_date = time_node.get(ATTR_DATETIME) if time_node is not None else None
        pub_date = parse_pub_date(raw_date)
        seen_links.add(full_link)
        items.append(
            rfeed.Item(
                title=title_text,
                link=full_link,
                description=EMPTY_STRING,
                guid=rfeed.Guid(full_link),
                pubDate=pub_date,
            )
        )

    return sort_items_newest_first(items)[:max_items]


# Halley EG "Albo pretorio" (module MC): the page posts "&F=<function>" commands to a
# per-session program whose path is published in <meta name="jb">.
HALLEY_ALBO_SESSION_PATTERN = re.compile(r'<meta\s+name="jb"\s+content="(/[^"]+)"', re.I)
HALLEY_ALBO_LIST_COMMAND = "&F=MC01"
HALLEY_ALBO_PAGE_COMMAND = "&F=PMC02&1={page}"
HALLEY_ALBO_CARD_SELECTOR = "div.cmp-card"
HALLEY_ALBO_TITLE_SELECTOR = "a[onclick*=MC02] .card-title"
HALLEY_ALBO_TOTAL_PAGES_SELECTOR = "#totalePagine"
HALLEY_ALBO_NUMBER_PATTERN = re.compile(r"Pubblicazione n\.\s*(\d+)", re.I)
HALLEY_ALBO_PERIOD_PATTERN = re.compile(
    r"Pubblicazione dal\s*(\d{1,2}-\d{1,2}-\d{4})", re.I
)
HALLEY_ALBO_SKIPPED_DETAIL_PATTERN = re.compile(
    r"^Pubblicazione n\.|^Registro generale n\.\s*0?\s*del$|^Atto n\.\s*del$|:$", re.I
)
HALLEY_ALBO_BLANK_TAIL_PATTERN = re.compile(r"\s+(?:al|del)$", re.I)
HALLEY_ALBO_TYPE_PATTERN = re.compile(r"^Tipo:\s*(.+)$", re.I)


def decode_halley_response(response: requests.Response) -> str:
    """Decode Halley EG responses: UTF-8 bodies mislabelled as ISO-8859-1."""
    try:
        return response.content.decode(UTF8_ENCODING)
    except UnicodeDecodeError:
        return response.content.decode("cp1252", errors="replace")


def parse_halley_albo(html_text: str, page_url: str) -> list[rfeed.Item]:
    """Parse one page of a Halley EG Albo Pretorio listing.

    Publications have no permalink (details live in the server session), so each
    item links to the albo page with a "#pubblicazione-<year>-<number>" fragment
    that keeps links and GUIDs unique and stable between builds.
    """
    from bs4 import BeautifulSoup

    items: list[rfeed.Item] = []
    for card in BeautifulSoup(html_text, HTML_PARSER).select(HALLEY_ALBO_CARD_SELECTOR):
        title_node = card.select_one(HALLEY_ALBO_TITLE_SELECTOR)
        card_text = " ".join(card.get_text(" ", strip=True).split())
        number = HALLEY_ALBO_NUMBER_PATTERN.search(card_text)
        period = HALLEY_ALBO_PERIOD_PATTERN.search(card_text)
        if title_node is None or number is None or period is None:
            continue
        subject = sanitize_xml_text(" ".join(title_node.get_text(" ", strip=True).split()))
        pub_date = parse_italian_date(period.group(1))
        if not subject or pub_date is None:
            continue

        details = [
            sanitize_xml_text(" ".join(span.get_text(" ", strip=True).split()))
            for span in card.select("div.row span")
        ]
        # Drop the repeated heading and tidy fields the comune left blank.
        details = [
            HALLEY_ALBO_BLANK_TAIL_PATTERN.sub(EMPTY_STRING, text).replace("n. del", "del")
            for text in details
            if not HALLEY_ALBO_SKIPPED_DETAIL_PATTERN.search(text)
        ]
        kind = next(
            (match.group(1) for text in details if (match := HALLEY_ALBO_TYPE_PATTERN.match(text))),
            EMPTY_STRING,
        )
        link = f"{page_url}#pubblicazione-{pub_date.year}-{number.group(1)}"
        items.append(
            rfeed.Item(
                title=f"{kind}: {subject}" if kind else subject,
                link=link,
                description=" · ".join([f"Pubblicazione n. {number.group(1)}", *filter(None, details)]),
                guid=rfeed.Guid(link, isPermaLink=False),
                pubDate=pub_date,
            )
        )
    return items


def fetch_halley_albo_once(page_url: str, max_items: int) -> list[rfeed.Item]:
    """Open an albo session and read listing pages until max_items or the last page."""
    from bs4 import BeautifulSoup

    with requests.Session() as session:
        session.headers[HEADER_USER_AGENT] = USER_AGENT
        session.proxies.update(geo_proxies_for_url(page_url) or {})
        timeout = (CONNECT_TIMEOUT_SECONDS, REQUEST_TIMEOUT_SECONDS)

        response = session.get(page_url, timeout=timeout)
        response.raise_for_status()
        match = HALLEY_ALBO_SESSION_PATTERN.search(decode_halley_response(response))
        if match is None:
            raise NonRetryableHttpError(f"No Halley albo session found at {page_url}")
        command_url = urljoin(response.url, match.group(1))

        def run(command: str) -> str:
            reply = session.post(
                command_url,
                data=command.encode(UTF8_ENCODING),
                headers={"Content-Type": "text/plain;charset=UTF-8"},
                timeout=timeout,
            )
            reply.raise_for_status()
            return decode_halley_response(reply)

        html_text = run(HALLEY_ALBO_LIST_COMMAND)
        total_node = BeautifulSoup(html_text, HTML_PARSER).select_one(HALLEY_ALBO_TOTAL_PAGES_SELECTOR)
        total_text = total_node.get_text(strip=True) if total_node is not None else EMPTY_STRING
        total_pages = int(total_text) if total_text.isdigit() else 1

        by_link = {item.link: item for item in parse_halley_albo(html_text, page_url)}
        for page in range(2, total_pages + 1):
            if len(by_link) >= max_items:
                break
            page_items = parse_halley_albo(run(HALLEY_ALBO_PAGE_COMMAND.format(page=page)), page_url)
            new_items = {item.link: item for item in page_items if item.link not in by_link}
            if not new_items:
                break
            by_link.update(new_items)

    return sort_items_newest_first(list(by_link.values()))[:max_items]


def fetch_halley_albo_items(page_url: str, config: FeedConfig) -> list[rfeed.Item]:
    """Fetch a Halley EG albo, restarting the whole session on transient errors."""
    for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
        try:
            return fetch_halley_albo_once(page_url, config.max_items)
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status is not None and not is_retryable_status(status):
                raise NonRetryableHttpError(f"HTTP {status} from {page_url}") from exc
            if attempt == MAX_FETCH_ATTEMPTS:
                raise RuntimeError(
                    f"Request failed after {MAX_FETCH_ATTEMPTS} attempts: {page_url}"
                ) from exc
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    return []


def parse_bootstrap_html(html_text: str, page_url: str, max_items: int) -> list[rfeed.Item]:
    """Parse server-rendered Bootstrap Italia cards into RSS items."""
    # Lazy import keeps Plone-only environments functional without BeautifulSoup installed.
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text, HTML_PARSER)
    items: list[rfeed.Item] = []
    seen_links: set[str] = set()

    cards = soup.select(SELECTOR_CARD)
    if cards:
        for card in cards:
            fallback_date_node = (
                card.select_one(SELECTOR_CARD_DATE)
                or card.select_one(SELECTOR_CARD_CALENDAR)
                or card.select_one(SELECTOR_CATEGORY_TOP)
            )
            title_node = (
                card.select_one(SELECTOR_CARD_TITLE)
                or card.select_one(SELECTOR_DESIGN_COMUNI_TITLE)
            )
            text_node = (
                card.select_one(SELECTOR_CARD_TEXT)
                or card.select_one(SELECTOR_CARD_DESCRIPTION)
            )
            item = build_card_item(
                title_node,
                text_node,
                card.find(TAG_TIME),
                page_url,
                fallback_date_node=fallback_date_node,
            )
            if item is None or item.link in seen_links:
                continue

            seen_links.add(item.link)
            items.append(item)

        if items:
            return sort_items_newest_first(items)[:max_items]

    # Fall back to pairing flat .card-title / .card-text lists if no .card wrappers exist.
    titles = soup.select(SELECTOR_CARD_TITLE)
    descriptions = soup.select(SELECTOR_CARD_TEXT)
    for index, title_node in enumerate(titles):
        text_node = descriptions[index] if index < len(descriptions) else None
        item = build_card_item(title_node, text_node, None, page_url)
        if item is None or item.link in seen_links:
            continue

        seen_links.add(item.link)
        items.append(item)
        if len(items) >= max_items:
            return items

    if items:
        return items

    wemapp_items = parse_wemapp_cards(soup, page_url, max_items)
    if wemapp_items:
        return wemapp_items

    return parse_halley_news_html(soup, page_url, max_items)


def fetch_bootstrap_html_items(page_url: str, config: FeedConfig) -> list[rfeed.Item]:
    """Fetch a server-rendered Bootstrap Italia page and extract card items."""
    headers = {
        HEADER_ACCEPT: HTML_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }
    response = request_with_retries(page_url, headers=headers)
    html_text = decode_html_response(response)
    return parse_bootstrap_html(html_text, page_url, config.max_items)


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


def resolve_myportal_tenant(page_url: str, config: FeedConfig) -> str:
    """Return configured MyPortal tenant or extract it from the portal homepage."""
    if config.tenant:
        return config.tenant

    headers = {
        HEADER_ACCEPT: HTML_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }
    response = request_with_retries(page_url, headers=headers)
    html_text = decode_html_response(response)
    match = MYPORTAL_TENANT_PATTERN.search(html_text)
    if match is None:
        raise NonRetryableHttpError(f"Could not locate Lepida MyPortal tenant on {page_url}")

    return match.group(1)


def build_myportal_rss_items(
    entities: list[dict],
    origin: str,
    max_items: int,
) -> list[rfeed.Item]:
    """Convert Lepida MyPortal entity dictionaries into rfeed Item objects."""
    items: list[rfeed.Item] = []

    for entity in entities:
        if not isinstance(entity, dict):
            continue

        attrs = entity.get("attributes") or {}
        raw_title = attrs.get("sys_title") or entity.get(KEY_NAME) or EMPTY_STRING
        title = sanitize_xml_text(clean_html_fragment(html.unescape(str(raw_title))))
        if not title:
            continue

        canonical_path = attrs.get("sys_canonical_url")
        slug = entity.get("slug") or EMPTY_STRING
        if not canonical_path and not slug:
            continue

        full_link = urljoin(origin, canonical_path or f"/novita/notizie/{slug}")
        raw_desc = attrs.get("sys_summary") or attrs.get("sys_description") or EMPTY_STRING
        description = truncate_text(
            sanitize_xml_text(clean_html_fragment(html.unescape(str(raw_desc))))
        )
        raw_date = (
            entity.get("firstPublishedAt")
            or entity.get("modifiedAt")
            or entity.get("createdAt")
        )

        items.append(
            rfeed.Item(
                title=title,
                link=full_link,
                description=description,
                guid=rfeed.Guid(full_link),
                pubDate=parse_pub_date(raw_date),
            )
        )
        if len(items) >= max_items:
            return items

    return items


def fetch_myportal_items(page_url: str, config: FeedConfig) -> tuple[list[rfeed.Item], str]:
    """Query a Lepida MyPortal /api/content endpoint for recent news."""
    parsed = urlparse(page_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    tenant = resolve_myportal_tenant(page_url, config)
    api_url = f"{origin}{MYPORTAL_PREFIX}{tenant}{MYPORTAL_CONTENT_SUFFIX}"
    headers = {
        HEADER_ACCEPT: JSON_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }

    candidate_types = (
        config.portal_types
        if config.portal_types != DEFAULT_PORTAL_TYPES
        else MYPORTAL_DEFAULT_TYPES
    )

    last_error: Exception | None = None
    for content_type in candidate_types:
        params: dict[str, str | int | list[str]] = {
            MYPORTAL_PARAM_TYPE: content_type,
            MYPORTAL_PARAM_PAGE: MYPORTAL_PAGE_FIRST,
            MYPORTAL_PARAM_NOT_HIDDEN: MYPORTAL_TRUE,
            MYPORTAL_PARAM_SORT_BY: MYPORTAL_SORT_FIELD,
            MYPORTAL_PARAM_DESC: MYPORTAL_TRUE,
        }
        try:
            payload = fetch_json_endpoint(api_url, headers=headers, params=params)
        except (NonRetryableHttpError, RuntimeError) as exc:
            last_error = exc
            continue

        entities = (payload.get("page") or {}).get("entities") or []
        items = build_myportal_rss_items(entities, origin, config.max_items)
        if items:
            return items, tenant

    raise RuntimeError(f"Failed to fetch Lepida MyPortal items for {page_url}") from last_error


def build_wp_rss_items(entries: list[dict], max_items: int) -> list[rfeed.Item]:
    """Convert WordPress REST API v2 post entries into rfeed Item objects."""
    items: list[rfeed.Item] = []

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        raw_title = (entry.get(KEY_TITLE) or {}).get(WP_KEY_RENDERED) or EMPTY_STRING
        title = sanitize_xml_text(clean_html_fragment(html.unescape(str(raw_title))))
        link = (entry.get(XML_TAG_LINK) or EMPTY_STRING).strip()
        if not title or not link:
            continue

        raw_excerpt = (entry.get(WP_KEY_EXCERPT) or {}).get(WP_KEY_RENDERED) or EMPTY_STRING
        description = truncate_text(
            sanitize_xml_text(clean_html_fragment(html.unescape(str(raw_excerpt))))
        )
        date_gmt = (entry.get(WP_KEY_DATE_GMT) or EMPTY_STRING).strip()
        pub_date = (
            parse_pub_date(f"{date_gmt}{UTC_Z_SUFFIX}")
            if date_gmt
            else parse_pub_date(entry.get(WP_KEY_DATE))
        )

        items.append(
            rfeed.Item(
                title=title,
                link=link,
                description=description,
                guid=rfeed.Guid(link),
                pubDate=pub_date,
            )
        )
        if len(items) >= max_items:
            return items

    return items


def fetch_wp_items(page_url: str, config: FeedConfig) -> tuple[list[rfeed.Item], str]:
    """Query a WordPress REST API v2 endpoint for recent news/posts."""
    parsed = urlparse(page_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    endpoints = (config.wp_endpoint,) if config.wp_endpoint else WP_DEFAULT_ENDPOINTS
    headers = {
        HEADER_ACCEPT: JSON_ACCEPT_HEADER,
        HEADER_USER_AGENT: USER_AGENT,
    }

    last_error: Exception | None = None
    for endpoint in endpoints:
        api_url = f"{origin}{WP_API_PREFIX}{endpoint}"
        try:
            response = request_with_retries(
                api_url,
                headers=headers,
                params={WP_PARAM_PER_PAGE: config.max_items},
            )
            payload = response.json()
            if not isinstance(payload, list):
                raise NonRetryableHttpError(f"Expected JSON list from {api_url}")
            items = build_wp_rss_items(payload, config.max_items)
            if items:
                return items, endpoint
        except (NonRetryableHttpError, RuntimeError, ValueError) as exc:
            last_error = exc
            continue

    raise RuntimeError(f"Failed to fetch WordPress REST API for {page_url}") from last_error


def fetch_items_for_mode(
    config: FeedConfig,
    page_url: str,
) -> tuple[list[rfeed.Item], SourceMode, ApiPrefix | None, str | None, str | None]:
    """Fetch feed items using the configured extraction mode."""
    if config.mode == SourceMode.NATIVE_RSS:
        raise ValueError("native_rss entries link directly to feed_url and are not scraped")

    if config.mode == SourceMode.PLONE_API:
        items, prefix = fetch_plone_items(page_url, config)
        return items, SourceMode.PLONE_API, prefix, None, None

    if config.mode == SourceMode.OPENCITY_API:
        items = fetch_opencity_items(page_url, config)
        return items, SourceMode.OPENCITY_API, None, None, None

    if config.mode == SourceMode.MYPORTAL_API:
        items, tenant = fetch_myportal_items(page_url, config)
        return items, SourceMode.MYPORTAL_API, None, tenant, None

    if config.mode == SourceMode.WP_API:
        items, endpoint = fetch_wp_items(page_url, config)
        return items, SourceMode.WP_API, None, None, endpoint

    if config.mode == SourceMode.BOOTSTRAP_HTML:
        items = fetch_bootstrap_html_items(page_url, config)
        return items, SourceMode.BOOTSTRAP_HTML, None, None, None

    if config.mode == SourceMode.HALLEY_ALBO:
        items = fetch_halley_albo_items(page_url, config)
        return items, SourceMode.HALLEY_ALBO, None, None, None

    # Auto mode tries Plone, OpenCity, MyPortal, WordPress, then Bootstrap Italia HTML.
    errors: list[str] = []

    try:
        items, prefix = fetch_plone_items(page_url, config)
        if items:
            return items, SourceMode.PLONE_API, prefix, None, None
    except Exception as exc:
        errors.append(f"plone_api: {exc}")

    try:
        opencity_items = fetch_opencity_items(page_url, config)
        if opencity_items:
            return opencity_items, SourceMode.OPENCITY_API, None, None, None
    except Exception as exc:
        errors.append(f"opencity_api: {exc}")

    try:
        myportal_items, tenant = fetch_myportal_items(page_url, config)
        if myportal_items:
            return myportal_items, SourceMode.MYPORTAL_API, None, tenant, None
    except Exception as exc:
        errors.append(f"myportal_api: {exc}")

    try:
        wp_items, endpoint = fetch_wp_items(page_url, config)
        if wp_items:
            return wp_items, SourceMode.WP_API, None, None, endpoint
    except Exception as exc:
        errors.append(f"wp_api: {exc}")

    try:
        html_items = fetch_bootstrap_html_items(page_url, config)
        if html_items:
            return html_items, SourceMode.BOOTSTRAP_HTML, None, None, None
    except Exception as exc:
        errors.append(f"bootstrap_html: {exc}")

    joined_errors = "; ".join(errors) if errors else "no items returned"
    raise RuntimeError(f"Failed to extract items from {page_url} ({joined_errors})")


def truncate_text(text: str, max_chars: int = MAX_PREVIEW_DESCRIPTION_CHARS) -> str:
    """Truncate long descriptions on a word boundary with an ellipsis."""
    normalized = WHITESPACE_PATTERN.sub(" ", text).strip()
    if len(normalized) <= max_chars:
        return normalized

    cutoff = normalized.rfind(" ", 0, max_chars)
    if cutoff <= 0:
        cutoff = max_chars

    return normalized[:cutoff].rstrip(" ,;:-") + ELLIPSIS_SUFFIX


def parse_rss_date(raw_date: str | None) -> datetime | None:
    """Parse RFC 2822 RSS or ISO-8601 Atom timestamps into UTC datetimes."""
    if not raw_date or not raw_date.strip():
        return None

    candidate = raw_date.strip()
    try:
        parsed = parsedate_to_datetime(candidate)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass

    parsed_iso = parse_pub_date(candidate)
    if parsed_iso is None:
        return None

    if parsed_iso.tzinfo is None:
        return parsed_iso.replace(tzinfo=timezone.utc)

    return parsed_iso


def xml_local_tag(tag: str) -> str:
    """Return the lowercase XML tag name without its namespace URI."""
    return tag.split("}")[-1].lower()


def extract_xml_entry_link(node: ET.Element) -> str:
    """Extract the target URL from an RSS <item> or Atom <entry> element."""
    fallback_href = EMPTY_STRING
    guid_url = EMPTY_STRING

    for child in node:
        tag_name = xml_local_tag(child.tag)
        if tag_name == XML_TAG_GUID:
            candidate_guid = (child.text or EMPTY_STRING).strip()
            if candidate_guid.startswith(("http://", "https://")) and not guid_url:
                guid_url = candidate_guid
            continue

        if tag_name != XML_TAG_LINK:
            continue

        text_link = (child.text or EMPTY_STRING).strip()
        if text_link:
            return text_link

        href = (child.attrib.get(ATTR_HREF) or EMPTY_STRING).strip()
        if not href:
            continue

        rel = (child.attrib.get(ATOM_REL_ATTR) or EMPTY_STRING).strip().lower()
        if not rel or rel == ATOM_REL_ALTERNATE:
            return href

        if not fallback_href:
            fallback_href = href

    return fallback_href or guid_url


def parse_xml_feed_items(xml_bytes: bytes, max_items: int) -> list[NormalizedItem]:
    """Parse RSS 2.0, RDF, or Atom XML bytes into NormalizedItem records."""
    if not xml_bytes or not xml_bytes.strip():
        return []

    root = ET.fromstring(xml_bytes)
    items: list[NormalizedItem] = []

    for element in root.iter():
        tag_name = xml_local_tag(element.tag)
        if tag_name not in (XML_TAG_ITEM, XML_TAG_ENTRY):
            continue

        fields: dict[str, str] = {}
        for child in element:
            child_tag = xml_local_tag(child.tag)
            if child_tag not in fields and child.text and child.text.strip():
                fields[child_tag] = child.text.strip()

        raw_title = html.unescape(fields.get(XML_TAG_TITLE, EMPTY_STRING))
        title = sanitize_xml_text(clean_html_fragment(raw_title))
        link = extract_xml_entry_link(element)
        if not title or not link:
            continue

        raw_desc = (
            fields.get(XML_TAG_DESCRIPTION)
            or fields.get(XML_TAG_SUMMARY)
            or fields.get(XML_TAG_CONTENT)
            or EMPTY_STRING
        )
        clean_desc = truncate_text(
            sanitize_xml_text(clean_html_fragment(html.unescape(raw_desc)))
        )

        raw_date = (
            fields.get(XML_TAG_PUB_DATE)
            or fields.get(XML_TAG_PUBLISHED)
            or fields.get(XML_TAG_UPDATED)
            or fields.get(XML_TAG_DATE)
        )
        pub_date = parse_rss_date(raw_date)

        items.append(
            NormalizedItem(
                title=title,
                link=link,
                description=clean_desc,
                pub_date=pub_date,
            )
        )
        if len(items) >= max_items:
            return items

    return items


def to_normalized_items(items: list[rfeed.Item]) -> tuple[NormalizedItem, ...]:
    """Convert serialized rfeed Item objects into viewer-ready NormalizedItem records."""
    normalized: list[NormalizedItem] = []

    for item in items:
        title = (item.title or EMPTY_STRING).strip()
        link = (item.link or EMPTY_STRING).strip()
        if not title or not link:
            continue

        desc = truncate_text(clean_html_fragment(item.description or EMPTY_STRING))
        pub_date = item.pubDate
        if pub_date is not None and pub_date.tzinfo is None:
            pub_date = pub_date.replace(tzinfo=timezone.utc)

        normalized.append(
            NormalizedItem(
                title=title,
                link=link,
                description=desc,
                pub_date=pub_date,
            )
        )

    return tuple(normalized)


def generate_feed_result(config: FeedConfig, page_url: str) -> FeedGenerationResult:
    """Fetch items and build a complete FeedGenerationResult."""
    items, detected_mode, matched_prefix, matched_tenant, matched_wp = fetch_items_for_mode(
        config,
        page_url,
    )
    rss_xml = serialize_rss(config, page_url, items)
    normalized_items = to_normalized_items(items)
    sample_titles = tuple(item.title for item in normalized_items[:SAMPLE_TITLE_COUNT])

    return FeedGenerationResult(
        rss_xml=rss_xml,
        item_count=len(items),
        source_mode=detected_mode,
        matched_api_prefix=matched_prefix,
        sample_titles=sample_titles,
        items=normalized_items,
        matched_tenant=matched_tenant,
        matched_wp_endpoint=matched_wp,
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
