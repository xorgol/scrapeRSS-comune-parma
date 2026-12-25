"""Discover compatible municipal RSS/API/HTML feeds across any Italian region via IndicePA."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass
from enum import Enum
import io
import ipaddress
import json
from pathlib import Path
import re
import socket
import threading
import unicodedata
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
import zlib

from bs4 import BeautifulSoup
import requests

from cms_detect import UNIDENTIFIED as UNIDENTIFIED_CMS, detect_cms
from plone_rss import (
    ALBO_MODES,
    ApiPrefix,
    DEFAULT_MAX_ITEMS,
    DEFAULT_PORTAL_TYPES,
    HTML_PARSER,
    MYPORTAL_CONTENT_SUFFIX,
    MYPORTAL_DEFAULT_TYPES,
    MYPORTAL_PARAM_DESC,
    MYPORTAL_PARAM_NOT_HIDDEN,
    MYPORTAL_PARAM_PAGE,
    MYPORTAL_PARAM_SORT_BY,
    MYPORTAL_PARAM_TYPE,
    MYPORTAL_PREFIX,
    MYPORTAL_SORT_FIELD,
    MYPORTAL_TENANT_PATTERN,
    MYPORTAL_TRUE,
    OPENCITY_QUERY_TEMPLATE,
    OPENCITY_SEARCH_PREFIX,
    OUTPUT_ENCODING,
    SEARCH_ENDPOINT,
    SourceMode,
    WP_API_PREFIX,
    WP_DEFAULT_ENDPOINTS,
    WP_PARAM_PER_PAGE,
    decode_html_response,
    parse_bootstrap_html,
)

INDICEPA_AMMINISTRAZIONI_URL = (
    "https://indicepa.gov.it/ipa-dati/dataset/502ff370-1b2c-4310-94c7-f39ceb7500e3/"
    "resource/3ed63523-ff9c-41f6-a6fe-980f3d9e501f/download/amministrazioni.txt"
)
ISTAT_COMUNI_CATEGORY = "Comuni e loro Consorzi e Associazioni"
ISTAT_REGIONE_CATEGORY = "Regioni, Province Autonome e loro Consorzi e Associazioni"
ISTAT_PROVINCE_CATEGORY = "Province e loro Consorzi e Associazioni"
ISTAT_CITTA_METROPOLITANE_CATEGORY = "Citta' Metropolitane"
ISTAT_UNIVERSITA_CATEGORY = "Universita' e Istituti di Istruzione Universitaria Pubblici"
ISTAT_DSU_CATEGORY = "Agenzie, Enti e Consorzi Pubblici per il Diritto allo Studio Universitario"

COMUNE_NAME_PREFIX = "comune di "
REGIONE_NAME_PREFIXES = (
    "regione ",
    "provincia autonoma ",
    "consiglio regionale ",
    "assemblea legislativa",
    "assemblea regionale",
)
PROVINCE_NAME_PREFIXES = ("provincia ", "libero consorzio ")

GROUP_REGIONE = "Regione"
GROUP_PROVINCE = "Province"
GROUP_UNIVERSITA = "Università"
INSTITUTIONAL_GROUPS = frozenset({GROUP_REGIONE, GROUP_PROVINCE, GROUP_UNIVERSITA})


class EntityScope(str, Enum):
    """Which administrative entity tiers to discover in each region."""

    FULL_REGION = "full_region"
    COMUNI_ONLY = "comuni_only"


class PreserveMode(str, Enum):
    """Whether to re-probe target regions fully or keep all existing entries."""

    REPLACE_REGION = "replace_region"
    MISSING_ONLY = "missing_only"


DEFAULT_REGION = "Emilia-Romagna"
DEFAULT_OUTPUT_PATH = Path("feeds.json")
DEFAULT_WORKERS = 32
# Shared hosting platforms (e.g. Siscom, ~500 comuni on two servers) drop
# connections when many portals on the same server are probed at once.
MAX_PROBES_PER_SERVER = 3
DISCOVERY_TIMEOUT_SECONDS = 10
INDICEPA_TIMEOUT_SECONDS = 30
MIN_HTML_CARD_COUNT = 2
SAMPLE_BATCH_SIZE = 2
JSON_INDENT = 2
MAX_SLUG_LENGTH = 64
DUPLICATE_SLUG_START = 2
REGION_SEPARATOR = ","
MULTI_REGION_SITE_TITLE = "Italian Local Government RSS Feeds"
MULTI_REGION_SITE_DESCRIPTION = (
    "RSS 2.0 feeds for Italian Regions, Provinces, Universities, and Municipalities "
    "— built via GitHub Actions and GitHub Pages."
)

USER_AGENT = "pyRSS-RegionDiscovery/2.0"
HEADER_USER_AGENT = "User-Agent"
HEADER_ACCEPT = "Accept"
ACCEPT_JSON = "application/json"
ACCEPT_XML = "application/rss+xml, application/atom+xml, application/xml, text/xml"

COL_COD_AMM = "cod_amm"
COL_DES_AMM = "des_amm"
COL_PROVINCE = "Provincia"
COL_REGION = "Regione"
COL_WEBSITE = "sito_istituzionale"
COL_ISTAT_TYPE = "tipologia_istat"

RSS_MIME_TYPES = frozenset({"application/rss+xml", "application/atom+xml"})
NEWS_KEYWORDS = ("notizi", "novit", "news", "comunicat", "feed", "rss")
LOW_PRIORITY_RSS_KEYWORDS = ("bandi", "albo", "gare", "appalt", "concors", "comments", "commenti")

COMMON_NATIVE_RSS_PATHS = (
    "/it/news/feed",
    "/feed/",
    "/salastampa/comunicati/RSS",
    "/novita/notizie/RSS",
    "/notizie/RSS",
    "/files/rss/notizie.xml",
    "/RSSNews",
    "/rss.xml",
    "/?type=100",
)
RSS_INDEX_PATH_SUFFIXES = ("/feeds", "/feeds/", "/feed-rss", "/feed-rss/")
FVG_ENTITY_API_PATH = "/core/entity/it/"
FVG_LANG_PLACEHOLDER = "__lang__"
FVG_LANG_IT = "it"
FVG_FEED_KEY = "feed"
BOOTSTRAP_NEWS_PATHS = (
    "/novita/notizie",
    "/Novita/Notizie",
    "/it/novita/notizie",
    "/it/news",
    "/notizie",
    "/novita",
    "/novita/",
)
BOOTSTRAP_LINK_HREF_HINT = "egschtst6.hbl"
BOOTSTRAP_HALLEY_HREF_HINT = "elenco_news.php"
BOOTSTRAP_LINK_TEXT_HINT = "tutte le novità"
BOOTSTRAP_EXACT_LINK_TEXTS = frozenset(
    {"novità", "novita", "notizie", "tutte le novità", "tutte le notizie", "news"}
)
BOOTSTRAP_LINK_PATH_SUFFIXES = (
    "/novita",
    "/novita/",
    "/novità",
    "/novità/",
    "/novit%c3%a0",
    "/novit%c3%a0/",
    "/notizie",
    "/notizie/",
    "/novita.html",
    "/notizie.html",
)
ALL_REGIONS_TOKEN = "all"

# Hosting networks that drop connections from outside Italy/Europe (verified with
# check-host.net, December 2026: HTTP 200 from Italy, timeouts from US nodes).
# Feeds hosted here get "geo_restricted": true and are fetched via EU_PROXY_URL in CI.
GEO_RESTRICTED_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "93.56.55.0/24",  # Fastweb: ~370 Design Comuni portals (Veneto, FE, VV, LE, ...)
        "92.223.222.0/24",  # Italy-only: Zagarolo, Bronte, Licata, Naro, ...
        "195.231.87.0/24",  # Vobbia, Arquata Scrivia
        "217.147.144.0/22",  # Valle d'Aosta comuni (Courmayeur, Charvensod, ...)
        "81.126.137.47/32",  # Comune di Catania (Italy-only)
        "95.157.78.56/32",  # Comune di Lago (Italy-only)
        "193.43.173.250/32",  # Comune di Lignano Sabbiadoro
    )
)
KEY_GEO_RESTRICTED = "geo_restricted"
KEY_CMS = "cms"
KEY_URL = "url"
KEY_FEED_URL = "feed_url"
KEY_MODE = "mode"
PLONE_PREFIX_ORDER = (ApiPrefix.PLUS_API, ApiPrefix.API)

SLUG_CLEAN_PATTERN = re.compile(r"[^a-z0-9]+")
ORIGIN_PATTERN = re.compile(r"^(https?://[^/]+)")
HYPHEN = "-"
EMPTY_STRING = ""


@dataclass(frozen=True)
class MunicipalityRow:
    """One public entity entry filtered from the IndicePA dataset."""

    name: str
    province: str
    website: str
    region: str = DEFAULT_REGION
    cod_amm: str = EMPTY_STRING


@dataclass(frozen=True)
class DiscoveryOutcome:
    """Outcome of probing a single municipality or institution portal."""

    municipality: MunicipalityRow
    status: str
    entry: dict[str, object] | None
    detail: str = EMPTY_STRING


def classify_entity_group(
    category: str,
    name: str,
    province_code: str,
    scope: EntityScope,
) -> str | None:
    """Map an IndicePA row to its feed group code, or None to exclude."""
    lower_name = name.lower()
    if category == ISTAT_COMUNI_CATEGORY:
        return province_code if lower_name.startswith(COMUNE_NAME_PREFIX) else None

    if scope != EntityScope.FULL_REGION:
        return None

    if category == ISTAT_REGIONE_CATEGORY:
        return GROUP_REGIONE if lower_name.startswith(REGIONE_NAME_PREFIXES) else None

    if category == ISTAT_CITTA_METROPOLITANE_CATEGORY:
        return GROUP_PROVINCE

    if category == ISTAT_PROVINCE_CATEGORY:
        return GROUP_PROVINCE if lower_name.startswith(PROVINCE_NAME_PREFIXES) else None

    if category in (ISTAT_UNIVERSITA_CATEGORY, ISTAT_DSU_CATEGORY):
        return GROUP_UNIVERSITA

    return None


def fetch_indicepa_entities(
    regions: tuple[str, ...],
    province_filter: str | None,
    scope: EntityScope,
) -> list[MunicipalityRow]:
    """Download IndicePA amministrazioni.txt and filter target entities by region."""
    response = requests.get(
        INDICEPA_AMMINISTRAZIONI_URL,
        headers={HEADER_USER_AGENT: USER_AGENT},
        timeout=INDICEPA_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    raw_text = response.content.decode("utf-8-sig", errors="replace")

    reader = csv.DictReader(io.StringIO(raw_text), delimiter="\t")
    include_all = len(regions) == 1 and regions[0].strip().lower() == ALL_REGIONS_TOKEN
    target_regions = {region.strip().lower() for region in regions if region.strip()}
    target_province = province_filter.strip().upper() if province_filter else None

    rows: list[MunicipalityRow] = []
    for row in reader:
        region_name = (row.get(COL_REGION) or EMPTY_STRING).strip()
        if not include_all and region_name.lower() not in target_regions:
            continue

        name = (row.get(COL_DES_AMM) or EMPTY_STRING).strip()
        province_code = (row.get(COL_PROVINCE) or EMPTY_STRING).strip().upper()
        category = (row.get(COL_ISTAT_TYPE) or EMPTY_STRING).strip()

        # When filtering by a 2-letter province code, restrict to that province's comuni.
        active_scope = EntityScope.COMUNI_ONLY if target_province else scope
        group = classify_entity_group(category, name, province_code, active_scope)
        if not group:
            continue

        if target_province and group != target_province:
            continue

        website = (row.get(COL_WEBSITE) or EMPTY_STRING).strip()
        cod_amm = (row.get(COL_COD_AMM) or EMPTY_STRING).strip()
        rows.append(
            MunicipalityRow(
                name=name,
                province=group,
                website=website,
                region=region_name,
                cod_amm=cod_amm,
            )
        )

    return rows


def fetch_indicepa_municipalities(region: str, province_filter: str | None) -> list[MunicipalityRow]:
    """Compatibility wrapper returning municipalities for a single region."""
    return fetch_indicepa_entities((region,), province_filter, EntityScope.COMUNI_ONLY)


def to_ascii_slug(entity_name: str) -> str:
    """Convert an entity or municipality name into a bounded ASCII slug."""
    stripped = entity_name.strip()
    if stripped.lower().startswith(COMUNE_NAME_PREFIX):
        stripped = stripped[len(COMUNE_NAME_PREFIX):]

    normalized = unicodedata.normalize("NFKD", stripped).encode("ascii", "ignore").decode("ascii")
    slug = SLUG_CLEAN_PATTERN.sub(HYPHEN, normalized.lower()).strip(HYPHEN)
    if len(slug) > MAX_SLUG_LENGTH:
        # Trim at a word boundary so institutional slugs stay readable.
        trimmed = slug[:MAX_SLUG_LENGTH]
        slug = trimmed.rsplit(HYPHEN, 1)[0] if HYPHEN in trimmed else trimmed
        slug = slug.strip(HYPHEN)

    return slug or "comune"


def normalize_host(raw_url: str) -> str:
    """Return a canonical lowercase host without leading 'www.' for deduplication."""
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
    host = parsed.netloc.lower()
    return host[4:] if host.startswith("www.") else host


def extract_origin(final_url: str) -> str:
    """Extract scheme://host from a resolved URL."""
    match = ORIGIN_PATTERN.match(final_url)
    return match.group(1) if match else final_url.rstrip("/")


def homepage_candidates(website: str) -> list[str]:
    """Return URLs to try for an IndicePA website value, most specific first.

    IndicePA values are often stale or odd ("HTTPS://...", deep paths such as
    /hh/index.php that now 404, or a host missing its "www."), so after the
    value itself try the site root over HTTPS/HTTP and the www-toggled host.
    """
    clean_site = website.strip().rstrip("/")
    if not clean_site:
        return []

    scheme_match = re.match(r"(?i)^(https?)://", clean_site)
    if scheme_match:
        clean_site = scheme_match.group(1).lower() + clean_site[scheme_match.end(1):]
    else:
        clean_site = f"https://{clean_site}"

    parsed = urlparse(clean_site)
    host = (parsed.hostname or EMPTY_STRING).lower()
    if not host:
        return []
    if not parsed.path:
        clean_site = f"{clean_site}/"

    alt_host = host[len("www."):] if host.startswith("www.") else f"www.{host}"
    candidates = [
        clean_site,
        f"https://{host}/",
        f"http://{host}/",
        f"https://{alt_host}/",
        f"http://{alt_host}/",
    ]
    return list(dict.fromkeys(candidates))


def fetch_homepage(website: str, session: requests.Session) -> tuple[str, str] | None:
    """Fetch the homepage over HTTPS (falling back to HTTP) and return (final_url, html)."""
    for candidate in homepage_candidates(website):
        try:
            resp = session.get(
                candidate,
                timeout=DISCOVERY_TIMEOUT_SECONDS,
                allow_redirects=True,
            )
            if resp.ok and resp.text:
                return resp.url, decode_html_response(resp)
        except requests.RequestException:
            continue

    return None


def score_rss_candidate(url: str, label: str) -> tuple[int, str]:
    """Rank candidate RSS URLs so general news feeds win over narrow tender/bando feeds."""
    combined = f"{url} {label}".lower()
    score = 0
    if any(word in combined for word in NEWS_KEYWORDS):
        score -= 2
    if any(word in combined for word in LOW_PRIORITY_RSS_KEYWORDS):
        score += 3
    return (score, url)


def is_valid_xml_feed(url: str, session: requests.Session) -> bool:
    """Confirm that a candidate RSS/Atom URL returns valid XML with at least one entry."""
    try:
        resp = session.get(
            url,
            headers={HEADER_ACCEPT: ACCEPT_XML},
            timeout=DISCOVERY_TIMEOUT_SECONDS,
            allow_redirects=True,
        )
        if not resp.ok or not resp.text.strip():
            return False

        root = ET.fromstring(resp.content)
        tag = root.tag.lower().split("}")[-1]
        if tag not in ("rss", "feed", "rdf"):
            return False

        has_items = root.find(".//item") is not None or root.find(".//{http://www.w3.org/2005/Atom}entry") is not None
        return has_items
    except Exception:
        return False


def detect_fvg_backoffice_rss(origin: str, session: requests.Session) -> str | None:
    """Return the official backoffice RSS URL from FVG Insiel Angular portals."""
    try:
        resp = session.get(
            f"{origin}{FVG_ENTITY_API_PATH}",
            headers={HEADER_ACCEPT: ACCEPT_JSON},
            timeout=DISCOVERY_TIMEOUT_SECONDS,
        )
        if not resp.ok:
            return None

        payload = resp.json()
        raw_feed = payload.get(FVG_FEED_KEY) if isinstance(payload, dict) else None
        if isinstance(raw_feed, str) and raw_feed.strip():
            return raw_feed.strip().replace(FVG_LANG_PLACEHOLDER, FVG_LANG_IT)
    except Exception:
        return None

    return None


def detect_native_rss(
    origin: str,
    home_url: str,
    home_soup: BeautifulSoup,
    session: requests.Session,
) -> str | None:
    """Find and validate an official native RSS/Atom feed for a municipality."""
    candidates: list[tuple[int, str]] = []
    seen_urls: set[str] = set()

    def add_candidate(raw_href: str, label: str, base_priority: int) -> None:
        full_url = urljoin(home_url, raw_href.strip())
        if not full_url.startswith(("http://", "https://")) or full_url in seen_urls:
            return
        seen_urls.add(full_url)
        score, _ = score_rss_candidate(full_url, label)
        candidates.append((base_priority + score, full_url))

    fvg_rss = detect_fvg_backoffice_rss(origin, session)
    if fvg_rss is not None:
        add_candidate(fvg_rss, EMPTY_STRING, base_priority=0)

    for link in home_soup.find_all("link", rel=True):
        rel_tokens = [token.lower() for token in link.get("rel", [])]
        if "alternate" not in rel_tokens:
            continue
        if (link.get("type") or EMPTY_STRING).lower() not in RSS_MIME_TYPES:
            continue
        href = link.get("href")
        if href:
            add_candidate(href, link.get("title") or EMPTY_STRING, base_priority=0)

    # Check if homepage links to a /feeds aggregator page (e.g. Maggioli /it/feeds).
    for anchor in home_soup.find_all("a", href=True):
        href = anchor.get("href") or EMPTY_STRING
        if "/feeds" in href.lower() or "rss" in href.lower():
            feeds_url = urljoin(home_url, href)
            if feeds_url.endswith(RSS_INDEX_PATH_SUFFIXES):
                try:
                    sub_resp = session.get(feeds_url, timeout=DISCOVERY_TIMEOUT_SECONDS)
                    if sub_resp.ok:
                        sub_soup = BeautifulSoup(sub_resp.text, HTML_PARSER)
                        for sub_a in sub_soup.find_all("a", href=True):
                            sub_href = sub_a.get("href") or EMPTY_STRING
                            if "feed" in sub_href.lower() or "rss" in sub_href.lower():
                                add_candidate(sub_href, sub_a.get_text(strip=True), base_priority=1)
                except requests.RequestException:
                    pass

    for path in COMMON_NATIVE_RSS_PATHS:
        add_candidate(f"{origin}{path}", path, base_priority=4)

    for _, candidate_url in sorted(candidates, key=lambda item: item[0]):
        if is_valid_xml_feed(candidate_url, session):
            return candidate_url

    return None


def detect_plone_api(origin: str, session: requests.Session) -> ApiPrefix | None:
    """Return the working Plone REST API prefix if the portal exposes News Items."""
    params = {
        "portal_type": list(DEFAULT_PORTAL_TYPES),
        "sort_on": "effective",
        "sort_order": "descending",
        "b_size": SAMPLE_BATCH_SIZE,
    }
    for prefix in PLONE_PREFIX_ORDER:
        api_url = f"{origin}{prefix.value}/{SEARCH_ENDPOINT}"
        try:
            resp = session.get(
                api_url,
                params=params,
                headers={HEADER_ACCEPT: ACCEPT_JSON},
                timeout=DISCOVERY_TIMEOUT_SECONDS,
            )
            if not resp.ok:
                continue
            payload = resp.json()
            if isinstance(payload, dict) and payload.get("items"):
                return prefix
        except Exception:
            continue

    return None


def detect_opencity_api(origin: str, session: requests.Session) -> bool:
    """Return True if the portal exposes OpenCity / OpenPA v2 articles."""
    from urllib.parse import quote

    query_str = OPENCITY_QUERY_TEMPLATE.format(limit=SAMPLE_BATCH_SIZE)
    api_url = f"{origin}{OPENCITY_SEARCH_PREFIX}{quote(query_str, safe=EMPTY_STRING)}"
    try:
        resp = session.get(
            api_url,
            headers={HEADER_ACCEPT: ACCEPT_JSON},
            timeout=DISCOVERY_TIMEOUT_SECONDS,
        )
        if not resp.ok:
            return False
        payload = resp.json()
        return isinstance(payload, dict) and bool(payload.get("searchHits"))
    except Exception:
        return False


def detect_myportal_api(
    origin: str,
    home_html: str,
    session: requests.Session,
    fallback_tenant: str = EMPTY_STRING,
) -> tuple[str, str] | None:
    """Return (tenant, content_type) if the portal runs Lepida/Veneto MyPortal with news."""
    match = MYPORTAL_TENANT_PATTERN.search(home_html)
    if match is not None:
        tenant = match.group(1)
    elif fallback_tenant and "myportal" in home_html.lower():
        tenant = fallback_tenant.upper()
    else:
        return None

    api_url = f"{origin}{MYPORTAL_PREFIX}{tenant}{MYPORTAL_CONTENT_SUFFIX}"

    for content_type in MYPORTAL_DEFAULT_TYPES:
        try:
            resp = session.get(
                api_url,
                params={
                    MYPORTAL_PARAM_TYPE: content_type,
                    MYPORTAL_PARAM_PAGE: 1,
                    MYPORTAL_PARAM_NOT_HIDDEN: MYPORTAL_TRUE,
                    MYPORTAL_PARAM_SORT_BY: MYPORTAL_SORT_FIELD,
                    MYPORTAL_PARAM_DESC: MYPORTAL_TRUE,
                },
                headers={HEADER_ACCEPT: ACCEPT_JSON},
                timeout=DISCOVERY_TIMEOUT_SECONDS,
            )
            if not resp.ok:
                continue
            payload = resp.json()
            entities = (payload.get("page") or {}).get("entities") or []
            if entities:
                return tenant, content_type
        except Exception:
            continue

    return None


def detect_wp_api(origin: str, session: requests.Session) -> str | None:
    """Return the matching WordPress REST endpoint if the portal exposes public posts."""
    for endpoint in WP_DEFAULT_ENDPOINTS:
        api_url = f"{origin}{WP_API_PREFIX}{endpoint}"
        try:
            resp = session.get(
                api_url,
                params={WP_PARAM_PER_PAGE: SAMPLE_BATCH_SIZE},
                headers={HEADER_ACCEPT: ACCEPT_JSON},
                timeout=DISCOVERY_TIMEOUT_SECONDS,
            )
            if not resp.ok:
                continue
            payload = resp.json()
            if isinstance(payload, list) and payload:
                return endpoint
        except Exception:
            continue

    return None


def detect_bootstrap_html(
    origin: str,
    home_url: str,
    home_soup: BeautifulSoup,
    session: requests.Session,
) -> str | None:
    """Return the first news URL yielding server-rendered Bootstrap Italia cards."""
    candidate_urls: list[str] = []
    discovered_news_urls: list[str] = []
    seen_urls: set[str] = set()
    home_host = urlparse(home_url).netloc.lower()

    # Check homepage links to eGov/HBL pages and direct Novità/Notizie sections.
    for anchor in home_soup.find_all("a", href=True):
        href = (anchor.get("href") or EMPTY_STRING).strip()
        if not href:
            continue

        text = anchor.get_text(" ", strip=True).lower()
        full_url = urljoin(home_url, href).split("#")[0]
        if (
            BOOTSTRAP_LINK_HREF_HINT in href.lower()
            or BOOTSTRAP_HALLEY_HREF_HINT in href.lower()
            or BOOTSTRAP_LINK_TEXT_HINT in text
        ):
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                candidate_urls.append(full_url)
            continue

        parsed = urlparse(full_url)
        if parsed.netloc.lower() != home_host:
            continue

        path_lower = parsed.path.lower()
        if text in BOOTSTRAP_EXACT_LINK_TEXTS or path_lower.endswith(BOOTSTRAP_LINK_PATH_SUFFIXES):
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                discovered_news_urls.append(full_url)

    candidate_urls.extend(discovered_news_urls)

    for path in BOOTSTRAP_NEWS_PATHS:
        target = f"{origin}{path}"
        if target not in seen_urls:
            seen_urls.add(target)
            candidate_urls.append(target)

    for target in candidate_urls:
        try:
            resp = session.get(target, timeout=DISCOVERY_TIMEOUT_SECONDS, allow_redirects=True)
            if not resp.ok:
                continue
            items = parse_bootstrap_html(decode_html_response(resp), resp.url, DEFAULT_MAX_ITEMS)
            if len(items) >= MIN_HTML_CARD_COUNT:
                return resp.url
        except Exception:
            continue

    return None


def probe_municipality(
    row: MunicipalityRow,
    pinned_hosts: set[str],
) -> DiscoveryOutcome:
    """Probe one municipality website and build its feeds.json entry if compatible."""
    if not row.website:
        return DiscoveryOutcome(row, "no_website", None)

    if normalize_host(row.website) in pinned_hosts:
        return DiscoveryOutcome(row, "pinned_skipped", None)

    session = requests.Session()
    session.headers.update({HEADER_USER_AGENT: USER_AGENT})

    fetched = fetch_homepage(row.website, session)
    if fetched is None:
        return DiscoveryOutcome(row, "unreachable", None, row.website)

    home_url, home_html = fetched
    origin = extract_origin(home_url)
    if normalize_host(origin) in pinned_hosts:
        return DiscoveryOutcome(row, "pinned_skipped", None)

    home_soup = BeautifulSoup(home_html, HTML_PARSER)
    title = f"Novità {row.name}"
    base_slug = to_ascii_slug(row.name)

    # 1. Prefer official native RSS feeds so we do not scrape unnecessarily.
    native_rss_url = detect_native_rss(origin, home_url, home_soup, session)
    if native_rss_url is not None:
        return DiscoveryOutcome(
            row,
            SourceMode.NATIVE_RSS.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": origin,
                "mode": SourceMode.NATIVE_RSS.value,
                "feed_url": native_rss_url,
            },
        )

    # 2. Check Plone / Volto REST API.
    plone_prefix = detect_plone_api(origin, session)
    if plone_prefix is not None:
        other_prefixes = [p.value for p in PLONE_PREFIX_ORDER if p != plone_prefix]
        return DiscoveryOutcome(
            row,
            SourceMode.PLONE_API.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": origin,
                "portal_types": list(DEFAULT_PORTAL_TYPES),
                "api_prefixes": [plone_prefix.value, *other_prefixes],
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.PLONE_API.value,
            },
        )

    # 3. Check OpenCity Italia / OpenPA API.
    if detect_opencity_api(origin, session):
        return DiscoveryOutcome(
            row,
            SourceMode.OPENCITY_API.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": origin,
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.OPENCITY_API.value,
            },
        )

    # 4. Check Lepida / Veneto MyPortal API.
    myportal_match = detect_myportal_api(
        origin,
        home_html,
        session,
        fallback_tenant=row.cod_amm,
    )
    if myportal_match is not None:
        tenant, content_type = myportal_match
        return DiscoveryOutcome(
            row,
            SourceMode.MYPORTAL_API.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": origin,
                "tenant": tenant,
                "portal_types": [content_type],
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.MYPORTAL_API.value,
            },
        )

    # 5. Check WordPress REST API.
    wp_endpoint = detect_wp_api(origin, session)
    if wp_endpoint is not None:
        return DiscoveryOutcome(
            row,
            SourceMode.WP_API.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": origin,
                "wp_endpoint": wp_endpoint,
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.WP_API.value,
            },
        )

    # 6. Check Bootstrap Italia server-rendered HTML news cards.
    html_news_url = detect_bootstrap_html(origin, home_url, home_soup, session)
    if html_news_url is not None:
        return DiscoveryOutcome(
            row,
            SourceMode.BOOTSTRAP_HTML.value,
            {
                "slug": base_slug,
                "title": title,
                "region": row.region,
                "province": row.province,
                "url": html_news_url,
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.BOOTSTRAP_HTML.value,
            },
        )

    return DiscoveryOutcome(row, "unsupported", None, origin)


CURATED_SLUGS = frozenset({"comune", "comune-eventi", "regione", "reggio", "solignano"})
CURATED_GROUPS = frozenset({GROUP_REGIONE, GROUP_PROVINCE, GROUP_UNIVERSITA})


def resolve_host_address(host: str) -> str | None:
    """Return a host's IPv4 address, or None if DNS fails."""
    try:
        return socket.gethostbyname(host)
    except OSError:
        return None


def is_geo_restricted_address(address: str) -> bool:
    """Return whether an address is inside GEO_RESTRICTED_NETWORKS."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(parsed in network for network in GEO_RESTRICTED_NETWORKS)


def tag_hosting(entries: list[dict[str, object]], workers: int) -> int:
    """Set "geo_restricted" and "cms" on each entry from its hosts; return the geo-flagged count.

    Entries whose hosts all fail DNS keep their current geo flag, and keep their
    current "cms" unless URL rules alone identify the platform.
    """
    def hosts_of(entry: dict[str, object]) -> list[str]:
        urls = (entry.get(KEY_URL), entry.get(KEY_FEED_URL))
        hosts = [urlparse(str(url)).hostname or EMPTY_STRING for url in urls if url]
        return [host for host in dict.fromkeys(hosts) if host]

    all_hosts = sorted({host for entry in entries for host in hosts_of(entry)})
    with ThreadPoolExecutor(max_workers=workers) as executor:
        addresses = dict(zip(all_hosts, executor.map(resolve_host_address, all_hosts)))

    for entry in entries:
        entry_hosts = hosts_of(entry)
        resolved = [addresses[host] for host in entry_hosts if addresses[host]]
        if any(is_geo_restricted_address(address) for address in resolved):
            entry[KEY_GEO_RESTRICTED] = True
        elif resolved:
            entry.pop(KEY_GEO_RESTRICTED, None)

        site_address = addresses.get(entry_hosts[0]) if entry_hosts else None
        cms_url = str(entry.get(KEY_FEED_URL) or entry.get(KEY_URL) or EMPTY_STRING)
        cms = detect_cms(cms_url, str(entry.get(KEY_MODE) or EMPTY_STRING), site_address)
        if cms != UNIDENTIFIED_CMS or site_address or KEY_CMS not in entry:
            entry[KEY_CMS] = cms

    return sum(1 for entry in entries if entry.get(KEY_GEO_RESTRICTED) is True)


def retag_hosting_config(config_path: Path, workers: int) -> None:
    """Re-derive "geo_restricted" and "cms" in an existing feeds.json without probing portals."""
    data = json.loads(config_path.read_text(encoding=OUTPUT_ENCODING))
    flagged = tag_hosting(data["feeds"], workers)
    config_path.write_text(
        json.dumps(data, indent=JSON_INDENT, ensure_ascii=False) + "\n",
        encoding=OUTPUT_ENCODING,
    )
    print(f"{flagged} of {len(data['feeds'])} feeds flagged {KEY_GEO_RESTRICTED} in {config_path}")


def row_server_key(row: MunicipalityRow) -> str:
    """Return the host of an entity's IndicePA website, used to look up its server."""
    candidates = homepage_candidates(row.website) if row.website else []
    return (urlparse(candidates[0]).hostname or EMPTY_STRING) if candidates else EMPTY_STRING


def build_server_limits(
    entities: list[MunicipalityRow],
    workers: int,
) -> dict[str, threading.BoundedSemaphore]:
    """Map each entity host to a semaphore shared by every host on the same IP."""
    hosts = sorted({row_server_key(row) for row in entities} - {EMPTY_STRING})

    def resolve(host: str) -> str:
        try:
            return socket.gethostbyname(host)
        except OSError:
            return host

    with ThreadPoolExecutor(max_workers=workers) as executor:
        addresses = dict(zip(hosts, executor.map(resolve, hosts)))

    per_address = {
        address: threading.BoundedSemaphore(MAX_PROBES_PER_SERVER)
        for address in set(addresses.values())
    }
    return {host: per_address[address] for host, address in addresses.items()}


def is_albo_entry(entry: dict[str, object]) -> bool:
    """Return True for Albo Pretorio feeds, which sit alongside an entity's news feed."""
    return entry.get(KEY_MODE) in {mode.value for mode in ALBO_MODES}


def should_preserve_entry(entry: dict[str, object], target_regions: set[str]) -> bool:
    """Return True if an existing feeds.json entry should be kept verbatim."""
    entry_region = str(entry.get("region") or DEFAULT_REGION).strip().lower()
    if entry_region not in target_regions:
        return True

    if entry.get("slug") in CURATED_SLUGS or is_albo_entry(entry):
        return True

    return entry_region == DEFAULT_REGION.lower() and entry.get("province") in CURATED_GROUPS


def load_preserved_entries(
    preserve_path: Path | None,
    target_regions: set[str],
    preserve_mode: PreserveMode,
) -> tuple[list[dict], set[str], set[str]]:
    """Keep untouched regions/curated entries (or all existing entries in MISSING_ONLY mode)."""
    if preserve_path is None or not preserve_path.exists():
        return [], set(), set()

    data = json.loads(preserve_path.read_text(encoding=OUTPUT_ENCODING))
    kept_entries: list[dict] = []
    reserved_hosts: set[str] = set()
    include_all = ALL_REGIONS_TOKEN in target_regions

    for raw_entry in data.get("feeds", []):
        if not isinstance(raw_entry, dict):
            continue
        keep = (
            preserve_mode == PreserveMode.MISSING_ONLY
            or should_preserve_entry(raw_entry, target_regions)
        )
        if not keep:
            continue

        normalized = dict(raw_entry)
        normalized.setdefault("region", DEFAULT_REGION)
        kept_entries.append(normalized)

        # An albo feed must not stop discovery from finding the same host's news feed.
        if is_albo_entry(normalized):
            continue

        entry_region = str(normalized["region"]).strip().lower()
        if (include_all or entry_region in target_regions) and normalized.get("url"):
            reserved_hosts.add(normalize_host(str(normalized["url"])))

    reserved_slugs = {str(entry["slug"]) for entry in kept_entries if entry.get("slug")}
    return kept_entries, reserved_slugs, reserved_hosts


def assign_unique_slugs(
    entries: list[dict[str, object]],
    reserved_slugs: set[str],
) -> list[dict[str, object]]:
    """Ensure every discovered entry has a unique ASCII slug, disambiguating collisions."""
    used = set(reserved_slugs)
    result: list[dict[str, object]] = []

    for entry in entries:
        candidate = str(entry["slug"])
        raw_province = str(entry.get("province") or EMPTY_STRING)
        province_suffix = (
            SLUG_CLEAN_PATTERN.sub(
                HYPHEN,
                unicodedata.normalize("NFKD", raw_province)
                .encode("ascii", "ignore")
                .decode("ascii")
                .lower(),
            ).strip(HYPHEN)
        )
        if candidate in used and province_suffix:
            candidate = f"{candidate}-{province_suffix}"

        suffix = DUPLICATE_SLUG_START
        unique_slug = candidate
        while unique_slug in used:
            unique_slug = f"{candidate}-{suffix}"
            suffix += 1

        used.add(unique_slug)
        updated = dict(entry)
        updated["slug"] = unique_slug
        result.append(updated)

    return result


def parse_region_list(raw_region: str) -> tuple[str, ...]:
    """Parse one or more comma-separated IndicePA region names."""
    regions = tuple(part.strip() for part in raw_region.split(REGION_SEPARATOR) if part.strip())
    return regions or (DEFAULT_REGION,)


def entity_sort_key(entry: dict[str, object]) -> tuple[str, int, str, str]:
    """Order newly discovered feeds by region, tier (Regione/Province/Univ/Comuni), title."""
    region_name = str(entry.get("region") or DEFAULT_REGION).lower()
    province = str(entry.get("province") or EMPTY_STRING)
    if province == GROUP_REGIONE:
        rank = 0
    elif province == GROUP_PROVINCE:
        rank = 1
    elif province == GROUP_UNIVERSITA:
        rank = 2
    else:
        rank = 3

    return (region_name, rank, province, str(entry.get("title") or EMPTY_STRING).lower())


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for regional feed discovery."""
    parser = argparse.ArgumentParser(
        description="Discover compatible municipal and regional RSS feeds via IndicePA."
    )
    parser.add_argument(
        "--retag-geo",
        type=Path,
        default=None,
        metavar="FEEDS_JSON",
        help="Only re-derive geo_restricted and cms in this feeds.json from DNS (no discovery).",
    )
    parser.add_argument(
        "--region",
        default=DEFAULT_REGION,
        help=(
            "Target IndicePA region name or comma-separated list "
            "(default: Emilia-Romagna)."
        ),
    )
    parser.add_argument(
        "--province",
        default=None,
        help="Optional 2-letter province filter (e.g. PR, BO, RE).",
    )
    parser.add_argument(
        "--scope",
        choices=[scope.value for scope in EntityScope],
        default=EntityScope.FULL_REGION.value,
        help="Whether to include Region/Province/University portals plus Comuni, or Comuni only.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to write the generated feeds.json file.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional JSON file listing every probed entity whose portal yielded no feed.",
    )
    parser.add_argument(
        "--preserve-config",
        type=Path,
        default=None,
        help="Existing feeds.json whose untouched regions and curated entries are kept.",
    )
    parser.add_argument(
        "--preserve-mode",
        choices=[mode.value for mode in PreserveMode],
        default=PreserveMode.REPLACE_REGION.value,
        help="Whether to replace target regions or only probe missing entities.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="Number of concurrent threads for probing entity websites.",
    )
    return parser.parse_args()


def main() -> None:
    """Fetch IndicePA entities, probe portals in parallel, and write feeds.json."""
    args = parse_args()
    if args.retag_geo is not None:
        retag_hosting_config(args.retag_geo, args.workers)
        return

    target_regions = parse_region_list(args.region)
    scope = EntityScope(args.scope)
    preserve_mode = PreserveMode(args.preserve_mode)

    entities = fetch_indicepa_entities(target_regions, args.province, scope)
    region_label = ", ".join(target_regions)
    print(f"Found {len(entities)} entities in IndicePA for {region_label} ({scope.value})")

    preserved_entries, reserved_slugs, reserved_hosts = load_preserved_entries(
        args.preserve_config,
        {region.lower() for region in target_regions},
        preserve_mode,
    )

    if preserve_mode == PreserveMode.MISSING_ONLY:
        entities = [
            row for row in entities if row.website and normalize_host(row.website) not in reserved_hosts
        ]
        print(f"Probing {len(entities)} missing entities (keeping {len(preserved_entries)} existing feeds)")

    # Distribute probing order across hosts/consortia to avoid burst timeouts (e.g. Siscom).
    entities.sort(key=lambda row: zlib.crc32((row.website or row.name).encode(OUTPUT_ENCODING)))

    server_limits = build_server_limits(entities, args.workers)

    def probe_with_server_limit(row: MunicipalityRow) -> DiscoveryOutcome:
        with server_limits.get(row_server_key(row), threading.BoundedSemaphore(1)):
            return probe_municipality(row, reserved_hosts)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        outcomes = list(executor.map(probe_with_server_limit, entities))

    counts = Counter(outcome.status for outcome in outcomes)
    by_region_counts: dict[str, Counter[str]] = {}
    discovered: list[dict[str, object]] = []
    for outcome in outcomes:
        reg = outcome.municipality.region
        by_region_counts.setdefault(reg, Counter())[outcome.status] += 1
        if outcome.entry is not None:
            discovered.append(outcome.entry)

    discovered.sort(key=entity_sort_key)
    unique_discovered = assign_unique_slugs(discovered, reserved_slugs)

    all_feeds = [*preserved_entries, *unique_discovered]
    geo_flagged = tag_hosting(all_feeds, args.workers)
    print(f"{geo_flagged} feeds flagged {KEY_GEO_RESTRICTED} (fetched via EU_PROXY_URL in CI)")
    present_regions = {str(entry.get("region") or DEFAULT_REGION) for entry in all_feeds}
    if len(present_regions) > 1:
        site_title = MULTI_REGION_SITE_TITLE
        site_description = MULTI_REGION_SITE_DESCRIPTION
    else:
        only_region = next(iter(present_regions), region_label)
        site_title = f"{only_region} Local Government RSS Feeds"
        site_description = (
            f"RSS 2.0 feeds automatically discovered and generated for {only_region} "
            "municipal and regional portals via GitHub Actions and GitHub Pages."
        )

    payload = {
        "site_title": site_title,
        "site_description": site_description,
        "feeds": all_feeds,
    }
    args.output.write_text(
        json.dumps(payload, indent=JSON_INDENT, ensure_ascii=False) + "\n",
        encoding=OUTPUT_ENCODING,
    )

    if args.report is not None:
        misses = [
            {
                "name": outcome.municipality.name,
                "region": outcome.municipality.region,
                "province": outcome.municipality.province,
                "website": outcome.municipality.website,
                "status": outcome.status,
                "detail": outcome.detail,
            }
            for outcome in outcomes
            if outcome.entry is None and outcome.status != "pinned_skipped"
        ]
        args.report.write_text(
            json.dumps(misses, indent=JSON_INDENT, ensure_ascii=False) + "\n",
            encoding=OUTPUT_ENCODING,
        )
        print(f"Wrote {len(misses)} unresolved entities to {args.report}")

    print(f"\nDiscovery summary ({len(all_feeds)} total feeds written to {args.output}):")
    for status, count in sorted(counts.items()):
        print(f"  {status:18s}: {count}")

    if len(by_region_counts) > 1:
        print("\nPer-region discovery breakdown:")
        for reg in sorted(by_region_counts):
            summary = ", ".join(f"{k}={v}" for k, v in sorted(by_region_counts[reg].items()))
            print(f"  {reg}: {summary}")


if __name__ == "__main__":
    main()
