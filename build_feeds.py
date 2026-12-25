"""Build all configured RSS feeds, index.html, and feeds.opml from feeds.json."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
import unicodedata
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import zlib

import requests

from cms_detect import UNIDENTIFIED as UNIDENTIFIED_CMS, detect_cms
from plone_rss import (
    ALBO_FEED_NOTICE,
    ALBO_MODES,
    ApiPrefix,
    DEFAULT_API_PREFIX_ORDER,
    DEFAULT_MAX_ITEMS,
    DEFAULT_PORTAL_TYPES,
    DEFAULT_REGION,
    FEED_LANGUAGE,
    GEO_PROXY_ENV,
    FeedConfig,
    NormalizedItem,
    OUTPUT_ENCODING,
    SourceMode,
    generate_feed_result,
    geo_proxies_for_url,
    parse_xml_feed_items,
    register_geo_restricted_urls,
    request_with_retries,
    unavailable_servers,
)


class FailurePolicy(str, Enum):
    """How batch builds react when an individual feed fails both fetch and fallback."""

    TOLERANT = "tolerant"
    STRICT = "strict"


class FeedStatus(str, Enum):
    """Operational build/preview status of a feed."""

    OK = "ok"
    NO_PREVIEW = "no_preview"
    FAILED = "failed"


class FeedKind(str, Enum):
    """Whether a feed is linked natively or generated from API/HTML."""

    NATIVE = "native"
    GENERATED = "generated"


class UpdateFrequency(str, Enum):
    """Estimated posting cadence derived from recent dated items."""

    DAILY = "daily"
    FEW_TIMES_WEEK = "few_times_week"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    RARE = "rare"
    UNKNOWN = "unknown"


DEFAULT_CONFIG_PATH = Path("feeds.json")
DEFAULT_OUTPUT_DIR = Path("_site")
DEFAULT_WORKERS = 40
DEFAULT_SITE_TITLE = "Italian Local Government RSS Feeds"
DEFAULT_SITE_DESCRIPTION = (
    "RSS 2.0 feeds automatically generated from municipal and regional portals."
)

KEY_SITE_TITLE = "site_title"
KEY_SITE_DESCRIPTION = "site_description"
KEY_FEEDS = "feeds"
KEY_SLUG = "slug"
KEY_TITLE = "title"
KEY_REGION = "region"
KEY_REGION_SLUG = "region_slug"
KEY_PROVINCE = "province"
KEY_URL = "url"
KEY_LANGUAGE = "language"
KEY_PORTAL_TYPES = "portal_types"
KEY_API_PREFIXES = "api_prefixes"
KEY_MAX_ITEMS = "max_items"
KEY_PATH_QUERY = "path_query"
KEY_MODE = "mode"
KEY_FEED_URL = "feed_url"
KEY_TENANT = "tenant"
KEY_WP_ENDPOINT = "wp_endpoint"
KEY_GEO_RESTRICTED = "geo_restricted"
KEY_CMS = "cms"
KEY_ITEMS_JSON = "items"

SLUG_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")
NON_ALNUM_PATTERN = re.compile(r"[^a-z0-9]+")
RSS_EXTENSION = ".rss"
OPML_EXTENSION = ".opml"
JSON_EXTENSION = ".json"
INDEX_FILENAME = "index.html"
DASHBOARD_FILENAME = "dashboard.html"
OPML_FILENAME = "feeds.opml"
OPML_DIR = "opml"
ALBO_OPML_FILENAME = "albo-pretorio.opml"
VIEWER_DATA_DIR = "viewer-data"
CATALOG_FILENAME = "catalog.json"
DASHBOARD_JSON_FILENAME = "dashboard.json"
TOP_CMS_REGIONS = 3
LATEST_FILENAME = "latest.json"
LATEST_REGION_PREFIX = "latest-"
LATEST_GROUP_PREFIX = "latest-group-"
VIEWER_CSS_FILENAME = "viewer.css"
VIEWER_JS_FILENAME = "viewer.js"
DASHBOARD_JS_FILENAME = "dashboard.js"
WEB_ASSETS_DIR = Path(__file__).resolve().parent / "web"
INDICEPA_COUNTS_PATH = Path(__file__).resolve().parent / "indicepa_counts.json"
BUILD_CRON_LABEL = "Every 3 hours (15 */3 * * *)"

LATEST_ITEM_LIMIT = 120
REGION_LATEST_ITEM_LIMIT = 60
GROUP_LATEST_ITEM_LIMIT = 60
FUTURE_DATE_GRACE_DAYS = 1
SECONDS_PER_DAY = 86400
FRESH_24H_DAYS = 1
FRESH_7D_DAYS = 7
FRESH_30D_DAYS = 30
FREQ_DAILY_MAX_DAYS = 1.5
FREQ_FEW_WEEK_MAX_DAYS = 4.0
FREQ_WEEKLY_MAX_DAYS = 10.0
FREQ_MONTHLY_MAX_DAYS = 40.0
PERCENT_SCALE = 100.0
MAX_HEAD_DISCOVERY_LINKS = 40
NATIVE_PREVIEW_TIMEOUT_SECONDS = 8
OPML_VERSION = "2.0"
OPML_TYPE_RSS = "rss"
XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8"?>\n'

FALLBACK_HEADER_ACCEPT = "application/rss+xml, application/xml, text/xml"
FALLBACK_USER_AGENT = "pyRSS-FeedGenerator/2.0"
HEADER_ACCEPT = "Accept"
HEADER_USER_AGENT = "User-Agent"

TEST_HOST_PREFIX_WWW = "www."
TEST_HOST_PREFIX_COMUNE = "comune."
TEST_DEFAULT_TITLE_PREFIX = "Novità"
JSON_INDENT = 2
SLASH = "/"
HYPHEN = "-"
EMPTY_STRING = ""
HTTP_SCHEMES = ("http://", "https://")
DEFAULT_GROUP_KEY = "Altri"
PROVINCE_PREFIX = "Provincia di "
GROUP_REGIONE = "Regione"
GROUP_PROVINCE = "Province"
GROUP_UNIVERSITA = "Università"
FEATURED_HEAD_SLUGS = frozenset({"comune", "comune-eventi", "regione", "reggio", "solignano"})

PROVINCE_LABELS = {
    GROUP_PROVINCE: "Province e Città Metropolitane",
    GROUP_UNIVERSITA: "Università e Diritto allo Studio",
    "AG": "Provincia di Agrigento (AG)",
    "AL": "Provincia di Alessandria (AL)",
    "AN": "Provincia di Ancona (AN)",
    "AO": "Valle d'Aosta (AO)",
    "AP": "Provincia di Ascoli Piceno (AP)",
    "AQ": "Provincia dell'Aquila (AQ)",
    "AR": "Provincia di Arezzo (AR)",
    "AT": "Provincia di Asti (AT)",
    "AV": "Provincia di Avellino (AV)",
    "BA": "Città Metropolitana di Bari (BA)",
    "BG": "Provincia di Bergamo (BG)",
    "BI": "Provincia di Biella (BI)",
    "BL": "Provincia di Belluno (BL)",
    "BN": "Provincia di Benevento (BN)",
    "BO": "Provincia di Bologna (BO)",
    "BR": "Provincia di Brindisi (BR)",
    "BS": "Provincia di Brescia (BS)",
    "BT": "Provincia di Barletta-Andria-Trani (BT)",
    "BZ": "Provincia Autonoma di Bolzano (BZ)",
    "CA": "Città Metropolitana di Cagliari (CA)",
    "CB": "Provincia di Campobasso (CB)",
    "CE": "Provincia di Caserta (CE)",
    "CH": "Provincia di Chieti (CH)",
    "CI": "Carbonia-Iglesias (CI)",
    "CL": "Provincia di Caltanissetta (CL)",
    "CN": "Provincia di Cuneo (CN)",
    "CO": "Provincia di Como (CO)",
    "CR": "Provincia di Cremona (CR)",
    "CS": "Provincia di Cosenza (CS)",
    "CT": "Città Metropolitana di Catania (CT)",
    "CZ": "Provincia di Catanzaro (CZ)",
    "EN": "Provincia di Enna (EN)",
    "FC": "Provincia di Forlì-Cesena (FC)",
    "FE": "Provincia di Ferrara (FE)",
    "FG": "Provincia di Foggia (FG)",
    "FI": "Città Metropolitana di Firenze (FI)",
    "FM": "Provincia di Fermo (FM)",
    "FR": "Provincia di Frosinone (FR)",
    "GE": "Città Metropolitana di Genova (GE)",
    "GO": "Provincia di Gorizia (GO)",
    "GR": "Provincia di Grosseto (GR)",
    "IM": "Provincia di Imperia (IM)",
    "IS": "Provincia di Isernia (IS)",
    "KR": "Provincia di Crotone (KR)",
    "LC": "Provincia di Lecco (LC)",
    "LE": "Provincia di Lecce (LE)",
    "LI": "Provincia di Livorno (LI)",
    "LO": "Provincia di Lodi (LO)",
    "LT": "Provincia di Latina (LT)",
    "LU": "Provincia di Lucca (LU)",
    "MB": "Provincia di Monza e della Brianza (MB)",
    "MC": "Provincia di Macerata (MC)",
    "ME": "Città Metropolitana di Messina (ME)",
    "MI": "Città Metropolitana di Milano (MI)",
    "MN": "Provincia di Mantova (MN)",
    "MO": "Provincia di Modena (MO)",
    "MS": "Provincia di Massa-Carrara (MS)",
    "MT": "Provincia di Matera (MT)",
    "NA": "Città Metropolitana di Napoli (NA)",
    "NO": "Provincia di Novara (NO)",
    "NU": "Provincia di Nuoro (NU)",
    "OG": "Provincia dell'Ogliastra (OG)",
    "OR": "Provincia di Oristano (OR)",
    "OT": "Olbia-Tempio (OT)",
    "PA": "Città Metropolitana di Palermo (PA)",
    "PC": "Provincia di Piacenza (PC)",
    "PD": "Provincia di Padova (PD)",
    "PE": "Provincia di Pescara (PE)",
    "PG": "Provincia di Perugia (PG)",
    "PI": "Provincia di Pisa (PI)",
    "PN": "Provincia di Pordenone (PN)",
    "PO": "Provincia di Prato (PO)",
    "PR": "Provincia di Parma (PR)",
    "PT": "Provincia di Pistoia (PT)",
    "PU": "Provincia di Pesaro e Urbino (PU)",
    "PV": "Provincia di Pavia (PV)",
    "PZ": "Provincia di Potenza (PZ)",
    "RA": "Provincia di Ravenna (RA)",
    "RC": "Città Metropolitana di Reggio Calabria (RC)",
    "RE": "Provincia di Reggio Emilia (RE)",
    "RG": "Provincia di Ragusa (RG)",
    "RI": "Provincia di Rieti (RI)",
    "RM": "Città Metropolitana di Roma Capitale (RM)",
    "RN": "Provincia di Rimini (RN)",
    "RO": "Provincia di Rovigo (RO)",
    "SA": "Provincia di Salerno (SA)",
    "SI": "Provincia di Siena (SI)",
    "SO": "Provincia di Sondrio (SO)",
    "SP": "Provincia della Spezia (SP)",
    "SR": "Provincia di Siracusa (SR)",
    "SS": "Provincia di Sassari (SS)",
    "SU": "Provincia del Sud Sardegna (SU)",
    "SV": "Provincia di Savona (SV)",
    "TA": "Provincia di Taranto (TA)",
    "TE": "Provincia di Teramo (TE)",
    "TN": "Provincia Autonoma di Trento (TN)",
    "TO": "Città Metropolitana di Torino (TO)",
    "TP": "Provincia di Trapani (TP)",
    "TR": "Provincia di Terni (TR)",
    "TS": "Provincia di Trieste (TS)",
    "TV": "Provincia di Treviso (TV)",
    "UD": "Provincia di Udine (UD)",
    "VA": "Provincia di Varese (VA)",
    "VB": "Provincia del Verbano-Cusio-Ossola (VB)",
    "VC": "Provincia di Vercelli (VC)",
    "VE": "Città Metropolitana di Venezia (VE)",
    "VI": "Provincia di Vicenza (VI)",
    "VR": "Provincia di Verona (VR)",
    "VS": "Medio Campidano (VS)",
    "VT": "Provincia di Viterbo (VT)",
    "VV": "Provincia di Vibo Valentia (VV)",
}


@dataclass(frozen=True)
class SiteSpec:
    """Top-level site metadata and feed list parsed from feeds.json."""

    site_title: str
    site_description: str
    feeds: tuple[FeedConfig, ...]


@dataclass(frozen=True)
class FeedBuildOutcome:
    """Outcome of building or verifying a single feed during a site build."""

    feed: FeedConfig
    included: bool
    summary: str
    items: tuple[NormalizedItem, ...] = ()
    has_preview: bool = False


def parse_api_prefixes(raw_prefixes: object, slug: str) -> tuple[ApiPrefix, ...]:
    """Convert JSON api_prefixes strings into validated ApiPrefix enum values."""
    if raw_prefixes is None:
        return DEFAULT_API_PREFIX_ORDER

    if not isinstance(raw_prefixes, list) or not raw_prefixes:
        raise ValueError(f"Feed '{slug}': api_prefixes must be a non-empty list")

    prefixes: list[ApiPrefix] = []
    for raw_prefix in raw_prefixes:
        try:
            prefixes.append(ApiPrefix(str(raw_prefix)))
        except ValueError as exc:
            valid = ", ".join(item.value for item in ApiPrefix)
            raise ValueError(
                f"Feed '{slug}': invalid api_prefix '{raw_prefix}' (expected one of: {valid})"
            ) from exc

    return tuple(prefixes)


def parse_source_mode(raw_mode: object, slug: str) -> SourceMode:
    """Convert a JSON mode value into a SourceMode enum."""
    if raw_mode is None:
        return SourceMode.AUTO

    try:
        return SourceMode(str(raw_mode))
    except ValueError as exc:
        valid = ", ".join(item.value for item in SourceMode)
        raise ValueError(
            f"Feed '{slug}': invalid mode '{raw_mode}' (expected one of: {valid})"
        ) from exc


def parse_feed_entry(raw_entry: object, seen_slugs: set[str]) -> FeedConfig:
    """Validate one JSON feed object and return its FeedConfig."""
    if not isinstance(raw_entry, dict):
        raise ValueError("Each entry in 'feeds' must be a JSON object")

    slug = str(raw_entry.get(KEY_SLUG, EMPTY_STRING)).strip()
    title = str(raw_entry.get(KEY_TITLE, EMPTY_STRING)).strip()
    url = str(raw_entry.get(KEY_URL, EMPTY_STRING)).strip()

    if not slug or not SLUG_PATTERN.match(slug):
        raise ValueError(
            f"Invalid feed slug '{slug}': must match {SLUG_PATTERN.pattern}"
        )

    if slug in seen_slugs:
        raise ValueError(f"Duplicate feed slug '{slug}' in configuration")
    seen_slugs.add(slug)

    if not title:
        raise ValueError(f"Feed '{slug}' is missing a non-empty '{KEY_TITLE}'")

    if not url.startswith(HTTP_SCHEMES):
        raise ValueError(f"Feed '{slug}' must use an http:// or https:// '{KEY_URL}'")

    mode = parse_source_mode(raw_entry.get(KEY_MODE), slug)
    raw_feed_url = raw_entry.get(KEY_FEED_URL)
    feed_url = str(raw_feed_url).strip() if raw_feed_url else None

    if mode == SourceMode.NATIVE_RSS:
        if not feed_url or not feed_url.startswith(HTTP_SCHEMES):
            raise ValueError(
                f"Feed '{slug}': mode 'native_rss' requires an http:// or https:// '{KEY_FEED_URL}'"
            )

    raw_portal_types = raw_entry.get(KEY_PORTAL_TYPES)
    if raw_portal_types is None:
        portal_types = DEFAULT_PORTAL_TYPES
    elif isinstance(raw_portal_types, list) and raw_portal_types:
        portal_types = tuple(str(item) for item in raw_portal_types)
    else:
        raise ValueError(f"Feed '{slug}': {KEY_PORTAL_TYPES} must be a non-empty list")

    max_items = int(raw_entry.get(KEY_MAX_ITEMS, DEFAULT_MAX_ITEMS))
    if max_items <= 0:
        raise ValueError(f"Feed '{slug}': {KEY_MAX_ITEMS} must be positive")

    raw_path_query = raw_entry.get(KEY_PATH_QUERY)
    path_query = str(raw_path_query).strip() if raw_path_query else None
    raw_tenant = raw_entry.get(KEY_TENANT)
    tenant = str(raw_tenant).strip() if raw_tenant else None
    raw_wp_endpoint = raw_entry.get(KEY_WP_ENDPOINT)
    wp_endpoint = str(raw_wp_endpoint).strip() if raw_wp_endpoint else None
    language = str(raw_entry.get(KEY_LANGUAGE, FEED_LANGUAGE)).strip() or FEED_LANGUAGE
    province = str(raw_entry.get(KEY_PROVINCE, EMPTY_STRING)).strip()
    region = str(raw_entry.get(KEY_REGION, DEFAULT_REGION)).strip() or DEFAULT_REGION
    raw_geo_restricted = raw_entry.get(KEY_GEO_RESTRICTED, False)
    if not isinstance(raw_geo_restricted, bool):
        raise ValueError(f"Feed '{slug}': {KEY_GEO_RESTRICTED} must be true or false")
    cms = str(raw_entry.get(KEY_CMS) or EMPTY_STRING).strip() or detect_cms(
        feed_url or url, mode.value
    )

    return FeedConfig(
        default_url=url,
        default_feed_title=title,
        slug=slug,
        province=province,
        region=region,
        language=language,
        portal_types=portal_types,
        api_prefix_order=parse_api_prefixes(raw_entry.get(KEY_API_PREFIXES), slug),
        max_items=max_items,
        path_query=path_query,
        mode=mode,
        feed_url=feed_url,
        tenant=tenant,
        wp_endpoint=wp_endpoint,
        geo_restricted=raw_geo_restricted,
        cms=cms,
    )


def load_site_spec(config_path: Path) -> SiteSpec:
    """Load and validate feeds.json from disk."""
    raw_data = json.loads(config_path.read_text(encoding=OUTPUT_ENCODING))
    if not isinstance(raw_data, dict):
        raise ValueError(f"{config_path} must contain a JSON object")

    raw_feeds = raw_data.get(KEY_FEEDS)
    if not isinstance(raw_feeds, list) or not raw_feeds:
        raise ValueError(f"{config_path} must define a non-empty '{KEY_FEEDS}' list")

    seen_slugs: set[str] = set()
    feeds = tuple(parse_feed_entry(entry, seen_slugs) for entry in raw_feeds)
    register_geo_restricted_urls(
        [
            url
            for feed in feeds
            if feed.geo_restricted
            for url in (feed.default_url, feed.feed_url)
            if url
        ]
    )

    site_title = str(raw_data.get(KEY_SITE_TITLE, DEFAULT_SITE_TITLE)).strip()
    site_description = str(
        raw_data.get(KEY_SITE_DESCRIPTION, DEFAULT_SITE_DESCRIPTION)
    ).strip()

    return SiteSpec(
        site_title=site_title or DEFAULT_SITE_TITLE,
        site_description=site_description or DEFAULT_SITE_DESCRIPTION,
        feeds=feeds,
    )


def download_fallback_feed(
    fallback_base_url: str,
    feed: FeedConfig,
    target_path: Path,
) -> str | None:
    """Fetch the previously published RSS feed so transient errors do not drop a feed."""
    clean_base = fallback_base_url.rstrip(SLASH)
    fallback_url = f"{clean_base}{SLASH}{feed.slug}{RSS_EXTENSION}"
    headers = {
        HEADER_ACCEPT: FALLBACK_HEADER_ACCEPT,
        HEADER_USER_AGENT: FALLBACK_USER_AGENT,
    }

    try:
        response = request_with_retries(
            fallback_url, headers=headers, skip_unavailable=False
        )
    except Exception:
        return None

    content = response.text.strip()
    if not content:
        return None
    # Never republish an albo feed that predates the redaction of personal data.
    if feed.mode in ALBO_MODES and ALBO_FEED_NOTICE not in content:
        return None

    target_path.write_text(response.text, encoding=OUTPUT_ENCODING)
    return fallback_url


def serialize_item_dict(item: NormalizedItem) -> dict[str, object]:
    """Serialize a NormalizedItem for JSON output."""
    return {
        "title": item.title,
        "link": item.link,
        "description": item.description,
        "pub_date": item.pub_date.isoformat() if item.pub_date is not None else None,
    }


def write_feed_preview_json(
    viewer_data_dir: Path,
    feed: FeedConfig,
    items: tuple[NormalizedItem, ...],
) -> None:
    """Write per-feed viewer JSON to viewer-data/<slug>.json."""
    payload = {
        KEY_SLUG: feed.slug,
        KEY_TITLE: feed.default_feed_title,
        KEY_ITEMS_JSON: [serialize_item_dict(item) for item in items],
    }
    (viewer_data_dir / f"{feed.slug}{JSON_EXTENSION}").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding=OUTPUT_ENCODING,
    )


def fetch_native_preview_items(
    feed: FeedConfig,
    fallback_base_url: str | None,
) -> tuple[NormalizedItem, ...]:
    """Perform a single fast preview fetch for a native_rss feed, with optional CI fallback."""
    if not feed.feed_url:
        return ()

    headers = {
        HEADER_ACCEPT: FALLBACK_HEADER_ACCEPT,
        HEADER_USER_AGENT: FALLBACK_USER_AGENT,
    }

    try:
        resp = requests.get(
            feed.feed_url,
            headers=headers,
            timeout=NATIVE_PREVIEW_TIMEOUT_SECONDS,
            proxies=geo_proxies_for_url(feed.feed_url),
        )
        if resp.ok and resp.content.strip():
            parsed = parse_xml_feed_items(resp.content, feed.max_items)
            if parsed:
                return tuple(parsed)
    except Exception:
        pass

    if not fallback_base_url:
        return ()

    clean_base = fallback_base_url.rstrip(SLASH)
    fallback_json_url = f"{clean_base}{SLASH}{VIEWER_DATA_DIR}{SLASH}{feed.slug}{JSON_EXTENSION}"
    try:
        resp = requests.get(
            fallback_json_url,
            headers={HEADER_USER_AGENT: FALLBACK_USER_AGENT},
            timeout=NATIVE_PREVIEW_TIMEOUT_SECONDS,
        )
        if not resp.ok:
            return ()
        data = resp.json()
        restored: list[NormalizedItem] = []
        for entry in data.get(KEY_ITEMS_JSON, []):
            raw_date = entry.get("pub_date")
            parsed_date = datetime.fromisoformat(raw_date) if raw_date else None
            restored.append(
                NormalizedItem(
                    title=str(entry.get("title", EMPTY_STRING)),
                    link=str(entry.get("link", EMPTY_STRING)),
                    description=str(entry.get("description", EMPTY_STRING)),
                    pub_date=parsed_date,
                )
            )
        return tuple(restored)
    except Exception:
        return ()


def build_single_feed(
    feed: FeedConfig,
    output_dir: Path,
    viewer_data_dir: Path,
    fallback_base_url: str | None,
) -> FeedBuildOutcome:
    """Generate one RSS file (or fetch native preview) and write viewer JSON."""
    if feed.mode == SourceMode.NATIVE_RSS:
        preview_items = fetch_native_preview_items(feed, fallback_base_url)
        has_preview = len(preview_items) > 0
        if has_preview:
            write_feed_preview_json(viewer_data_dir, feed, preview_items)
        preview_note = f"{len(preview_items)} preview items" if has_preview else "no preview"
        return FeedBuildOutcome(
            feed=feed,
            included=True,
            summary=f"LINK {feed.slug}: native_rss ({preview_note}) -> {feed.feed_url}",
            items=preview_items,
            has_preview=has_preview,
        )

    target_path = output_dir / f"{feed.slug}{RSS_EXTENSION}"

    try:
        result = generate_feed_result(feed, feed.default_url)
        target_path.write_text(result.rss_xml, encoding=OUTPUT_ENCODING)
        write_feed_preview_json(viewer_data_dir, feed, result.items)
        prefix_note = (
            f" ({result.matched_api_prefix.value})"
            if result.matched_api_prefix is not None
            else EMPTY_STRING
        )
        return FeedBuildOutcome(
            feed=feed,
            included=True,
            summary=(
                f"OK {feed.slug}{RSS_EXTENSION}: {result.item_count} items via "
                f"{result.source_mode.value}{prefix_note}"
            ),
            items=result.items,
            has_preview=len(result.items) > 0,
        )
    except Exception as exc:
        err_msg = str(exc)

    if fallback_base_url:
        restored_url = download_fallback_feed(fallback_base_url, feed, target_path)
        if restored_url is not None:
            restored_items: tuple[NormalizedItem, ...] = ()
            try:
                restored_items = tuple(
                    parse_xml_feed_items(target_path.read_bytes(), feed.max_items)
                )
            except Exception:
                restored_items = ()
            if restored_items:
                write_feed_preview_json(viewer_data_dir, feed, restored_items)
            return FeedBuildOutcome(
                feed=feed,
                included=True,
                summary=f"FALLBACK {feed.slug}{RSS_EXTENSION}: restored from {restored_url}",
                items=restored_items,
                has_preview=len(restored_items) > 0,
            )

    return FeedBuildOutcome(
        feed=feed,
        included=False,
        summary=f"::warning::Failed {feed.slug}{RSS_EXTENSION}: {err_msg}",
    )


def to_region_slug(region_name: str) -> str:
    """Convert a human-readable region name into a lowercase ASCII URL slug."""
    normalized = (
        unicodedata.normalize("NFKD", region_name.strip())
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    cleaned = NON_ALNUM_PATTERN.sub(HYPHEN, normalized.lower()).strip(HYPHEN)
    return cleaned or "italia"


def format_group_label(province_code: str, region: str = EMPTY_STRING) -> str:
    """Map a province or institutional code to a human-readable heading."""
    if not province_code:
        return DEFAULT_GROUP_KEY

    if province_code == GROUP_REGIONE:
        return f"{GROUP_REGIONE} {region}".strip()

    if province_code in PROVINCE_LABELS:
        return PROVINCE_LABELS[province_code]

    if len(province_code) == 2 and province_code.isalpha():
        return f"{PROVINCE_PREFIX}{province_code.upper()}"

    return province_code


def group_feeds_by_province(
    feeds: tuple[FeedConfig, ...],
    region_name: str = EMPTY_STRING,
) -> list[tuple[str, list[FeedConfig]]]:
    """Group feeds by province while keeping Regione/Province/Univ first."""
    grouped: dict[str, list[FeedConfig]] = defaultdict(list)
    for feed in feeds:
        grouped[feed.province or DEFAULT_GROUP_KEY].append(feed)

    def sort_key(code: str) -> tuple[int, str]:
        if code == GROUP_REGIONE:
            return (0, code)
        if code == GROUP_PROVINCE:
            return (1, code)
        if code == GROUP_UNIVERSITA:
            return (2, code)
        if code == DEFAULT_GROUP_KEY:
            return (4, code)
        return (3, format_group_label(code, region_name))

    ordered_groups: list[tuple[str, list[FeedConfig]]] = []
    for code in sorted(grouped.keys(), key=sort_key):
        items = sorted(grouped[code], key=lambda f: f.default_feed_title.lower())
        ordered_groups.append((format_group_label(code, region_name), items))

    return ordered_groups


def group_feeds_by_region(
    feeds: tuple[FeedConfig, ...],
) -> list[tuple[str, str, list[tuple[str, list[FeedConfig]]]]]:
    """Group feeds alphabetically by region, then by province within each region."""
    by_region: dict[str, list[FeedConfig]] = defaultdict(list)
    for feed in feeds:
        by_region[feed.region or DEFAULT_REGION].append(feed)

    ordered_regions: list[tuple[str, str, list[tuple[str, list[FeedConfig]]]]] = []
    for region_name in sorted(by_region.keys(), key=str.lower):
        reg_feeds = tuple(by_region[region_name])
        reg_slug = to_region_slug(region_name)
        province_groups = group_feeds_by_province(reg_feeds, region_name=region_name)
        ordered_regions.append((region_name, reg_slug, province_groups))

    return ordered_regions


def resolve_feed_href(feed: FeedConfig, base_url: str | None) -> str:
    """Return the RSS URL for a feed (direct official URL for native_rss)."""
    if feed.mode == SourceMode.NATIVE_RSS and feed.feed_url:
        return feed.feed_url

    if base_url:
        clean_base = base_url.rstrip(SLASH)
        return f"{clean_base}{SLASH}{feed.slug}{RSS_EXTENSION}"

    return f"./{feed.slug}{RSS_EXTENSION}"


def select_head_discovery_feeds(included_feeds: tuple[FeedConfig, ...]) -> list[FeedConfig]:
    """Pick top regional and featured feeds for <link rel=alternate> discovery."""
    selected: list[FeedConfig] = []
    seen_slugs: set[str] = set()

    for feed in included_feeds:
        if feed.slug in FEATURED_HEAD_SLUGS or feed.province == GROUP_REGIONE:
            if feed.slug in seen_slugs:
                continue
            seen_slugs.add(feed.slug)
            selected.append(feed)
            if len(selected) >= MAX_HEAD_DISCOVERY_LINKS:
                return selected

    return selected


def render_index_html(
    spec: SiteSpec,
    included_feeds: tuple[FeedConfig, ...],
    generated_at_utc: str,
) -> str:
    """Render the interactive viewer shell with auto-discovery links and <noscript> fallback."""
    escaped_title = html.escape(spec.site_title)
    escaped_desc = html.escape(spec.site_description)

    discovery_links: list[str] = []
    for feed in select_head_discovery_feeds(included_feeds):
        href = resolve_feed_href(feed, base_url=None)
        discovery_links.append(
            f'  <link rel="alternate" type="application/rss+xml" '
            f'title="{html.escape(feed.default_feed_title)}" href="{html.escape(href)}">'
        )

    noscript_items: list[str] = []
    for region_name, region_slug, province_groups in group_feeds_by_region(included_feeds):
        reg_count = sum(len(items) for _, items in province_groups)
        opml_href = f"./{OPML_DIR}/{region_slug}{OPML_EXTENSION}"
        noscript_items.append(
            f'      <li><a href="{html.escape(opml_href)}">{html.escape(region_name)} OPML</a> '
            f'({reg_count} feeds)</li>'
        )

    discovery_block = "\n".join(discovery_links)
    noscript_block = "\n".join(noscript_items)

    return f"""<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
{discovery_block}
  <link rel="stylesheet" href="./{VIEWER_CSS_FILENAME}">
  <script defer src="./{VIEWER_JS_FILENAME}"></script>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div>
        <h1>{escaped_title}</h1>
        <p class="topbar-sub">{escaped_desc}</p>
        <p id="catalog-summary" class="topbar-sub">Loading catalog...</p>
      </div>
      <div class="topbar-actions">
        <a id="opml-region-link" class="btn" href="./{OPML_FILENAME}" hidden></a>
        <a class="btn" href="./{DASHBOARD_FILENAME}">Coverage Dashboard</a>
        <a class="btn" href="./{ALBO_OPML_FILENAME}">Albo Pretorio ({ALBO_OPML_FILENAME})</a>
        <a id="opml-all-link" class="btn btn-primary" href="./{OPML_FILENAME}">Download all ({OPML_FILENAME})</a>
      </div>
    </div>
  </header>

  <div class="app-layout">
    <aside class="sidebar" aria-label="Municipalities and feeds">
      <select id="region-filter" class="region-select" aria-label="Filter by region"></select>
      <select id="province-filter" class="region-select" aria-label="Filter by province" hidden></select>
      <input id="feed-filter" class="search-input" type="search" placeholder="Filter by municipality, province, or region..." aria-label="Filter feeds">
      <div id="sidebar-feeds" class="sidebar-scroll"></div>
    </aside>

    <main id="reader" class="reader">
      <p class="empty-state">Loading news viewer...</p>
    </main>
  </div>

  <noscript>
    <div style="max-width: 54rem; margin: 1.5rem auto; padding: 0 1.25rem;">
      <p>JavaScript is disabled. Subscribe via OPML bundles (updated {html.escape(generated_at_utc)}):</p>
      <ul>
        <li><a href="./{OPML_FILENAME}">All regions ({OPML_FILENAME})</a></li>
        <li><a href="./{ALBO_OPML_FILENAME}">Albo Pretorio, all regions ({ALBO_OPML_FILENAME})</a></li>
{noscript_block}
      </ul>
    </div>
  </noscript>
</body>
</html>
"""


def populate_province_outlines(
    parent_el: ET.Element,
    province_groups: list[tuple[str, list[FeedConfig]]],
    base_url: str | None,
) -> None:
    """Append province/category <outline> folders and RSS outlines under parent_el."""
    for group_label, group_items in province_groups:
        folder = ET.SubElement(
            parent_el,
            "outline",
            {"text": group_label, "title": group_label},
        )
        for feed in group_items:
            xml_url = resolve_feed_href(feed, base_url=base_url)
            ET.SubElement(
                folder,
                "outline",
                {
                    "text": feed.default_feed_title,
                    "title": feed.default_feed_title,
                    "type": OPML_TYPE_RSS,
                    "xmlUrl": xml_url,
                    "htmlUrl": feed.default_url,
                },
            )


def render_opml(
    title: str,
    included_feeds: tuple[FeedConfig, ...],
    base_url: str | None,
) -> str:
    """Serialize feeds grouped by region and province into an OPML 2.0 bundle."""
    opml = ET.Element("opml", {"version": OPML_VERSION})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = title
    body = ET.SubElement(opml, "body")

    region_groups = group_feeds_by_region(included_feeds)
    if len(region_groups) == 1:
        _, _, province_groups = region_groups[0]
        populate_province_outlines(body, province_groups, base_url)
    else:
        for region_name, _, province_groups in region_groups:
            reg_folder = ET.SubElement(
                body,
                "outline",
                {"text": region_name, "title": region_name},
            )
            populate_province_outlines(reg_folder, province_groups, base_url)

    ET.indent(opml, space="  ")
    return XML_DECLARATION + ET.tostring(opml, encoding="unicode") + "\n"


def render_region_opml(
    region_name: str,
    province_groups: list[tuple[str, list[FeedConfig]]],
    base_url: str | None,
) -> str:
    """Serialize one region's feeds grouped by province into its own OPML 2.0 file."""
    opml = ET.Element("opml", {"version": OPML_VERSION})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = f"{region_name} Local Government RSS Feeds"
    body = ET.SubElement(opml, "body")

    populate_province_outlines(body, province_groups, base_url)
    ET.indent(opml, space="  ")
    return XML_DECLARATION + ET.tostring(opml, encoding="unicode") + "\n"


def suggest_slug(page_url: str) -> str:
    """Derive a clean filename slug from a municipality domain name."""
    host = urlparse(page_url).netloc.lower()
    if host.startswith(TEST_HOST_PREFIX_WWW):
        host = host[len(TEST_HOST_PREFIX_WWW):]

    if host.startswith(TEST_HOST_PREFIX_COMUNE):
        host = host[len(TEST_HOST_PREFIX_COMUNE):]

    host_stem = host.split(".")[0]
    cleaned = NON_ALNUM_PATTERN.sub(HYPHEN, host_stem).strip(HYPHEN)
    return cleaned or "feed"


def run_test_url(
    url: str,
    portal_types: tuple[str, ...],
    mode: SourceMode,
) -> None:
    """Probe a single municipality URL and print a ready-to-paste feeds.json snippet."""
    slug = suggest_slug(url)
    host = urlparse(url).netloc
    suggested_title = f"{TEST_DEFAULT_TITLE_PREFIX} {host}"

    config = FeedConfig(
        default_url=url,
        default_feed_title=suggested_title,
        slug=slug,
        portal_types=portal_types,
        mode=mode,
    )
    result = generate_feed_result(config, url)

    print(f"Detected mode: {result.source_mode.value}")
    if result.matched_api_prefix is not None:
        print(f"Matched Plone API prefix: {result.matched_api_prefix.value}")
    print(f"Items fetched: {result.item_count}")

    if result.sample_titles:
        print("Sample titles:")
        for title in result.sample_titles:
            print(f"  - {title}")

    snippet: dict[str, object] = {
        KEY_SLUG: slug,
        KEY_TITLE: suggested_title,
        KEY_URL: url,
        KEY_MODE: result.source_mode.value,
    }
    if result.source_mode == SourceMode.PLONE_API and result.matched_api_prefix is not None:
        other_prefixes = [
            p.value for p in DEFAULT_API_PREFIX_ORDER if p != result.matched_api_prefix
        ]
        snippet[KEY_PORTAL_TYPES] = list(portal_types)
        snippet[KEY_API_PREFIXES] = [result.matched_api_prefix.value, *other_prefixes]
    elif result.source_mode == SourceMode.MYPORTAL_API and result.matched_tenant:
        snippet[KEY_TENANT] = result.matched_tenant
        snippet[KEY_PORTAL_TYPES] = ["rer_news"]
    elif result.source_mode == SourceMode.WP_API and result.matched_wp_endpoint:
        snippet[KEY_WP_ENDPOINT] = result.matched_wp_endpoint

    print("\nSuggested feeds.json entry:")
    print(json.dumps(snippet, indent=JSON_INDENT, ensure_ascii=False))


def write_viewer_bundle(
    spec: SiteSpec,
    included_outcomes: list[FeedBuildOutcome],
    output_dir: Path,
    viewer_data_dir: Path,
    generated_at_utc: str,
) -> None:
    """Write catalog.json, national/regional/provincial latest JSON, and viewer assets."""
    outcome_by_slug = {outcome.feed.slug: outcome for outcome in included_outcomes}
    included_feeds = tuple(outcome.feed for outcome in included_outcomes)
    region_groups = group_feeds_by_region(included_feeds)

    dated_entries: list[tuple[datetime, dict[str, object]]] = []
    entries_by_region: dict[str, list[tuple[datetime, dict[str, object]]]] = defaultdict(list)
    entries_by_group: dict[tuple[str, str], list[tuple[datetime, dict[str, object]]]] = defaultdict(list)
    max_latest_date = datetime.now(timezone.utc) + timedelta(days=FUTURE_DATE_GRACE_DAYS)

    for outcome in included_outcomes:
        feed = outcome.feed
        region_name = feed.region or DEFAULT_REGION
        region_slug = to_region_slug(region_name)
        province_slug = to_region_slug(feed.province or DEFAULT_GROUP_KEY)
        # Notice boards publish dozens of acts a day and would bury the news.
        if feed.mode in ALBO_MODES:
            continue
        for item in outcome.items:
            # Skip far-future typos or "never-expire" CMS dates (e.g. 2037, 2070) in Latest views.
            if item.pub_date is None or item.pub_date > max_latest_date:
                continue
            entry = serialize_item_dict(item)
            entry["feed_slug"] = feed.slug
            entry["feed_title"] = feed.default_feed_title
            entry[KEY_REGION] = region_name
            entry[KEY_REGION_SLUG] = region_slug
            entry[KEY_PROVINCE] = feed.province
            entry["province_slug"] = province_slug
            pair = (item.pub_date, entry)
            dated_entries.append(pair)
            entries_by_region[region_slug].append(pair)
            entries_by_group[(region_slug, province_slug)].append(pair)

    catalog_regions: list[dict[str, object]] = []
    catalog_feeds: list[dict[str, object]] = []

    for region_name, region_slug, province_groups in region_groups:
        reg_feed_count = 0
        reg_preview_count = 0
        reg_groups_meta: list[dict[str, object]] = []

        for group_label, group_items in province_groups:
            group_code = group_items[0].province or DEFAULT_GROUP_KEY
            group_slug = to_region_slug(group_code)
            group_latest_filename = f"{LATEST_GROUP_PREFIX}{region_slug}-{group_slug}{JSON_EXTENSION}"

            group_entries = entries_by_group.get((region_slug, group_slug), [])
            group_entries.sort(key=lambda pair: pair[0], reverse=True)
            group_payload = {
                "generated_at_utc": generated_at_utc,
                KEY_ITEMS_JSON: [entry for _, entry in group_entries[:GROUP_LATEST_ITEM_LIMIT]],
            }
            (viewer_data_dir / group_latest_filename).write_text(
                json.dumps(group_payload, ensure_ascii=False),
                encoding=OUTPUT_ENCODING,
            )

            reg_groups_meta.append(
                {
                    "slug": group_slug,
                    "label": group_label,
                    "feed_count": len(group_items),
                    "latest_count": min(len(group_entries), GROUP_LATEST_ITEM_LIMIT),
                    "latest_url": f"./{VIEWER_DATA_DIR}/{group_latest_filename}",
                }
            )

            for feed in group_items:
                outcome = outcome_by_slug[feed.slug]
                reg_feed_count += 1
                if outcome.has_preview:
                    reg_preview_count += 1
                catalog_feeds.append(
                    {
                        KEY_SLUG: feed.slug,
                        KEY_TITLE: feed.default_feed_title,
                        KEY_REGION: region_name,
                        KEY_REGION_SLUG: region_slug,
                        KEY_PROVINCE: feed.province,
                        "province_slug": group_slug,
                        "province_label": group_label,
                        KEY_URL: feed.default_url,
                        "rss_url": resolve_feed_href(feed, base_url=None),
                        KEY_MODE: feed.mode.value,
                        "item_count": len(outcome.items),
                        "has_preview": outcome.has_preview,
                    }
                )

        catalog_regions.append(
            {
                "name": region_name,
                KEY_SLUG: region_slug,
                "feed_count": reg_feed_count,
                "preview_count": reg_preview_count,
                "opml_url": f"./{OPML_DIR}/{region_slug}{OPML_EXTENSION}",
                "groups": reg_groups_meta,
            }
        )

    catalog_payload = {
        KEY_SITE_TITLE: spec.site_title,
        KEY_SITE_DESCRIPTION: spec.site_description,
        "generated_at_utc": generated_at_utc,
        "regions": catalog_regions,
        KEY_FEEDS: catalog_feeds,
    }
    (viewer_data_dir / CATALOG_FILENAME).write_text(
        json.dumps(catalog_payload, ensure_ascii=False),
        encoding=OUTPUT_ENCODING,
    )

    dated_entries.sort(key=lambda pair: pair[0], reverse=True)
    latest_payload = {
        "generated_at_utc": generated_at_utc,
        KEY_ITEMS_JSON: [entry for _, entry in dated_entries[:LATEST_ITEM_LIMIT]],
    }
    (viewer_data_dir / LATEST_FILENAME).write_text(
        json.dumps(latest_payload, ensure_ascii=False),
        encoding=OUTPUT_ENCODING,
    )

    for _, region_slug, _ in region_groups:
        reg_entries = entries_by_region.get(region_slug, [])
        reg_entries.sort(key=lambda pair: pair[0], reverse=True)
        reg_payload = {
            "generated_at_utc": generated_at_utc,
            KEY_ITEMS_JSON: [entry for _, entry in reg_entries[:REGION_LATEST_ITEM_LIMIT]],
        }
        (viewer_data_dir / f"{LATEST_REGION_PREFIX}{region_slug}{JSON_EXTENSION}").write_text(
            json.dumps(reg_payload, ensure_ascii=False),
            encoding=OUTPUT_ENCODING,
        )

    for asset_name in (VIEWER_CSS_FILENAME, VIEWER_JS_FILENAME, DASHBOARD_JS_FILENAME):
        shutil.copy2(WEB_ASSETS_DIR / asset_name, output_dir / asset_name)


def load_indicepa_counts() -> dict[str, dict[str, object]]:
    """Load cached official IndicePA municipality counts per 2-letter province."""
    if not INDICEPA_COUNTS_PATH.exists():
        return {}
    raw = json.loads(INDICEPA_COUNTS_PATH.read_text(encoding=OUTPUT_ENCODING))
    provinces = raw.get("provinces")
    return provinces if isinstance(provinces, dict) else {}


def normalize_host_for_count(raw_url: str) -> str:
    """Return lowercase host without leading www. for counting unique comuni."""
    host = urlparse(raw_url).netloc.lower()
    return host[len(TEST_HOST_PREFIX_WWW):] if host.startswith(TEST_HOST_PREFIX_WWW) else host


def compute_feed_timing(
    items: tuple[NormalizedItem, ...],
    max_latest_date: datetime,
) -> tuple[datetime | None, UpdateFrequency, float | None]:
    """Compute most recent valid post timestamp and estimated posting frequency."""
    valid_dates = sorted(
        (
            item.pub_date
            for item in items
            if item.pub_date is not None and item.pub_date <= max_latest_date
        ),
        reverse=True,
    )
    if not valid_dates:
        return None, UpdateFrequency.UNKNOWN, None

    last_updated = valid_dates[0]
    if len(valid_dates) < 2:
        return last_updated, UpdateFrequency.UNKNOWN, None

    span_days = (valid_dates[0] - valid_dates[-1]).total_seconds() / SECONDS_PER_DAY
    avg_days = round(span_days / (len(valid_dates) - 1), 1)
    if avg_days <= FREQ_DAILY_MAX_DAYS:
        freq = UpdateFrequency.DAILY
    elif avg_days <= FREQ_FEW_WEEK_MAX_DAYS:
        freq = UpdateFrequency.FEW_TIMES_WEEK
    elif avg_days <= FREQ_WEEKLY_MAX_DAYS:
        freq = UpdateFrequency.WEEKLY
    elif avg_days <= FREQ_MONTHLY_MAX_DAYS:
        freq = UpdateFrequency.MONTHLY
    else:
        freq = UpdateFrequency.RARE

    return last_updated, freq, avg_days


def classify_freshness_bucket(last_updated: datetime | None, now_utc: datetime) -> str:
    """Bucket a feed's most recent post date into a freshness window."""
    if last_updated is None:
        return "undated"

    age_days = (now_utc - last_updated).total_seconds() / SECONDS_PER_DAY
    if age_days <= FRESH_24H_DAYS:
        return "last_24h"
    if age_days <= FRESH_7D_DAYS:
        return "last_7d"
    if age_days <= FRESH_30D_DAYS:
        return "last_30d"
    return "older"


def render_dashboard_html(spec: SiteSpec, generated_at_utc: str) -> str:
    """Render the static coverage and feed-health dashboard shell."""
    escaped_title = html.escape(spec.site_title)
    return f"""<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Coverage Dashboard · {escaped_title}</title>
  <link rel="stylesheet" href="./{VIEWER_CSS_FILENAME}">
  <script defer src="./{DASHBOARD_JS_FILENAME}"></script>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div>
        <h1>Coverage &amp; Feed Health Dashboard</h1>
        <p id="dash-summary" class="topbar-sub">Loading dashboard metrics (updated {html.escape(generated_at_utc)})...</p>
      </div>
      <div class="topbar-actions">
        <a class="btn" href="./{INDEX_FILENAME}">Back to News Viewer</a>
        <a class="btn btn-primary" href="./{OPML_FILENAME}">Download all ({OPML_FILENAME})</a>
      </div>
    </div>
  </header>

  <main id="dashboard-root" class="dash-main">
    <p class="empty-state">Loading dashboard data...</p>
  </main>
</body>
</html>
"""


def write_dashboard_bundle(
    spec: SiteSpec,
    all_outcomes: list[FeedBuildOutcome],
    output_dir: Path,
    viewer_data_dir: Path,
    generated_at_utc: str,
) -> None:
    """Write viewer-data/dashboard.json and dashboard.html with province and feed metrics."""
    now_utc = datetime.now(timezone.utc)
    max_latest_date = now_utc + timedelta(days=FUTURE_DATE_GRACE_DAYS)
    official_provinces = load_indicepa_counts()
    institutional_groups = {GROUP_REGIONE, GROUP_PROVINCE, GROUP_UNIVERSITA}

    mode_counts: dict[str, int] = defaultdict(int)
    cms_stats: dict[str, dict[str, object]] = {}
    freshness_counts: dict[str, int] = defaultdict(int)
    frequency_counts: dict[str, int] = defaultdict(int)

    native_total = 0
    generated_total = 0
    ok_total = 0
    no_preview_total = 0
    failed_total = 0
    comuni_hosts: set[str] = set()

    province_stats: dict[str, dict[str, object]] = {}
    for prov_code, info in official_provinces.items():
        reg_name = str(info.get("region") or DEFAULT_REGION)
        province_stats[prov_code] = {
            KEY_PROVINCE: prov_code,
            "province_label": format_group_label(prov_code, reg_name),
            "province_slug": to_region_slug(prov_code),
            KEY_REGION: reg_name,
            KEY_REGION_SLUG: to_region_slug(reg_name),
            "official_comuni": int(info.get("official_comuni", 0)),
            "_hosts": set(),
            "native_count": 0,
            "generated_count": 0,
            "ok_count": 0,
            "no_preview_count": 0,
            "failed_count": 0,
            "_latest_dt": None,
        }

    feed_rows: list[dict[str, object]] = []
    for outcome in all_outcomes:
        feed = outcome.feed
        region_name = feed.region or DEFAULT_REGION
        region_slug = to_region_slug(region_name)
        province_code = feed.province or DEFAULT_GROUP_KEY
        province_label = format_group_label(province_code, region_name)

        kind = FeedKind.NATIVE if feed.mode == SourceMode.NATIVE_RSS else FeedKind.GENERATED
        if not outcome.included:
            status = FeedStatus.FAILED
            failed_total += 1
        elif feed.mode == SourceMode.NATIVE_RSS and not outcome.has_preview:
            status = FeedStatus.NO_PREVIEW
            no_preview_total += 1
        else:
            status = FeedStatus.OK
            ok_total += 1

        if kind == FeedKind.NATIVE:
            native_total += 1
        else:
            generated_total += 1

        mode_counts[feed.mode.value] += 1
        last_updated, freq, avg_days = compute_feed_timing(outcome.items, max_latest_date)
        cms_name = feed.cms or UNIDENTIFIED_CMS
        cstat = cms_stats.setdefault(
            cms_name,
            {
                "cms": cms_name,
                "feed_count": 0,
                "native_count": 0,
                "generated_count": 0,
                "ok_count": 0,
                "no_preview_count": 0,
                "failed_count": 0,
                "_modes": defaultdict(int),
                "_regions": defaultdict(int),
                "_latest_dt": None,
            },
        )
        cstat["feed_count"] += 1
        cstat["native_count" if kind == FeedKind.NATIVE else "generated_count"] += 1
        cstat[f"{status.value}_count"] += 1
        cstat["_modes"][feed.mode.value] += 1
        cstat["_regions"][region_name] += 1
        prev_cms_dt = cstat["_latest_dt"]
        if last_updated is not None and (prev_cms_dt is None or last_updated > prev_cms_dt):
            cstat["_latest_dt"] = last_updated
        freshness_counts[classify_freshness_bucket(last_updated, now_utc)] += 1
        frequency_counts[freq.value] += 1

        # Albi often sit on a vendor's host, which is not a comune of its own.
        host = "" if feed.mode in ALBO_MODES else normalize_host_for_count(feed.default_url)
        if province_code not in institutional_groups and host:
            comuni_hosts.add(host)

        if province_code in province_stats:
            pstat = province_stats[province_code]
            if host:
                pstat["_hosts"].add(host)
            if kind == FeedKind.NATIVE:
                pstat["native_count"] += 1
            else:
                pstat["generated_count"] += 1
            if status == FeedStatus.OK:
                pstat["ok_count"] += 1
            elif status == FeedStatus.NO_PREVIEW:
                pstat["no_preview_count"] += 1
            else:
                pstat["failed_count"] += 1
            prev_dt = pstat["_latest_dt"]
            if last_updated is not None and (prev_dt is None or last_updated > prev_dt):
                pstat["_latest_dt"] = last_updated

        feed_rows.append(
            {
                KEY_SLUG: feed.slug,
                KEY_TITLE: feed.default_feed_title,
                KEY_REGION: region_name,
                KEY_REGION_SLUG: region_slug,
                KEY_PROVINCE: province_code,
                "province_slug": to_region_slug(province_code),
                "province_label": province_label,
                KEY_MODE: feed.mode.value,
                KEY_CMS: cms_name,
                "kind": kind.value,
                "status": status.value,
                "item_count": len(outcome.items),
                "last_updated": last_updated.isoformat() if last_updated is not None else None,
                "frequency": freq.value,
                "avg_interval_days": avg_days,
                "rss_url": resolve_feed_href(feed, base_url=None),
                KEY_URL: feed.default_url,
            }
        )

    province_rows: list[dict[str, object]] = []
    for pstat in province_stats.values():
        official = int(pstat["official_comuni"])
        configured = len(pstat.pop("_hosts"))
        latest_dt = pstat.pop("_latest_dt")
        pstat["configured_comuni"] = configured
        pstat["coverage_pct"] = (
            round((configured * PERCENT_SCALE) / official, 1) if official > 0 else 0.0
        )
        pstat["latest_post_at"] = latest_dt.isoformat() if latest_dt is not None else None
        province_rows.append(pstat)

    province_rows.sort(key=lambda row: (str(row[KEY_REGION]).lower(), str(row[KEY_PROVINCE])))

    cms_rows: list[dict[str, object]] = []
    for cstat in cms_stats.values():
        modes = cstat.pop("_modes")
        regions = cstat.pop("_regions")
        latest_dt = cstat.pop("_latest_dt")
        cstat["share_pct"] = round((int(cstat["feed_count"]) * PERCENT_SCALE) / len(all_outcomes), 1)
        cstat["modes"] = dict(sorted(modes.items(), key=lambda kv: -kv[1]))
        cstat["region_count"] = len(regions)
        cstat["top_regions"] = [
            name for name, _ in sorted(regions.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_CMS_REGIONS]
        ]
        cstat["latest_post_at"] = latest_dt.isoformat() if latest_dt is not None else None
        cms_rows.append(cstat)
    cms_rows.sort(key=lambda row: (-int(row["feed_count"]), str(row["cms"])))
    feed_rows.sort(key=lambda row: (str(row[KEY_REGION]).lower(), str(row[KEY_TITLE]).lower()))

    official_total = sum(int(row["official_comuni"]) for row in province_rows)
    dashboard_payload = {
        "generated_at_utc": generated_at_utc,
        "summary": {
            "official_comuni_total": official_total,
            "configured_comuni_total": len(comuni_hosts),
            "configured_total": len(all_outcomes),
            "native_total": native_total,
            "generated_total": generated_total,
            "ok_total": ok_total,
            "no_preview_total": no_preview_total,
            "failed_total": failed_total,
            "mode_counts": dict(sorted(mode_counts.items())),
            "cms_identified_total": sum(
                int(row["feed_count"]) for row in cms_rows if row["cms"] != UNIDENTIFIED_CMS
            ),
            "freshness_counts": dict(freshness_counts),
            "frequency_counts": dict(frequency_counts),
            "cron_schedule": BUILD_CRON_LABEL,
        },
        "provinces": province_rows,
        "platforms": cms_rows,
        KEY_FEEDS: feed_rows,
    }
    (viewer_data_dir / DASHBOARD_JSON_FILENAME).write_text(
        json.dumps(dashboard_payload, ensure_ascii=False),
        encoding=OUTPUT_ENCODING,
    )
    (output_dir / DASHBOARD_FILENAME).write_text(
        render_dashboard_html(spec, generated_at_utc),
        encoding=OUTPUT_ENCODING,
    )


def build_site(
    config_path: Path,
    output_dir: Path,
    fallback_base_url: str | None,
    workers: int,
    failure_policy: FailurePolicy,
) -> None:
    """Generate all RSS feeds in parallel, then emit viewer assets, index.html, and feeds.opml."""
    spec = load_site_spec(config_path)
    geo_count = sum(1 for feed in spec.feeds if feed.geo_restricted)
    if geo_count:
        proxy_state = "via proxy" if os.environ.get(GEO_PROXY_ENV, "").strip() else (
            f"{GEO_PROXY_ENV} not set, using fallbacks only"
        )
        print(f"{geo_count} geo-restricted feeds: {proxy_state}")
    output_dir.mkdir(parents=True, exist_ok=True)
    viewer_data_dir = output_dir / VIEWER_DATA_DIR
    viewer_data_dir.mkdir(parents=True, exist_ok=True)

    # Spread requests across consortium hosts instead of hitting one region in a burst.
    fetch_order = sorted(spec.feeds, key=lambda feed: zlib.crc32(feed.slug.encode(OUTPUT_ENCODING)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        outcomes = list(
            executor.map(
                lambda feed: build_single_feed(
                    feed,
                    output_dir,
                    viewer_data_dir,
                    fallback_base_url,
                ),
                fetch_order,
            )
        )

    for endpoint in unavailable_servers():
        print(f"::warning::Server {endpoint} stopped answering; its remaining feeds were skipped")

    included_outcomes: list[FeedBuildOutcome] = []
    failed_feeds: list[FeedBuildOutcome] = []

    for outcome in outcomes:
        if outcome.included:
            print(outcome.summary)
            included_outcomes.append(outcome)
            continue

        print(outcome.summary, file=sys.stderr)
        failed_feeds.append(outcome)

    if failed_feeds and failure_policy == FailurePolicy.STRICT:
        raise RuntimeError(
            f"{len(failed_feeds)} feed(s) failed under strict failure policy"
        )

    included_feeds = tuple(outcome.feed for outcome in included_outcomes)
    generated_included = sum(
        1 for feed in included_feeds if feed.mode != SourceMode.NATIVE_RSS
    )
    if not included_feeds or (
        any(f.mode != SourceMode.NATIVE_RSS for f in spec.feeds)
        and generated_included == 0
    ):
        raise RuntimeError("No generated RSS feeds succeeded; aborting build")

    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_viewer_bundle(
        spec,
        included_outcomes,
        output_dir,
        viewer_data_dir,
        timestamp_utc,
    )
    write_dashboard_bundle(
        spec,
        outcomes,
        output_dir,
        viewer_data_dir,
        timestamp_utc,
    )
    # News and notice boards get separate bundles, so subscribing to one skips the other.
    news_feeds = tuple(feed for feed in included_feeds if feed.mode not in ALBO_MODES)
    albo_feeds = tuple(feed for feed in included_feeds if feed.mode in ALBO_MODES)
    (output_dir / INDEX_FILENAME).write_text(
        render_index_html(spec, news_feeds, timestamp_utc),
        encoding=OUTPUT_ENCODING,
    )
    (output_dir / OPML_FILENAME).write_text(
        render_opml(spec.site_title, news_feeds, fallback_base_url),
        encoding=OUTPUT_ENCODING,
    )
    (output_dir / ALBO_OPML_FILENAME).write_text(
        render_opml(f"Albo Pretorio · {spec.site_title}", albo_feeds, fallback_base_url),
        encoding=OUTPUT_ENCODING,
    )
    opml_dir = output_dir / OPML_DIR
    opml_dir.mkdir(parents=True, exist_ok=True)
    for region_name, region_slug, province_groups in group_feeds_by_region(news_feeds):
        (opml_dir / f"{region_slug}{OPML_EXTENSION}").write_text(
            render_region_opml(region_name, province_groups, fallback_base_url),
            encoding=OUTPUT_ENCODING,
        )
    preview_count = sum(1 for outcome in included_outcomes if outcome.has_preview)
    print(
        f"Built {len(included_feeds)}/{len(spec.feeds)} feeds "
        f"({preview_count} with inline previews, {len(failed_feeds)} omitted), "
        f"{INDEX_FILENAME}, and {OPML_FILENAME} in {output_dir}"
    )


def parse_args() -> argparse.Namespace:
    """Parse CLI options for batch site building or single-URL discovery."""
    parser = argparse.ArgumentParser(
        description="Build municipal/regional RSS feeds, index.html, and feeds.opml."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to feeds.json configuration file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where .rss, index.html, and feeds.opml are written.",
    )
    parser.add_argument(
        "--fallback-base-url",
        default=None,
        help="Base GitHub Pages URL used for OPML links and transient fetch fallbacks.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="Number of concurrent threads for fetching feeds.",
    )
    parser.add_argument(
        "--failure-policy",
        choices=[policy.value for policy in FailurePolicy],
        default=FailurePolicy.TOLERANT.value,
        help="Whether to omit a single failed feed (tolerant) or fail the build (strict).",
    )
    parser.add_argument(
        "--test-url",
        default=None,
        help="Probe a single municipality URL and print a feeds.json snippet.",
    )
    parser.add_argument(
        "--portal-type",
        action="append",
        dest="portal_types",
        default=None,
        help="Plone portal_type to request during --test-url (repeatable).",
    )
    parser.add_argument(
        "--mode",
        choices=[item.value for item in SourceMode],
        default=SourceMode.AUTO.value,
        help="Extraction mode to use during --test-url.",
    )
    return parser.parse_args()


def main() -> None:
    """Entry point for build_feeds.py."""
    args = parse_args()

    if args.test_url:
        portal_types = (
            tuple(args.portal_types) if args.portal_types else DEFAULT_PORTAL_TYPES
        )
        run_test_url(args.test_url, portal_types, SourceMode(args.mode))
        return

    build_site(
        config_path=args.config,
        output_dir=args.output_dir,
        fallback_base_url=args.fallback_base_url,
        workers=args.workers,
        failure_policy=FailurePolicy(args.failure_policy),
    )


if __name__ == "__main__":
    main()
