# Italian Local Government RSS Feeds (Phase 2: 9 Regions)

Config-driven RSS 2.0 feed aggregator and generator for Italian regional, provincial, university, and municipal portals, built and published automatically with **GitHub Actions + GitHub Pages** (free, no VPS or headless Chrome needed).

## Coverage & live feeds

- Interactive multi-region news viewer (filter by region/entity/keyword, copy RSS URLs, or deep-link via `?region=<slug>` / `?feed=<slug>`): https://xorgol.github.io/scrapeRSS-comune-parma/
- One-click nationwide OPML subscription bundle (all **1,825** configured feeds): https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml

**1,825** feeds are currently configured across **9** regions (covering **Regioni**, **Province & Città Metropolitane**, **Università & DSU**, and **Comuni** from IndicePA):

| Region | Feeds | Regione | Province / CM | Università / DSU | Comuni | Per-region OPML |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Veneto | 428 | 0 | 3 | 3 | 422 | [veneto.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/veneto.opml) |
| Emilia-Romagna | 344 | 12 | 8 | 4 | 320 | [emilia-romagna.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/emilia-romagna.opml) |
| Trentino-Alto Adige/Südtirol | 281 | 2 | 0 | 1 | 278 | [trentino-alto-adige-sudtirol.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/trentino-alto-adige-sudtirol.opml) |
| Toscana | 241 | 0 | 7 | 6 | 228 | [toscana.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/toscana.opml) |
| Marche | 188 | 0 | 1 | 4 | 183 | [marche.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/marche.opml) |
| Liguria | 155 | 1 | 1 | 2 | 151 | [liguria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/liguria.opml) |
| Umbria | 75 | 1 | 1 | 0 | 73 | [umbria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/umbria.opml) |
| Valle d'Aosta/Vallée d'Aoste | 70 | 0 | 0 | 0 | 70 | [valle-d-aosta-vallee-d-aoste.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/valle-d-aosta-vallee-d-aoste.opml) |
| Friuli-Venezia Giulia | 43 | 1 | 0 | 2 | 40 | [friuli-venezia-giulia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/friuli-venezia-giulia.opml) |
| **Total configured** | **1,825** | **17** | **21** | **20** | **1,767** | [feeds.opml](https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml) |

*(Note: During the Phase 2 full local build, `1,716/1,825` feeds succeeded in `3m24s`; `102` of the `109` omitted feeds were `.tn.it` OpenCity portals hitting shared Trentino cluster rate-limiting under 40 concurrent workers, which CI preserves automatically via `--fallback-base-url`.)*

Breakdown across all **1,825** configured feeds by extraction mode:

- **868** server-rendered Bootstrap Italia / Design Comuni Italia HTML feeds (`bootstrap_html`)
- **700** official native RSS feeds linked directly in the viewer and OPML bundles (`native_rss`)
- **170** OpenCity Italia / OpenPA API feeds (`opencity_api`)
- **71** Lepida MyPortal REST API feeds (`myportal_api`)
- **8** Plone / Volto REST API feeds (`plone_api`)
- **8** WordPress REST API feeds (`wp_api`)

> **Why are some entities still omitted?** Closed legacy CMS portals without public RSS, REST JSON, or standard Bootstrap Italia cards (notably `174` in Friuli-Venezia Giulia where most municipalities share a custom regional portal, `101` in Veneto, `64` in Phase 1, `30` in Liguria, `6` in Emilia-Romagna, and `5` in Trentino-Alto Adige/Südtirol) and unreachable hosts during discovery (`108` in Phase 2, `65` in Phase 1, `5` in Emilia-Romagna) are skipped.

### Curated Emilia-Romagna highlights

- **Regione Emilia-Romagna (`Regione`, 12 feeds)**: Patrimonio Culturale (`regione.rss`) plus 11 official thematic feeds (`regione-notizie`, `regione-portale`, `regione-ambiente`, `regione-salute`, `regione-mobilita`, `regione-agricoltura`, `regione-scuola`, `regione-lavoro`, `regione-imprese`, `regione-sociale`, `regione-protezione-civile`).
- **Province & Città Metropolitana (`Province`, 8 feeds)**: Città Metropolitana di Bologna and the provinces of Ferrara, Forlì-Cesena, Modena, Parma, Ravenna, Reggio Emilia, and Rimini.
- **Università & ER.GO (`Università`, 4 feeds)**: Università di Bologna (`unibo`), Università di Ferrara (`unife.rss`), Università di Parma (`unipr.rss`), and ER.GO (`ergo`).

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
3. Run `discover_region.py` for one or more comma-separated regions (use `--scope comuni_only` to skip Region/Province/University portals, `--province` for a single province, or `--preserve-config feeds.json` to merge incrementally):
   ```bash
   python3 discover_region.py --region "Toscana" --output feeds.json
   # Incremental multi-region merge:
   python3 discover_region.py --region "Umbria,Marche,Toscana" --preserve-config feeds.json --output feeds.json
   # Or a single province:
   python3 discover_region.py --region "Toscana" --province FI --output feeds.json
   ```
4. Commit and push `feeds.json` to `main` — GitHub Actions builds `*.rss`, `index.html`, `feeds.opml`, and per-region `opml/*.opml` bundles hourly and publishes them at `https://<your-username>.github.io/<your-repo>/`.

---

## Add or test a single municipality manually

1. Probe any municipal news or events URL with `--test-url`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.reggioemilia.it/novita/notizie
   ```
   It prints the detected backend (`native_rss`, `plone_api`, `opencity_api`, `myportal_api`, `wp_api`, or `bootstrap_html`), sample titles, and a ready-to-paste `feeds.json` entry. For Plone events pages, pass `--portal-type Event`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.parma.it/it/vivere-parma/eventi --portal-type Event
   ```
2. Build a full local preview (`_site/*.rss`, `_site/index.html`, `_site/feeds.opml`, `_site/opml/*.opml`, `_site/viewer-data/*.json`):
   ```bash
   python3 build_feeds.py --output-dir _site --workers 40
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
| `mode` | `"auto"` | `"native_rss"`, `"plone_api"`, `"opencity_api"`, `"myportal_api"`, `"wp_api"`, `"bootstrap_html"`, or `"auto"`. |
| `feed_url` | `null` | Required when `mode` is `"native_rss"`; linked directly without scraping. |
| `province` | `""` | Two-letter province code (e.g. `"PR"`, `"RE"`) or curated group (`"Regione"`, `"Province"`, `"Università"`) in HTML/OPML. |
| `region` | `"Emilia-Romagna"` | Region name used for top-level viewer filtering, regional `latest-<slug>.json`, and `opml/<slug>.opml`. |
| `portal_types` | `["News Item"]` | Plone content types to query (e.g. `["Event"]`, `["News Item", "ExternalNews"]`). |
| `api_prefixes` | `["/++api++", "/api"]` | Order of Plone REST API prefixes to probe. |
| `path_query` | `null` | Optional Plone path filter (e.g. `"/it/novita"`). |
| `tenant` | `null` | Lepida MyPortal tenant slug for `myportal_api` (optional; inferred from HTML when omitted). |
| `wp_endpoint` | `null` | WordPress REST endpoint name for `wp_api` (e.g. `"posts"`, `"avvisi"`, `"news"`). |
| `max_items` | `30` | Maximum number of items per generated feed. |
| `language` | `"it"` | RSS `<language>` tag. |

---

## How it works & compatibility notes

- **Official RSS first (`native_rss`)**: Portals that already publish an official RSS/Atom feed (including Regione thematic channels, UniBo, ER.GO, TYPO3 `/?type=100`, ASP.NET `/files/rss/notizie.xml`, `/feed-rss` indexes, Municipium, and WordPress portals) are linked directly in `index.html` and `feeds.opml` without redundant scraping, while also generating `viewer-data/*.json` previews for the web viewer.
- **Lepida MyPortal REST API (`myportal_api`)**: Many Emilia-Romagna municipalities (plus Bologna Città Metropolitana and Provincia di Parma) run Lepida MyPortal; news items are fetched from the public MyPortal content search JSON API by `tenant`.
- **Plone / Volto REST API (`plone_api`)**: Portals exposing `@search` JSON at `/++api++/@search` or `/api/@search` return structured titles, descriptions, and UTC-normalized `pubDate`s, with API prefixes stripped from item links.
- **OpenCity Italia / OpenPA (`opencity_api`)**: Portals built on OpenCity expose recent articles via `/api/opendata/v2/content/search/...`.
- **WordPress REST API (`wp_api`)**: WordPress sites (such as Provincia di Modena and Provincia di Reggio Emilia) expose JSON posts/custom post types under `/wp-json/wp/v2/<endpoint>`.
- **Bootstrap Italia HTML fallback (`bootstrap_html`)**: Server-rendered `.card` pages (standard `.card-title` / `<a><h3 class="card-title">` wrappers, `<a class="card-title">`, Design Comuni Italia WordPress `h3/h4.title-small-semi-bold-big`, Kibernetes `.cmp-list-card-img__body-title`, and `.card-calendar` / Italian month dates) are parsed via BeautifulSoup with `?tipo=` taxonomy filters excluded and dated cards sorted newest-first (no Selenium or Chrome needed).
- **Resilient parallel builds**: `.github/workflows/publish-feeds.yml` runs hourly (`15 * * * *`) using `--workers 40` and `--fallback-base-url`, preserving previously published feeds on transient upstream errors and tolerating single-site outages.
