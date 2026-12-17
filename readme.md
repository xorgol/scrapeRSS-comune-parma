# Italian Local Government RSS Feeds

Config-driven RSS 2.0 feed generator for Italian municipal and regional portals, built and published automatically with **GitHub Actions + GitHub Pages** (free, no VPS or headless Chrome needed).

## Live feeds

- Landing page: https://xorgol.github.io/scrapeRSS-comune-parma/
- Subscribe to all feeds at once (OPML): https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml

| Feed | Source portal | RSS URL |
| --- | --- | --- |
| Novità Comune di Parma | https://www.comune.parma.it/it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/comune.rss |
| Eventi Comune di Parma | https://www.comune.parma.it/it/vivere-parma/eventi | https://xorgol.github.io/scrapeRSS-comune-parma/comune-eventi.rss |
| Novità Patrimonio Culturale Emilia-Romagna | https://patrimonioculturale.regione.emilia-romagna.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/regione.rss |
| Novità Comune di Reggio Emilia | https://www.comune.reggioemilia.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/reggio.rss |

---

## Set up RSS feeds for your own local government

You can host RSS feeds for your own city/region for free on GitHub Pages without running any server:

1. **Fork this repository** on GitHub (click **Fork** in the top-right).
2. **Enable GitHub Pages via GitHub Actions** in your fork:
   - Go to **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**.
3. **Edit `feeds.json`** to list the portals you want to follow. Minimal 3-field entry:
   ```json
   {
     "site_title": "My Municipality RSS Feeds",
     "feeds": [
       {
         "slug": "my-city",
         "title": "Novità Comune di ...",
         "url": "https://www.comune.example.it/novita/notizie"
       }
     ]
   }
   ```
4. **Commit to `main`** (or open **Actions → Publish RSS feeds to GitHub Pages → Run workflow**).
5. **Subscribe** in any RSS reader using `https://<your-username>.github.io/<your-repo>/<slug>.rss`, or import `feeds.opml` from your Pages root.

### `feeds.json` reference

Required per feed: `slug` (filename stem, `a-zA-Z0-9_-`), `title`, and `url`. Optional fields:

| Field | Default | Description |
| --- | --- | --- |
| `portal_types` | `["News Item"]` | Plone content types to query (e.g. `["Event"]`, `["News Item", "ExternalNews"]`). |
| `api_prefixes` | `["/++api++", "/api"]` | Order of Plone REST API prefixes to probe. |
| `path_query` | `null` | Optional Plone path filter (e.g. `"/it/novita"`). |
| `max_items` | `30` | Maximum number of items per feed. |
| `language` | `"it"` | RSS `<language>` tag. |
| `mode` | `"auto"` | `"auto"` (Plone API then Bootstrap HTML fallback), `"plone_api"`, or `"bootstrap_html"`. |

---

## Test a municipality locally before adding it

1. Clone your fork and install the dependencies (`requests`, `rfeed`, `beautifulsoup4`):
   ```bash
   git clone https://github.com/<your-username>/scrapeRSS-comune-parma.git
   cd scrapeRSS-comune-parma
   pip install -r requirements.txt
   ```
2. Probe any municipal news or events URL with `--test-url`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.reggioemilia.it/novita/notizie
   ```
   It prints the detected backend (`plone_api` or `bootstrap_html`), sample titles, and a ready-to-paste `feeds.json` entry. For Plone events pages, pass `--portal-type Event`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.parma.it/it/vivere-parma/eventi --portal-type Event
   ```
3. Build the entire local preview (`_site/*.rss`, `_site/index.html`, `_site/feeds.opml`):
   ```bash
   python3 build_feeds.py --output-dir _site
   ```
4. The original single-feed entry points still work too:
   ```bash
   python3 selenium101.py > comune.rss
   python3 selenium-regione.py -o regione.rss
   python3 selenium101.py https://www.comune.reggioemilia.it/novita/notizie > reggio.rss
   ```

---

## How it works & compatibility notes

- **Plone / Volto REST API (`plone_api`)**: Many Italian PA portals built on [Bootstrap Italia](https://italia.github.io/bootstrap-italia/) + Plone/Volto expose a public `@search` JSON endpoint at `/++api++/@search` or `/api/@search`. `plone_rss.py` fetches titles, descriptions, UTC-normalized `pubDate`s, and strips API prefixes so `<link>` and `<guid>` point to the public web pages.
- **Bootstrap Italia HTML fallback (`bootstrap_html`)**: If a site doesn't expose the Plone JSON API, `auto` mode falls back to parsing server-rendered `.card-title` / `.card-text` HTML elements via BeautifulSoup (no Selenium or Chrome needed).
- **Resilient hourly publishing**: `.github/workflows/publish-feeds.yml` runs hourly (`15 * * * *`). If one upstream portal is temporarily unreachable, `build_feeds.py` preserves the previously published `.rss` file from GitHub Pages instead of overwriting it with an error or blank file.
- **Native RSS alternatives**: Some municipalities—like [Piacenza](https://www.comune.piacenza.it/it/feeds) and [Modena](http://www.comune.modena.it/salastampa/comunicati/RSS)—already publish native RSS feeds. Kudos to them!
