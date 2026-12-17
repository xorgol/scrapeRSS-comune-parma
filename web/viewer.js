(() => {
  "use strict";

  const LATEST_VIEW_ID = "__latest__";
  const CATALOG_URL = "./viewer-data/catalog.json";
  const LATEST_URL = "./viewer-data/latest.json";
  const VIEWER_DATA_PREFIX = "./viewer-data/";
  const JSON_SUFFIX = ".json";
  const QUERY_PARAM_FEED = "feed";
  const MODE_NATIVE_RSS = "native_rss";
  const SAFE_HREF_PREFIXES = ["http://", "https://", "./"];

  const summaryEl = document.getElementById("catalog-summary");
  const sidebarFilterEl = document.getElementById("feed-filter");
  const sidebarListEl = document.getElementById("sidebar-feeds");
  const readerEl = document.getElementById("reader");

  const payloadCache = new Map();
  let catalogData = null;
  let activeViewId = LATEST_VIEW_ID;
  let activeItemQuery = "";

  function isSafeHref(rawHref) {
    if (typeof rawHref !== "string") {
      return false;
    }
    const trimmed = rawHref.trim();
    return SAFE_HREF_PREFIXES.some((prefix) => trimmed.startsWith(prefix));
  }

  function createEl(tag, className, text) {
    const el = document.createElement(tag);
    if (className) {
      el.className = className;
    }
    if (text !== undefined && text !== null) {
      el.textContent = String(text);
    }
    return el;
  }

  function createSafeLink(href, text, className, openNewTab) {
    const anchor = createEl("a", className, text);
    if (isSafeHref(href)) {
      anchor.href = href;
    }
    if (openNewTab) {
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
    }
    return anchor;
  }

  function formatItalianDate(isoString) {
    if (!isoString) {
      return "";
    }
    const parsed = new Date(isoString);
    if (Number.isNaN(parsed.getTime())) {
      return "";
    }
    return new Intl.DateTimeFormat("it-IT", {
      dateStyle: "medium",
      timeStyle: parsed.getUTCHours() === 0 && parsed.getUTCMinutes() === 0 ? undefined : "short",
    }).format(parsed);
  }

  function absoluteRssUrl(rssUrl) {
    try {
      return new URL(rssUrl, window.location.href).href;
    } catch {
      return rssUrl;
    }
  }

  function getInitialViewFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const slug = params.get(QUERY_PARAM_FEED);
    if (!slug || !catalogData) {
      return LATEST_VIEW_ID;
    }
    const exists = catalogData.feeds.some((feed) => feed.slug === slug);
    return exists ? slug : LATEST_VIEW_ID;
  }

  function updateBrowserUrl(viewId, replaceState) {
    const nextUrl = new URL(window.location.href);
    if (viewId === LATEST_VIEW_ID) {
      nextUrl.searchParams.delete(QUERY_PARAM_FEED);
    } else {
      nextUrl.searchParams.set(QUERY_PARAM_FEED, viewId);
    }
    if (replaceState) {
      window.history.replaceState({ viewId }, "", nextUrl);
    } else {
      window.history.pushState({ viewId }, "", nextUrl);
    }
  }

  async function fetchJsonCached(url) {
    if (payloadCache.has(url)) {
      return payloadCache.get(url);
    }
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} fetching ${url}`);
    }
    const data = await response.json();
    payloadCache.set(url, data);
    return data;
  }

  function renderSidebar() {
    if (!catalogData) {
      return;
    }

    const query = sidebarFilterEl.value.trim().toLowerCase();
    sidebarListEl.textContent = "";

    const latestBtn = createEl(
      "button",
      `feed-btn${activeViewId === LATEST_VIEW_ID ? " is-active" : ""}`
    );
    latestBtn.type = "button";
    latestBtn.appendChild(createEl("span", "feed-btn-label", "Latest across Emilia-Romagna"));
    latestBtn.addEventListener("click", () => selectView(LATEST_VIEW_ID, false));
    sidebarListEl.appendChild(latestBtn);

    const groups = new Map();
    for (const feed of catalogData.feeds) {
      const label = feed.province_label || "Altri";
      if (!groups.has(label)) {
        groups.set(label, []);
      }
      groups.get(label).push(feed);
    }

    for (const [groupLabel, feeds] of groups.entries()) {
      const matching = feeds.filter((feed) => {
        if (!query) {
          return true;
        }
        const haystack = `${feed.title} ${groupLabel} ${feed.slug}`.toLowerCase();
        return haystack.includes(query);
      });

      if (matching.length === 0) {
        continue;
      }

      const details = createEl("details", "province-group");
      const containsActive = matching.some((feed) => feed.slug === activeViewId);
      if (query || containsActive || groups.size <= 3) {
        details.open = true;
      }

      const summary = createEl("summary");
      summary.appendChild(createEl("span", "", groupLabel));
      summary.appendChild(createEl("span", "", `${matching.length}`));
      details.appendChild(summary);

      const listDiv = createEl("div", "province-list");
      for (const feed of matching) {
        const btn = createEl(
          "button",
          `feed-btn${activeViewId === feed.slug ? " is-active" : ""}`
        );
        btn.type = "button";
        btn.appendChild(createEl("span", "feed-btn-label", feed.title));
        const countText = feed.has_preview ? `${feed.item_count}` : "RSS";
        btn.appendChild(createEl("span", "feed-btn-count", countText));
        btn.addEventListener("click", () => selectView(feed.slug, false));
        listDiv.appendChild(btn);
      }

      details.appendChild(listDiv);
      sidebarListEl.appendChild(details);
    }
  }

  function renderItemsList(container, items, showSourcePill) {
    const query = activeItemQuery.trim().toLowerCase();
    const filtered = items.filter((item) => {
      if (!query) {
        return true;
      }
      const haystack = `${item.title || ""} ${item.description || ""} ${item.feed_title || ""}`.toLowerCase();
      return haystack.includes(query);
    });

    if (filtered.length === 0) {
      container.appendChild(
        createEl("p", "empty-state", "No news items match the current filter.")
      );
      return;
    }

    const listEl = createEl("div", "item-list");
    for (const item of filtered) {
      const card = createEl("article", "news-card");

      const heading = createEl("h3");
      heading.appendChild(createSafeLink(item.link, item.title, "", true));
      card.appendChild(heading);

      const formattedDate = formatItalianDate(item.pub_date);
      if (formattedDate || (showSourcePill && item.feed_slug)) {
        const meta = createEl("div", "news-meta");
        if (formattedDate) {
          meta.appendChild(createEl("span", "", formattedDate));
        }
        if (showSourcePill && item.feed_slug && item.feed_title) {
          const pill = createEl("button", "source-pill", item.feed_title);
          pill.type = "button";
          pill.addEventListener("click", () => selectView(item.feed_slug, false));
          meta.appendChild(pill);
        }
        card.appendChild(meta);
      }

      if (item.description) {
        card.appendChild(createEl("p", "news-desc", item.description));
      }

      listEl.appendChild(card);
    }

    container.appendChild(listEl);
  }

  function renderLatestView(latestData) {
    readerEl.textContent = "";

    const header = createEl("div", "reader-header");
    const titleWrap = createEl("div", "reader-title-wrap");
    titleWrap.appendChild(createEl("h2", "", "Latest across Emilia-Romagna"));
    const meta = createEl(
      "div",
      "reader-meta",
      `Showing the ${latestData.items.length} most recent dated items across active feeds`
    );
    titleWrap.appendChild(meta);
    header.appendChild(titleWrap);
    readerEl.appendChild(header);

    const toolbar = createEl("div", "reader-toolbar");
    const itemSearch = createEl("input", "search-input");
    itemSearch.type = "search";
    itemSearch.placeholder = "Filter news items by keyword or municipality...";
    itemSearch.value = activeItemQuery;
    itemSearch.addEventListener("input", () => {
      activeItemQuery = itemSearch.value;
      const body = document.getElementById("reader-items");
      if (body) {
        body.textContent = "";
        renderItemsList(body, latestData.items, true);
      }
    });
    toolbar.appendChild(itemSearch);
    readerEl.appendChild(toolbar);

    const itemsWrap = createEl("div");
    itemsWrap.id = "reader-items";
    renderItemsList(itemsWrap, latestData.items, true);
    readerEl.appendChild(itemsWrap);
  }

  function renderFeedView(feedMeta, feedData) {
    readerEl.textContent = "";

    const header = createEl("div", "reader-header");
    const titleWrap = createEl("div", "reader-title-wrap");
    titleWrap.appendChild(createEl("h2", "", feedMeta.title));

    const metaRow = createEl("div", "reader-meta");
    const isNative = feedMeta.mode === MODE_NATIVE_RSS;
    metaRow.appendChild(
      createEl(
        "span",
        `badge ${isNative ? "badge-native" : "badge-generated"}`,
        isNative ? "Official RSS" : "Generated RSS"
      )
    );
    if (feedMeta.province_label) {
      metaRow.appendChild(createEl("span", "", feedMeta.province_label));
    }
    const items = feedData && Array.isArray(feedData.items) ? feedData.items : [];
    if (items.length > 0) {
      metaRow.appendChild(createEl("span", "", `${items.length} items`));
    }
    titleWrap.appendChild(metaRow);
    header.appendChild(titleWrap);

    const actions = createEl("div", "reader-actions");
    const copyBtn = createEl("button", "btn", "Copy RSS URL");
    copyBtn.type = "button";
    copyBtn.addEventListener("click", async () => {
      const fullUrl = absoluteRssUrl(feedMeta.rss_url);
      try {
        await navigator.clipboard.writeText(fullUrl);
        copyBtn.textContent = "Copied!";
        setTimeout(() => {
          copyBtn.textContent = "Copy RSS URL";
        }, 1600);
      } catch {
        window.prompt("Copy this RSS URL:", fullUrl);
      }
    });
    actions.appendChild(copyBtn);
    actions.appendChild(createSafeLink(feedMeta.rss_url, "Open RSS XML", "btn", true));
    actions.appendChild(createSafeLink(feedMeta.url, "Visit Portal", "btn", true));
    header.appendChild(actions);
    readerEl.appendChild(header);

    if (!feedMeta.has_preview || items.length === 0) {
      const notice = createEl(
        "div",
        "notice",
        "Inline preview is unavailable for this official feed right now. Use 'Open RSS XML' or 'Copy RSS URL' above to read it directly in your RSS reader."
      );
      readerEl.appendChild(notice);
      return;
    }

    const toolbar = createEl("div", "reader-toolbar");
    const itemSearch = createEl("input", "search-input");
    itemSearch.type = "search";
    itemSearch.placeholder = "Filter items in this feed...";
    itemSearch.value = activeItemQuery;
    itemSearch.addEventListener("input", () => {
      activeItemQuery = itemSearch.value;
      const body = document.getElementById("reader-items");
      if (body) {
        body.textContent = "";
        renderItemsList(body, items, false);
      }
    });
    toolbar.appendChild(itemSearch);
    readerEl.appendChild(toolbar);

    const itemsWrap = createEl("div");
    itemsWrap.id = "reader-items";
    renderItemsList(itemsWrap, items, false);
    readerEl.appendChild(itemsWrap);
  }

  async function selectView(viewId, replaceUrlState) {
    activeViewId = viewId;
    activeItemQuery = "";
    updateBrowserUrl(viewId, replaceUrlState);
    renderSidebar();

    readerEl.textContent = "";
    readerEl.appendChild(createEl("p", "empty-state", "Loading news items..."));

    try {
      if (viewId === LATEST_VIEW_ID) {
        const latestData = await fetchJsonCached(LATEST_URL);
        renderLatestView(latestData);
        return;
      }

      const feedMeta = catalogData.feeds.find((feed) => feed.slug === viewId);
      if (!feedMeta) {
        renderLatestView(await fetchJsonCached(LATEST_URL));
        return;
      }

      if (!feedMeta.has_preview) {
        renderFeedView(feedMeta, { items: [] });
        return;
      }

      const feedData = await fetchJsonCached(
        `${VIEWER_DATA_PREFIX}${encodeURIComponent(feedMeta.slug)}${JSON_SUFFIX}`
      );
      renderFeedView(feedMeta, feedData);
    } catch (err) {
      readerEl.textContent = "";
      readerEl.appendChild(
        createEl("div", "notice", `Unable to load feed preview (${err.message}).`)
      );
    }
  }

  async function init() {
    try {
      catalogData = await fetchJsonCached(CATALOG_URL);
      const total = catalogData.feeds.length;
      const previews = catalogData.feeds.filter((feed) => feed.has_preview).length;
      summaryEl.textContent = `${total} feeds active (${previews} browsable inline) · Updated ${catalogData.generated_at_utc}`;

      sidebarFilterEl.addEventListener("input", renderSidebar);
      window.addEventListener("popstate", () => {
        selectView(getInitialViewFromUrl(), true);
      });

      const initialView = getInitialViewFromUrl();
      await selectView(initialView, true);
    } catch (err) {
      summaryEl.textContent = "Failed to load feed catalog.";
      readerEl.textContent = "";
      readerEl.appendChild(
        createEl("div", "notice", `Could not initialize news viewer (${err.message}).`)
      );
    }
  }

  init();
})();
