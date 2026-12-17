# Introduction

Quick scripts for generating RSS 2.0 feeds for:

- [Comune di Parma news](https://www.comune.parma.it/it/novita/notizie) → https://xorgol.github.io/scrapeRSS-comune-parma/comune.rss
- [Patrimonio Culturale Emilia-Romagna news](https://patrimonioculturale.regione.emilia-romagna.it/novita/notizie) → https://xorgol.github.io/scrapeRSS-comune-parma/regione.rss

A landing page listing both feeds is available at https://xorgol.github.io/scrapeRSS-comune-parma/.

Both feeds fetch the latest 30 items—including publication dates (`pubDate`) and stable `guid`s—directly from each site's public Plone/Volto REST API (`@search`), with no Selenium or headless Chrome required.

# How it works (GitHub Actions + GitHub Pages)

The repository is built and published automatically on GitHub:

- `plone_rss.py` — shared Plone REST API client and RSS generator (`requests` + `rfeed`, with retries and UTC date normalization).
- `selenium101.py` — entry point for Comune di Parma (filename kept for backwards compatibility).
- `selenium-regione.py` — entry point for Patrimonio Culturale Emilia-Romagna.
- `index.html` — static landing page with RSS auto-discovery `<link>` tags.
- `.github/workflows/publish-feeds.yml` — GitHub Actions workflow that runs hourly (`15 * * * *`), on manual `workflow_dispatch`, and on pushes to `main` (ignoring `readme.md`). If one upstream site fails transiently, the workflow falls back to the previously published feed so an outage on one site does not overwrite the other.

To host a fork on GitHub Pages, enable **Settings → Pages → Build and deployment → Source: GitHub Actions**.

# Local installation and usage

1. Clone this repository:
   ```bash
   git clone https://github.com/xorgol/scrapeRSS-comune-parma.git
   cd scrapeRSS-comune-parma
   ```
2. Install Python dependencies (only `requests` and `rfeed` are needed):
   ```bash
   pip install -r requirements.txt
   ```
3. Generate either feed to stdout or directly to a UTF-8 file with `-o`/`--output`:
   ```bash
   python3 selenium101.py > comune.rss
   python3 selenium101.py -o comune.rss

   python3 selenium-regione.py > regione.rss
   python3 selenium-regione.py -o regione.rss
   ```

# Different municipalities

Many Italian local government websites have adopted the standardized [Bootstrap Italia](https://italia.github.io/bootstrap-italia/) / Plone-Volto stack, so the same REST API pattern often works across different municipalities with a custom URL argument:

```bash
python3 selenium101.py https://www.comune.re.it/novita/notizie > reggio.rss
```

`plone_rss.py` automatically tries both `/api/@search` and `/++api++/@search` endpoints and strips API prefixes from item links so `<link>` and `<guid>` point to the public web pages.

Some municipalities, like [Piacenza](https://www.comune.piacenza.it/it/feeds) and [Modena](http://www.comune.modena.it/salastampa/comunicati/RSS), do the smart thing and already provide proper native RSS feeds. Kudos to them!
