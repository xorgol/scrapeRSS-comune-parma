"""Build all configured RSS feeds, index.html, and feeds.opml from feeds.json."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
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

DEFAULT_CONFIG_PATH = Path("feeds.json")
DEFAULT_OUTPUT_DIR = Path("_site")
DEFAULT_SITE_TITLE = "Italian Local Government RSS Feeds"
DEFAULT_SITE_DESCRIPTION = (
    "RSS 2.0 feeds automatically generated from municipal and regional portals."
)

KEY_SITE_TITLE = "site_title"
KEY_SITE_DESCRIPTION = "site_description"
KEY_FEEDS = "feeds"
KEY_SLUG = "slug"
KEY_TITLE = "title"
KEY_URL = "url"
KEY_LANGUAGE = "language"
KEY_PORTAL_TYPES = "portal_types"
KEY_API_PREFIXES = "api_prefixes"
KEY_MAX_ITEMS = "max_items"
KEY_PATH_QUERY = "path_query"
KEY_MODE = "mode"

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


@dataclass(frozen=True)
class SiteSpec:
    """Top-level site metadata and feed list parsed from feeds.json."""

    site_title: str
    site_description: str
    feeds: tuple[FeedConfig, ...]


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

    if not url.startswith(("http://", "https://")):
        raise ValueError(f"Feed '{slug}' must use an http:// or https:// '{KEY_URL}'")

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

    return FeedConfig(
        default_url=url,
        default_feed_title=title,
        slug=slug,
        language=language,
        portal_types=portal_types,
        api_prefix_order=parse_api_prefixes(raw_entry.get(KEY_API_PREFIXES), slug),
        max_items=max_items,
        path_query=path_query,
        mode=parse_source_mode(raw_entry.get(KEY_MODE), slug),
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


def download_fallback_feed(fallback_base_url: str, feed: FeedConfig, target_path: Path) -> str | None:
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


def build_feed_file(
    feed: FeedConfig,
    output_dir: Path,
    fallback_base_url: str | None,
) -> None:
    """Generate one RSS file or fall back to its previously published copy."""
    target_path = output_dir / f"{feed.slug}{RSS_EXTENSION}"

    try:
        result = generate_feed_result(feed, feed.default_url)
        target_path.write_text(result.rss_xml, encoding=OUTPUT_ENCODING)
        prefix_note = (
            f" ({result.matched_api_prefix.value})"
            if result.matched_api_prefix is not None
            else EMPTY_STRING
        )
        print(
            f"OK {feed.slug}{RSS_EXTENSION}: {result.item_count} items via "
            f"{result.source_mode.value}{prefix_note}"
        )
        return
    except Exception as exc:
        print(
            f"::warning::Failed to generate {feed.slug}{RSS_EXTENSION}: {exc}",
            file=sys.stderr,
        )

    if fallback_base_url:
        restored_url = download_fallback_feed(fallback_base_url, feed, target_path)
        if restored_url is not None:
            print(f"Preserved previous {feed.slug}{RSS_EXTENSION} from {restored_url}")
            return

    raise RuntimeError(f"Could not generate or preserve {feed.slug}{RSS_EXTENSION}")


def render_index_html(spec: SiteSpec, generated_at_utc: str) -> str:
    """Render a clean static landing page listing all generated RSS feeds."""
    escaped_title = html.escape(spec.site_title)
    escaped_desc = html.escape(spec.site_description)

    discovery_links: list[str] = []
    feed_items_html: list[str] = []

    for feed in spec.feeds:
        rss_href = f"./{feed.slug}{RSS_EXTENSION}"
        escaped_feed_title = html.escape(feed.default_feed_title)
        escaped_source_url = html.escape(feed.default_url)
        escaped_rss_href = html.escape(rss_href)
        escaped_rss_name = html.escape(f"{feed.slug}{RSS_EXTENSION}")

        discovery_links.append(
            f'  <link rel="alternate" type="application/rss+xml" '
            f'title="{escaped_feed_title}" href="{escaped_rss_href}">'
        )
        feed_items_html.append(
            "    <li>\n"
            f'      <a href="{escaped_rss_href}"><strong>{escaped_feed_title}</strong> '
            f"(<code>{escaped_rss_name}</code>)</a>\n"
            f'      <div class="meta">Source: '
            f'<a href="{escaped_source_url}">{escaped_source_url}</a></div>\n'
            "    </li>"
        )

    discovery_block = "\n".join(discovery_links)
    items_block = "\n".join(feed_items_html)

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
      max-width: 46rem;
      margin: 3rem auto;
      padding: 0 1.25rem;
      line-height: 1.6;
      color: #1f2937;
    }}
    ul {{
      padding-left: 1.25rem;
    }}
    li {{
      margin: 0.9rem 0;
    }}
    a {{
      color: #0f4c81;
    }}
    .meta {{
      font-size: 0.9rem;
      color: #4b5563;
      word-break: break-all;
    }}
    .footer {{
      margin-top: 2rem;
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
  <ul>
{items_block}
  </ul>
  <p class="footer">
    Subscribe to all feeds at once via <a href="./{OPML_FILENAME}"><code>{OPML_FILENAME}</code></a>
    &middot; Last updated {html.escape(generated_at_utc)}.
  </p>
</body>
</html>
"""


def render_opml(spec: SiteSpec, base_url: str | None) -> str:
    """Serialize all configured feeds as an OPML 2.0 subscription bundle."""
    opml = ET.Element("opml", {"version": OPML_VERSION})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = spec.site_title
    body = ET.SubElement(opml, "body")

    clean_base = base_url.rstrip(SLASH) if base_url else None

    for feed in spec.feeds:
        xml_url = (
            f"{clean_base}{SLASH}{feed.slug}{RSS_EXTENSION}"
            if clean_base
            else f"./{feed.slug}{RSS_EXTENSION}"
        )
        ET.SubElement(
            body,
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
    }
    if result.source_mode == SourceMode.PLONE_API and result.matched_api_prefix is not None:
        other_prefixes = [
            p.value for p in DEFAULT_API_PREFIX_ORDER if p != result.matched_api_prefix
        ]
        snippet[KEY_PORTAL_TYPES] = list(portal_types)
        snippet[KEY_API_PREFIXES] = [result.matched_api_prefix.value, *other_prefixes]
    elif result.source_mode == SourceMode.BOOTSTRAP_HTML:
        snippet[KEY_MODE] = SourceMode.BOOTSTRAP_HTML.value

    print("\nSuggested feeds.json entry:")
    print(json.dumps(snippet, indent=JSON_INDENT, ensure_ascii=False))


def build_site(
    config_path: Path,
    output_dir: Path,
    fallback_base_url: str | None,
) -> None:
    """Generate all RSS feeds, index.html, and feeds.opml into output_dir."""
    spec = load_site_spec(config_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    for feed in spec.feeds:
        build_feed_file(feed, output_dir, fallback_base_url)

    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (output_dir / INDEX_FILENAME).write_text(
        render_index_html(spec, timestamp_utc),
        encoding=OUTPUT_ENCODING,
    )
    (output_dir / OPML_FILENAME).write_text(
        render_opml(spec, fallback_base_url),
        encoding=OUTPUT_ENCODING,
    )
    print(f"Built {len(spec.feeds)} feeds, {INDEX_FILENAME}, and {OPML_FILENAME} in {output_dir}")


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

    build_site(args.config, args.output_dir, args.fallback_base_url)


if __name__ == "__main__":
    main()
