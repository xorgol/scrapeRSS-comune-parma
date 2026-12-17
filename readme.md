# Emilia-Romagna Local Government RSS Feeds

Config-driven RSS 2.0 feed aggregator and generator for Italian municipal and regional portals, built and published automatically with **GitHub Actions + GitHub Pages** (free, no VPS or headless Chrome needed).

## Coverage & live feeds

- Interactive news viewer (browse items by municipality, filter by keyword/province, copy RSS URLs, or deep-link via `?feed=<slug>`): https://xorgol.github.io/scrapeRSS-comune-parma/
- One-click OPML subscription bundle (all 155 feeds): https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml

Across **330** Emilia-Romagna municipalities in IndicePA, **155** compatible feeds are currently configured (covering all 9 provinces plus Regione Emilia-Romagna):

- **135** official native RSS feeds linked directly in `index.html` and `feeds.opml` (no redundant scraping)
- **10** OpenCity Italia / OpenPA API feeds (`opencity_api`)
- **5** Plone / Volto REST API feeds (`plone_api`)
- **5** server-rendered Bootstrap Italia HTML feeds (`bootstrap_html`)

### Featured feeds

| Feed | Source portal | RSS URL |
| --- | --- | --- |
| Novità Comune di Parma | https://www.comune.parma.it/it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/comune.rss |
| Eventi Comune di Parma | https://www.comune.parma.it/it/vivere-parma/eventi | https://xorgol.github.io/scrapeRSS-comune-parma/comune-eventi.rss |
| Novità Patrimonio Culturale Emilia-Romagna | https://patrimonioculturale.regione.emilia-romagna.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/regione.rss |
| Novità Comune di Reggio Emilia | https://www.comune.reggioemilia.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/reggio.rss |
| Novità Comune di Solignano | https://www.comune.solignano.pr.it/EG0/EGSCHTST6.HBL?en=eg260&MESSA=PUBBLICA | https://xorgol.github.io/scrapeRSS-comune-parma/solignano.rss |

---

## Generate feeds for any Italian region automatically

You can discover and publish feeds for any Italian region (or a single province) using the official IndicePA open-data dataset:

1. **Fork this repository** and enable **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Clone your fork and install dependencies:
   ```bash
   git clone https://github.com/<your-username>/scrapeRSS-comune-parma.git
   cd scrapeRSS-comune-parma
   pip install -r requirements.txt
   ```
3. Run `discover_region.py` for your region (or filter to one province with `--province`):
   ```bash
   python3 discover_region.py --region "Toscana" --output feeds.json
   # Or a single province:
   python3 discover_region.py --region "Toscana" --province FI --output feeds.json
   ```
4. Commit and push `feeds.json` to `main` — GitHub Actions builds `*.rss`, `index.html`, and `feeds.opml` hourly and publishes them at `https://<your-username>.github.io/<your-repo>/`.

---

## Add or test a single municipality manually

1. Probe any municipal news or events URL with `--test-url`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.reggioemilia.it/novita/notizie
   ```
   It prints the detected backend (`plone_api`, `opencity_api`, or `bootstrap_html`), sample titles, and a ready-to-paste `feeds.json` entry. For Plone events pages, pass `--portal-type Event`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.parma.it/it/vivere-parma/eventi --portal-type Event
   ```
2. Build a full local preview (`_site/*.rss`, `_site/index.html`, `_site/feeds.opml`):
   ```bash
   python3 build_feeds.py --output-dir _site --workers 16
   ```
3. The original single-feed CLI entry points still work too:
   ```bash
   python3 selenium101.py > comune.rss
   python3 selenium-regione.py -o regione.rss
   ```

### `feeds.json` reference

Required per feed: `slug` (filename stem, `a-zA-Z0-9_-`), `title`, and `url`. Optional fields:

| Field | Default | Description |
| --- | --- | --- |
| `mode` | `"auto"` | `"native_rss"`, `"plone_api"`, `"opencity_api"`, `"bootstrap_html"`, or `"auto"`. |
| `feed_url` | `null` | Required when `mode` is `"native_rss"`; linked directly without scraping. |
| `province` | `""` | Two-letter province code (e.g. `"PR"`, `"RE"`) or `"Regione"` for grouping in HTML/OPML. |
| `portal_types` | `["News Item"]` | Plone content types to query (e.g. `["Event"]`, `["News Item", "ExternalNews"]`). |
| `api_prefixes` | `["/++api++", "/api"]` | Order of Plone REST API prefixes to probe. |
| `path_query` | `null` | Optional Plone path filter (e.g. `"/it/novita"`). |
| `max_items` | `30` | Maximum number of items per generated feed. |
| `language` | `"it"` | RSS `<language>` tag. |

---

## How it works & compatibility notes

- **Official RSS first (`native_rss`)**: Municipalities that already publish an official RSS/Atom feed (such as Piacenza, Modena, Cesena, Forlì, and many Municipium/WordPress portals) are linked directly in `index.html` and `feeds.opml` without redundant scraping. Kudos to them!
- **Plone / Volto REST API (`plone_api`)**: Portals exposing `@search` JSON at `/++api++/@search` or `/api/@search` return structured titles, descriptions, and UTC-normalized `pubDate`s, with API prefixes stripped from item links.
- **OpenCity Italia / OpenPA (`opencity_api`)**: Portals built on OpenCity expose recent articles via `/api/opendata/v2/content/search/...`.
- **Bootstrap Italia HTML fallback (`bootstrap_html`)**: Server-rendered `.card-title` / `.card-text` pages are parsed via BeautifulSoup (no Selenium or Chrome needed).
- **Resilient parallel builds**: `.github/workflows/publish-feeds.yml` runs hourly (`15 * * * *`) using `--workers 16` and `--fallback-base-url`, preserving previously published feeds on transient upstream errors and tolerating single-site outages.
