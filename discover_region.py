"""Discover compatible municipal RSS/API/HTML feeds across any Italian region via IndicePA."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass
import io
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests

from plone_rss import (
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
COMUNE_NAME_PREFIX = "comune di "

DEFAULT_REGION = "Emilia-Romagna"
DEFAULT_OUTPUT_PATH = Path("feeds.json")
DEFAULT_WORKERS = 24
DISCOVERY_TIMEOUT_SECONDS = 8
MIN_HTML_CARD_COUNT = 2
SAMPLE_BATCH_SIZE = 2
JSON_INDENT = 2

USER_AGENT = "pyRSS-RegionDiscovery/2.0"
HEADER_USER_AGENT = "User-Agent"
HEADER_ACCEPT = "Accept"
ACCEPT_JSON = "application/json"
ACCEPT_XML = "application/rss+xml, application/atom+xml, application/xml, text/xml"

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
    "/rss.xml",
    "/?type=100",
)
RSS_INDEX_PATH_SUFFIXES = ("/feeds", "/feeds/", "/feed-rss", "/feed-rss/")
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
PLONE_PREFIX_ORDER = (ApiPrefix.PLUS_API, ApiPrefix.API)

SLUG_CLEAN_PATTERN = re.compile(r"[^a-z0-9]+")
ORIGIN_PATTERN = re.compile(r"^(https?://[^/]+)")
HYPHEN = "-"
EMPTY_STRING = ""


@dataclass(frozen=True)
class MunicipalityRow:
    """One municipality entry filtered from the IndicePA dataset."""

    name: str
    province: str
    website: str


@dataclass(frozen=True)
class DiscoveryOutcome:
    """Outcome of probing a single municipality portal."""

    municipality: MunicipalityRow
    status: str
    entry: dict[str, object] | None
    detail: str = EMPTY_STRING


def fetch_indicepa_municipalities(region: str, province_filter: str | None) -> list[MunicipalityRow]:
    """Download IndicePA amministrazioni.txt and filter municipalities in the target region."""
    response = requests.get(
        INDICEPA_AMMINISTRAZIONI_URL,
        headers={HEADER_USER_AGENT: USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    raw_text = response.content.decode("utf-8-sig", errors="replace")

    reader = csv.DictReader(io.StringIO(raw_text), delimiter="\t")
    target_region = region.strip().lower()
    target_province = province_filter.strip().upper() if province_filter else None

    rows: list[MunicipalityRow] = []
    for row in reader:
        if (row.get(COL_REGION) or EMPTY_STRING).strip().lower() != target_region:
            continue
        if (row.get(COL_ISTAT_TYPE) or EMPTY_STRING).strip() != ISTAT_COMUNI_CATEGORY:
            continue

        name = (row.get(COL_DES_AMM) or EMPTY_STRING).strip()
        if not name.lower().startswith(COMUNE_NAME_PREFIX):
            continue

        province = (row.get(COL_PROVINCE) or EMPTY_STRING).strip().upper()
        if target_province and province != target_province:
            continue

        website = (row.get(COL_WEBSITE) or EMPTY_STRING).strip()
        rows.append(MunicipalityRow(name=name, province=province, website=website))

    return rows


def to_ascii_slug(municipality_name: str) -> str:
    """Convert a municipality name like 'Comune di Sant'Ilario d'Enza' to an ASCII slug."""
    stripped = municipality_name.strip()
    if stripped.lower().startswith(COMUNE_NAME_PREFIX):
        stripped = stripped[len(COMUNE_NAME_PREFIX):]

    normalized = unicodedata.normalize("NFKD", stripped).encode("ascii", "ignore").decode("ascii")
    slug = SLUG_CLEAN_PATTERN.sub(HYPHEN, normalized.lower()).strip(HYPHEN)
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


def fetch_homepage(website: str, session: requests.Session) -> tuple[str, str] | None:
    """Fetch the homepage over HTTPS (falling back to HTTP) and return (final_url, html)."""
    clean_site = website.strip().rstrip("/")
    if not clean_site:
        return None

    candidates = (
        [clean_site]
        if clean_site.startswith(("http://", "https://"))
        else [f"https://{clean_site}", f"http://{clean_site}"]
    )

    for candidate in candidates:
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
) -> tuple[str, str] | None:
    """Return (tenant, content_type) if the portal runs Lepida MyPortal with news."""
    match = MYPORTAL_TENANT_PATTERN.search(home_html)
    if match is None:
        return None

    tenant = match.group(1)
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
        if BOOTSTRAP_LINK_HREF_HINT in href.lower() or BOOTSTRAP_LINK_TEXT_HINT in text:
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
                "province": row.province,
                "url": origin,
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.OPENCITY_API.value,
            },
        )

    # 4. Check Lepida MyPortal API.
    myportal_match = detect_myportal_api(origin, home_html, session)
    if myportal_match is not None:
        tenant, content_type = myportal_match
        return DiscoveryOutcome(
            row,
            SourceMode.MYPORTAL_API.value,
            {
                "slug": base_slug,
                "title": title,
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
                "province": row.province,
                "url": html_news_url,
                "max_items": DEFAULT_MAX_ITEMS,
                "mode": SourceMode.BOOTSTRAP_HTML.value,
            },
        )

    return DiscoveryOutcome(row, "unsupported", None, origin)


CURATED_SLUGS = frozenset({"comune", "comune-eventi", "regione", "reggio", "solignano"})
CURATED_GROUPS = frozenset({"Regione", "Province", "Università"})


def load_pinned_entries(preserve_path: Path | None) -> tuple[list[dict], set[str], set[str]]:
    """Load curated Regione, Province, University, and pinned municipal entries verbatim."""
    if preserve_path is None or not preserve_path.exists():
        return [], set(), set()

    data = json.loads(preserve_path.read_text(encoding=OUTPUT_ENCODING))
    entries = [
        entry
        for entry in data.get("feeds", [])
        if isinstance(entry, dict)
        and (
            entry.get("slug") in CURATED_SLUGS
            or entry.get("province") in CURATED_GROUPS
        )
    ]
    pinned_slugs = {str(entry["slug"]) for entry in entries}
    pinned_hosts = {normalize_host(str(entry["url"])) for entry in entries if entry.get("url")}
    return entries, pinned_slugs, pinned_hosts


def assign_unique_slugs(
    entries: list[dict[str, object]],
    reserved_slugs: set[str],
) -> list[dict[str, object]]:
    """Ensure every discovered entry has a unique slug, appending province on collisions."""
    used = set(reserved_slugs)
    result: list[dict[str, object]] = []

    for entry in entries:
        candidate = str(entry["slug"])
        province = str(entry.get("province") or EMPTY_STRING).lower()
        if candidate in used and province:
            candidate = f"{candidate}-{province}"

        suffix = 2
        unique_slug = candidate
        while unique_slug in used:
            unique_slug = f"{candidate}-{suffix}"
            suffix += 1

        used.add(unique_slug)
        updated = dict(entry)
        updated["slug"] = unique_slug
        result.append(updated)

    return result


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for regional feed discovery."""
    parser = argparse.ArgumentParser(
        description="Discover compatible municipal RSS feeds across an Italian region via IndicePA."
    )
    parser.add_argument(
        "--region",
        default=DEFAULT_REGION,
        help="Target Italian region name as listed in IndicePA (default: Emilia-Romagna).",
    )
    parser.add_argument(
        "--province",
        default=None,
        help="Optional 2-letter province filter (e.g. PR, BO, RE).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to write the generated feeds.json file.",
    )
    parser.add_argument(
        "--preserve-config",
        type=Path,
        default=None,
        help="Existing feeds.json whose core pinned entries should be kept at the top.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="Number of concurrent threads for probing municipal websites.",
    )
    return parser.parse_args()


def main() -> None:
    """Fetch IndicePA municipalities, probe portals in parallel, and write feeds.json."""
    args = parse_args()
    municipalities = fetch_indicepa_municipalities(args.region, args.province)
    print(f"Found {len(municipalities)} municipalities in IndicePA for {args.region}")

    pinned_entries, pinned_slugs, pinned_hosts = load_pinned_entries(args.preserve_config)

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        outcomes = list(
            executor.map(
                lambda row: probe_municipality(row, pinned_hosts),
                municipalities,
            )
        )

    counts = Counter(outcome.status for outcome in outcomes)
    discovered = [
        outcome.entry for outcome in outcomes if outcome.entry is not None
    ]
    discovered.sort(
        key=lambda e: (str(e.get("province", EMPTY_STRING)), str(e.get("title", EMPTY_STRING)).lower())
    )
    unique_discovered = assign_unique_slugs(discovered, pinned_slugs)

    all_feeds = [*pinned_entries, *unique_discovered]
    payload = {
        "site_title": f"{args.region} Local Government RSS Feeds",
        "site_description": (
            f"RSS 2.0 feeds automatically discovered and generated for {args.region} "
            "municipal and regional portals via GitHub Actions and GitHub Pages."
        ),
        "feeds": all_feeds,
    }
    args.output.write_text(
        json.dumps(payload, indent=JSON_INDENT, ensure_ascii=False) + "\n",
        encoding=OUTPUT_ENCODING,
    )

    print(f"\nDiscovery summary ({len(all_feeds)} total feeds written to {args.output}):")
    for status, count in sorted(counts.items()):
        print(f"  {status:18s}: {count}")


if __name__ == "__main__":
    main()
