"""Build all configured RSS feeds, index.html, and feeds.opml from feeds.json."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from plone_rss import (
    ApiPrefix,
    DEFAULT_API_PREFIX_ORDER,
    DEFAULT_MAX_ITEMS,
    DEFAULT_PORTAL_TYPES,
    FEED_LANGUAGE,
    FeedConfig,
    OUTPUT_ENCODING,
    SourceMode,
    generate_feed_result,
    request_with_retries,
)


class FailurePolicy(str, Enum):
    """How batch builds react when an individual feed fails both fetch and fallback."""

    TOLERANT = "tolerant"
    STRICT = "strict"


DEFAULT_CONFIG_PATH = Path("feeds.json")
DEFAULT_OUTPUT_DIR = Path("_site")
DEFAULT_WORKERS = 16
DEFAULT_SITE_TITLE = "Italian Local Government RSS Feeds"
DEFAULT_SITE_DESCRIPTION = (
    "RSS 2.0 feeds automatically generated from municipal and regional portals."
)

KEY_SITE_TITLE = "site_title"
KEY_SITE_DESCRIPTION = "site_description"
KEY_FEEDS = "feeds"
KEY_SLUG = "slug"
KEY_TITLE = "title"
KEY_PROVINCE = "province"
KEY_URL = "url"
KEY_LANGUAGE = "language"
KEY_PORTAL_TYPES = "portal_types"
KEY_API_PREFIXES = "api_prefixes"
KEY_MAX_ITEMS = "max_items"
KEY_PATH_QUERY = "path_query"
KEY_MODE = "mode"
KEY_FEED_URL = "feed_url"

SLUG_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")
NON_ALNUM_PATTERN = re.compile(r"[^a-z0-9]+")
RSS_EXTENSION = ".rss"
INDEX_FILENAME = "index.html"
OPML_FILENAME = "feeds.opml"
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

PROVINCE_LABELS = {
    "Regione": "Regione Emilia-Romagna",
    "BO": "Provincia di Bologna (BO)",
    "FC": "Provincia di Forlì-Cesena (FC)",
    "FE": "Provincia di Ferrara (FE)",
    "MO": "Provincia di Modena (MO)",
    "PC": "Provincia di Piacenza (PC)",
    "PR": "Provincia di Parma (PR)",
    "RA": "Provincia di Ravenna (RA)",
    "RE": "Provincia di Reggio Emilia (RE)",
    "RN": "Provincia di Rimini (RN)",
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
    language = str(raw_entry.get(KEY_LANGUAGE, FEED_LANGUAGE)).strip() or FEED_LANGUAGE
    province = str(raw_entry.get(KEY_PROVINCE, EMPTY_STRING)).strip()

    return FeedConfig(
        default_url=url,
        default_feed_title=title,
        slug=slug,
        province=province,
        language=language,
        portal_types=portal_types,
        api_prefix_order=parse_api_prefixes(raw_entry.get(KEY_API_PREFIXES), slug),
        max_items=max_items,
        path_query=path_query,
        mode=mode,
        feed_url=feed_url,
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
        response = request_with_retries(fallback_url, headers=headers)
    except Exception:
        return None

    content = response.text.strip()
    if not content:
        return None

    target_path.write_text(response.text, encoding=OUTPUT_ENCODING)
    return fallback_url


def build_single_feed(
    feed: FeedConfig,
    output_dir: Path,
    fallback_base_url: str | None,
) -> FeedBuildOutcome:
    """Generate one RSS file (skipping native_rss) or restore from fallback on failure."""
    if feed.mode == SourceMode.NATIVE_RSS:
        return FeedBuildOutcome(
            feed=feed,
            included=True,
            summary=f"LINK {feed.slug}: native_rss -> {feed.feed_url}",
        )

    target_path = output_dir / f"{feed.slug}{RSS_EXTENSION}"

    try:
        result = generate_feed_result(feed, feed.default_url)
        target_path.write_text(result.rss_xml, encoding=OUTPUT_ENCODING)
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
        )
    except Exception as exc:
        err_msg = str(exc)

    if fallback_base_url:
        restored_url = download_fallback_feed(fallback_base_url, feed, target_path)
        if restored_url is not None:
            return FeedBuildOutcome(
                feed=feed,
                included=True,
                summary=f"FALLBACK {feed.slug}{RSS_EXTENSION}: restored from {restored_url}",
            )

    return FeedBuildOutcome(
        feed=feed,
        included=False,
        summary=f"::warning::Failed {feed.slug}{RSS_EXTENSION}: {err_msg}",
    )


def format_group_label(province_code: str) -> str:
    """Map a province code to a human-readable heading."""
    if not province_code:
        return DEFAULT_GROUP_KEY

    if province_code in PROVINCE_LABELS:
        return PROVINCE_LABELS[province_code]

    if len(province_code) == 2 and province_code.isalpha():
        return f"{PROVINCE_PREFIX}{province_code.upper()}"

    return province_code


def group_feeds_by_province(feeds: tuple[FeedConfig, ...]) -> list[tuple[str, list[FeedConfig]]]:
    """Group feeds by province while keeping Regione first and sorting alphabetically."""
    grouped: dict[str, list[FeedConfig]] = defaultdict(list)
    for feed in feeds:
        grouped[feed.province or DEFAULT_GROUP_KEY].append(feed)

    def sort_key(code: str) -> tuple[int, str]:
        if code == "Regione":
            return (0, code)
        if code == DEFAULT_GROUP_KEY:
            return (2, code)
        return (1, format_group_label(code))

    ordered_groups: list[tuple[str, list[FeedConfig]]] = []
    for code in sorted(grouped.keys(), key=sort_key):
        items = sorted(grouped[code], key=lambda f: f.default_feed_title.lower())
        ordered_groups.append((format_group_label(code), items))

    return ordered_groups


def resolve_feed_href(feed: FeedConfig, base_url: str | None) -> str:
    """Return the RSS URL for a feed (direct official URL for native_rss)."""
    if feed.mode == SourceMode.NATIVE_RSS and feed.feed_url:
        return feed.feed_url

    if base_url:
        clean_base = base_url.rstrip(SLASH)
        return f"{clean_base}{SLASH}{feed.slug}{RSS_EXTENSION}"

    return f"./{feed.slug}{RSS_EXTENSION}"


def render_index_html(
    spec: SiteSpec,
    included_feeds: tuple[FeedConfig, ...],
    generated_at_utc: str,
) -> str:
    """Render a searchable, province-grouped landing page for all feeds."""
    escaped_title = html.escape(spec.site_title)
    escaped_desc = html.escape(spec.site_description)

    native_count = sum(1 for f in included_feeds if f.mode == SourceMode.NATIVE_RSS)
    generated_count = len(included_feeds) - native_count

    discovery_links: list[str] = []
    for feed in included_feeds:
        href = resolve_feed_href(feed, base_url=None)
        discovery_links.append(
            f'  <link rel="alternate" type="application/rss+xml" '
            f'title="{html.escape(feed.default_feed_title)}" href="{html.escape(href)}">'
        )

    sections_html: list[str] = []
    for group_label, group_items in group_feeds_by_province(included_feeds):
        escaped_group = html.escape(group_label)
        list_items: list[str] = []

        for feed in group_items:
            rss_href = resolve_feed_href(feed, base_url=None)
            is_native = feed.mode == SourceMode.NATIVE_RSS
            badge_class = "badge-native" if is_native else "badge-generated"
            badge_text = "Official RSS" if is_native else "Generated RSS"
            escaped_feed_title = html.escape(feed.default_feed_title)
            escaped_source_url = html.escape(feed.default_url)
            escaped_rss_href = html.escape(rss_href)
            search_blob = html.escape(
                f"{feed.default_feed_title} {group_label} {feed.default_url}".lower()
            )

            list_items.append(
                f'        <li class="feed-item" data-search="{search_blob}">\n'
                f'          <div class="feed-row">\n'
                f'            <a href="{escaped_rss_href}"><strong>{escaped_feed_title}</strong></a>\n'
                f'            <span class="badge {badge_class}">{badge_text}</span>\n'
                f"          </div>\n"
                f'          <div class="meta">Portal: '
                f'<a href="{escaped_source_url}">{escaped_source_url}</a></div>\n'
                f"        </li>"
            )

        sections_html.append(
            f'    <section class="group" data-group="{escaped_group}">\n'
            f'      <h2>{escaped_group} <span class="count">({len(group_items)})</span></h2>\n'
            f"      <ul>\n"
            + "\n".join(list_items)
            + "\n      </ul>\n"
            f"    </section>"
        )

    discovery_block = "\n".join(discovery_links)
    sections_block = "\n".join(sections_html)

    return f"""<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
{discovery_block}
  <style>
    body {{
      font-family: system-ui, -apple-system, sans-serif;
      max-width: 54rem;
      margin: 2.5rem auto;
      padding: 0 1.25rem;
      line-height: 1.55;
      color: #1f2937;
    }}
    h1 {{
      margin-bottom: 0.4rem;
    }}
    h2 {{
      font-size: 1.15rem;
      margin: 1.75rem 0 0.6rem;
      padding-bottom: 0.25rem;
      border-bottom: 1px solid #e5e7eb;
    }}
    .count {{
      color: #6b7280;
      font-weight: 400;
      font-size: 0.95rem;
    }}
    .summary {{
      color: #374151;
      margin-bottom: 1rem;
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      align-items: center;
      margin: 1.25rem 0;
    }}
    #filter {{
      flex: 1 1 16rem;
      padding: 0.55rem 0.75rem;
      font-size: 1rem;
      border: 1px solid #d1d5db;
      border-radius: 6px;
    }}
    .opml-btn {{
      display: inline-block;
      padding: 0.55rem 0.9rem;
      background: #0f4c81;
      color: #ffffff;
      text-decoration: none;
      border-radius: 6px;
      font-size: 0.95rem;
    }}
    ul {{
      list-style: none;
      padding-left: 0;
      margin: 0;
    }}
    .feed-item {{
      padding: 0.55rem 0;
      border-bottom: 1px solid #f3f4f6;
    }}
    .feed-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
      align-items: center;
    }}
    a {{
      color: #0f4c81;
    }}
    .badge {{
      font-size: 0.75rem;
      padding: 0.1rem 0.45rem;
      border-radius: 999px;
      font-weight: 600;
    }}
    .badge-generated {{
      background: #e0f2fe;
      color: #075985;
    }}
    .badge-native {{
      background: #dcfce7;
      color: #166534;
    }}
    .meta {{
      font-size: 0.85rem;
      color: #4b5563;
      word-break: break-all;
    }}
    .footer {{
      margin-top: 2.5rem;
      padding-top: 1rem;
      border-top: 1px solid #e5e7eb;
      font-size: 0.9rem;
      color: #4b5563;
    }}
  </style>
</head>
<body>
  <h1>{escaped_title}</h1>
  <p>{escaped_desc}</p>
  <p class="summary">
    <strong>{len(included_feeds)}</strong> feeds active
    ({generated_count} generated, {native_count} official native RSS) &middot;
    Last updated {html.escape(generated_at_utc)}.
  </p>
  <div class="toolbar">
    <input id="filter" type="search" placeholder="Filter by municipality or province..." aria-label="Filter feeds">
    <a class="opml-btn" href="./{OPML_FILENAME}">Download all ({OPML_FILENAME})</a>
  </div>
  <main id="groups">
{sections_block}
  </main>
  <p class="footer">
    Generated automatically by GitHub Actions and hosted on GitHub Pages.
  </p>
  <script>
    const input = document.getElementById("filter");
    input.addEventListener("input", () => {{
      const q = input.value.trim().toLowerCase();
      for (const section of document.querySelectorAll(".group")) {{
        let visibleCount = 0;
        for (const item of section.querySelectorAll(".feed-item")) {{
          const match = !q || item.dataset.search.includes(q);
          item.style.display = match ? "" : "none";
          if (match) visibleCount += 1;
        }}
        section.style.display = visibleCount > 0 ? "" : "none";
      }}
    }});
  </script>
</body>
</html>
"""


def render_opml(
    spec: SiteSpec,
    included_feeds: tuple[FeedConfig, ...],
    base_url: str | None,
) -> str:
    """Serialize all feeds grouped by province into an OPML 2.0 bundle."""
    opml = ET.Element("opml", {"version": OPML_VERSION})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = spec.site_title
    body = ET.SubElement(opml, "body")

    for group_label, group_items in group_feeds_by_province(included_feeds):
        folder = ET.SubElement(
            body,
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

    print("\nSuggested feeds.json entry:")
    print(json.dumps(snippet, indent=JSON_INDENT, ensure_ascii=False))


def build_site(
    config_path: Path,
    output_dir: Path,
    fallback_base_url: str | None,
    workers: int,
    failure_policy: FailurePolicy,
) -> None:
    """Generate all RSS feeds in parallel, then emit index.html and feeds.opml."""
    spec = load_site_spec(config_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        outcomes = list(
            executor.map(
                lambda feed: build_single_feed(feed, output_dir, fallback_base_url),
                spec.feeds,
            )
        )

    included_feeds: list[FeedConfig] = []
    failed_feeds: list[FeedBuildOutcome] = []

    for outcome in outcomes:
        if outcome.included:
            print(outcome.summary)
            included_feeds.append(outcome.feed)
            continue

        print(outcome.summary, file=sys.stderr)
        failed_feeds.append(outcome)

    if failed_feeds and failure_policy == FailurePolicy.STRICT:
        raise RuntimeError(
            f"{len(failed_feeds)} feed(s) failed under strict failure policy"
        )

    generated_included = sum(
        1 for feed in included_feeds if feed.mode != SourceMode.NATIVE_RSS
    )
    if not included_feeds or (
        any(f.mode != SourceMode.NATIVE_RSS for f in spec.feeds)
        and generated_included == 0
    ):
        raise RuntimeError("No generated RSS feeds succeeded; aborting build")

    included_tuple = tuple(included_feeds)
    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (output_dir / INDEX_FILENAME).write_text(
        render_index_html(spec, included_tuple, timestamp_utc),
        encoding=OUTPUT_ENCODING,
    )
    (output_dir / OPML_FILENAME).write_text(
        render_opml(spec, included_tuple, fallback_base_url),
        encoding=OUTPUT_ENCODING,
    )
    print(
        f"Built {len(included_tuple)}/{len(spec.feeds)} feeds "
        f"({len(failed_feeds)} omitted), {INDEX_FILENAME}, and {OPML_FILENAME} in {output_dir}"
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
