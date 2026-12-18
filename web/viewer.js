(() => {
  "use strict";

  const LATEST_VIEW_ID = "__latest__";
  const LATEST_GROUP_VIEW_PREFIX = "__group__:";
  const ALL_REGIONS_ID = "";
  const ALL_PROVINCES_ID = "";
  const CATALOG_URL = "./viewer-data/catalog.json";
  const LATEST_URL = "./viewer-data/latest.json";
  const LATEST_REGION_PREFIX = "./viewer-data/latest-";
  const VIEWER_DATA_PREFIX = "./viewer-data/";
  const JSON_SUFFIX = ".json";
  const QUERY_PARAM_FEED = "feed";
  const QUERY_PARAM_REGION = "region";
  const QUERY_PARAM_PROVINCE = "province";
  const MODE_NATIVE_RSS = "native_rss";
  const SAFE_HREF_PREFIXES = ["http://", "https://", "./"];
  const MAX_SEARCH_RESULTS = 250;
  const CLIPBOARD_RESET_MS = 1600;
  const AUTO_OPEN_GROUP_LIMIT = 3;

  const HistoryMode = Object.freeze({
    PUSH: "push",
    REPLACE: "replace",
  });
  const LinkTarget = Object.freeze({
    NEW_TAB: "new_tab",
    SAME_TAB: "same_tab",
  });
  const SourceDisplay = Object.freeze({
    WITH_PILL: "with_pill",
    NO_PILL: "no_pill",
  });

  const summaryEl = document.getElementById("catalog-summary");
  const regionFilterEl = document.getElementById("region-filter");
  const provinceFilterEl = document.getElementById("province-filter");
  const opmlRegionLinkEl = document.getElementById("opml-region-link");
  const sidebarFilterEl = document.getElementById("feed-filter");
  const sidebarListEl = document.getElementById("sidebar-feeds");
  const readerEl = document.getElementById("reader");

  const payloadCache = new Map();
  let catalogData = null;
  let activeRegionSlug = ALL_REGIONS_ID;
  let activeProvinceSlug = ALL_PROVINCES_ID;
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

  function createSafeLink(href, text, className, linkTarget) {
    const anchor = createEl("a", className, text);
    if (isSafeHref(href)) {
      anchor.href = href;
    }
    if (linkTarget === LinkTarget.NEW_TAB) {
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

  function findRegionMeta(regionSlug) {
    if (!catalogData || !Array.isArray(catalogData.regions) || !regionSlug) {
      return null;
    }
    return catalogData.regions.find((region) => region.slug === regionSlug) || null;
  }

  function populateRegionSelect() {
    if (!regionFilterEl || !catalogData) {
      return;
    }
    const regions = Array.isArray(catalogData.regions) ? catalogData.regions : [];
    regionFilterEl.textContent = "";

    const allOption = createEl("option", "", `All regions (${catalogData.feeds.length})`);
    allOption.value = ALL_REGIONS_ID;
    regionFilterEl.appendChild(allOption);

    for (const region of regions) {
      const opt = createEl("option", "", `${region.name} (${region.feed_count})`);
      opt.value = region.slug;
      regionFilterEl.appendChild(opt);
    }

    regionFilterEl.hidden = regions.length <= 1;
    regionFilterEl.value = activeRegionSlug;
  }

  function findGroupMeta(regionMeta, groupSlug) {
    if (!regionMeta || !Array.isArray(regionMeta.groups) || !groupSlug) {
      return null;
    }
    return regionMeta.groups.find((group) => group.slug === groupSlug) || null;
  }

  function populateProvinceSelect(regionMeta) {
    if (!provinceFilterEl) {
      return;
    }
    const groups = regionMeta && Array.isArray(regionMeta.groups) ? regionMeta.groups : [];
    provinceFilterEl.textContent = "";
    if (!regionMeta || groups.length === 0) {
      provinceFilterEl.hidden = true;
      return;
    }

    const allOption = createEl("option", "", `All provinces (${regionMeta.feed_count})`);
    allOption.value = ALL_PROVINCES_ID;
    provinceFilterEl.appendChild(allOption);

    for (const group of groups) {
      const opt = createEl("option", "", `${group.label} (${group.feed_count})`);
      opt.value = group.slug;
      provinceFilterEl.appendChild(opt);
    }

    provinceFilterEl.hidden = false;
    provinceFilterEl.value = activeProvinceSlug;
  }

  function syncRegionControls() {
    if (regionFilterEl) {
      regionFilterEl.value = activeRegionSlug;
    }
    const regionMeta = findRegionMeta(activeRegionSlug);
    populateProvinceSelect(regionMeta);

    if (!opmlRegionLinkEl) {
      return;
    }
    if (!regionMeta) {
      opmlRegionLinkEl.hidden = true;
      return;
    }
    opmlRegionLinkEl.href = regionMeta.opml_url;
    opmlRegionLinkEl.textContent = `Download ${regionMeta.name} OPML`;
    opmlRegionLinkEl.hidden = false;
  }

  function getInitialStateFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const slug = params.get(QUERY_PARAM_FEED);
    const regionParam = params.get(QUERY_PARAM_REGION) || ALL_REGIONS_ID;
    const provinceParam = params.get(QUERY_PARAM_PROVINCE) || ALL_PROVINCES_ID;
    if (!catalogData) {
      return {
        regionSlug: ALL_REGIONS_ID,
        provinceSlug: ALL_PROVINCES_ID,
        viewId: LATEST_VIEW_ID,
      };
    }

    if (slug) {
      const feedMeta = catalogData.feeds.find((feed) => feed.slug === slug);
      if (feedMeta) {
        return {
          regionSlug: feedMeta.region_slug || ALL_REGIONS_ID,
          provinceSlug: feedMeta.province_slug || ALL_PROVINCES_ID,
          viewId: feedMeta.slug,
        };
      }
    }

    const regionMeta = findRegionMeta(regionParam);
    const groupMeta = findGroupMeta(regionMeta, provinceParam);
    if (regionMeta && groupMeta) {
      return {
        regionSlug: regionMeta.slug,
        provinceSlug: groupMeta.slug,
        viewId: `${LATEST_GROUP_VIEW_PREFIX}${groupMeta.slug}`,
      };
    }

    return {
      regionSlug: regionMeta ? regionMeta.slug : ALL_REGIONS_ID,
      provinceSlug: ALL_PROVINCES_ID,
      viewId: LATEST_VIEW_ID,
    };
  }

  function updateBrowserUrl(viewId, regionSlug, provinceSlug, historyMode) {
    const nextUrl = new URL(window.location.href);
    if (regionSlug) {
      nextUrl.searchParams.set(QUERY_PARAM_REGION, regionSlug);
    } else {
      nextUrl.searchParams.delete(QUERY_PARAM_REGION);
    }

    if (regionSlug && provinceSlug && viewId.startsWith(LATEST_GROUP_VIEW_PREFIX)) {
      nextUrl.searchParams.set(QUERY_PARAM_PROVINCE, provinceSlug);
    } else {
      nextUrl.searchParams.delete(QUERY_PARAM_PROVINCE);
    }

    if (viewId === LATEST_VIEW_ID || viewId.startsWith(LATEST_GROUP_VIEW_PREFIX)) {
      nextUrl.searchParams.delete(QUERY_PARAM_FEED);
    } else {
      nextUrl.searchParams.set(QUERY_PARAM_FEED, viewId);
    }

    const state = { viewId, regionSlug, provinceSlug };
    if (historyMode === HistoryMode.REPLACE) {
      window.history.replaceState(state, "", nextUrl);
    } else {
      window.history.pushState(state, "", nextUrl);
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
    const regionMeta = findRegionMeta(activeRegionSlug);
    const groupMeta = findGroupMeta(regionMeta, activeProvinceSlug);
    const latestLabel = regionMeta ? `Latest in ${regionMeta.name}` : "Latest across Italy";

    sidebarListEl.textContent = "";

    const latestBtn = createEl(
      "button",
      `feed-btn${activeViewId === LATEST_VIEW_ID ? " is-active" : ""}`
    );
    latestBtn.type = "button";
    latestBtn.appendChild(createEl("span", "feed-btn-label", latestLabel));
    latestBtn.addEventListener("click", () => {
      activeProvinceSlug = ALL_PROVINCES_ID;
      syncRegionControls();
      selectView(LATEST_VIEW_ID, HistoryMode.PUSH);
    });
    sidebarListEl.appendChild(latestBtn);

    const regions = Array.isArray(catalogData.regions) ? catalogData.regions : [];
    // When viewing all regions without a search query, list regions first to keep the sidebar compact.
    if (activeRegionSlug === ALL_REGIONS_ID && !query && regions.length > 1) {
      for (const reg of regions) {
        const regBtn = createEl("button", "feed-btn");
        regBtn.type = "button";
        regBtn.appendChild(createEl("span", "feed-btn-label", reg.name));
        regBtn.appendChild(createEl("span", "feed-btn-count", `${reg.feed_count}`));
        regBtn.addEventListener("click", () => {
          activeRegionSlug = reg.slug;
          activeProvinceSlug = ALL_PROVINCES_ID;
          syncRegionControls();
          selectView(LATEST_VIEW_ID, HistoryMode.PUSH);
        });
        sidebarListEl.appendChild(regBtn);
      }
      return;
    }

    let scopedFeeds = activeRegionSlug
      ? catalogData.feeds.filter((feed) => feed.region_slug === activeRegionSlug)
      : catalogData.feeds;
    if (regionMeta && groupMeta && !query) {
      scopedFeeds = scopedFeeds.filter((feed) => feed.province_slug === groupMeta.slug);
    }

    const matching = scopedFeeds.filter((feed) => {
      if (!query) {
        return true;
      }
      const haystack = `${feed.title} ${feed.province_label || ""} ${feed.region || ""} ${feed.slug}`.toLowerCase();
      return haystack.includes(query);
    });

    if (matching.length === 0) {
      sidebarListEl.appendChild(createEl("p", "sidebar-hint", "No matching feeds."));
      return;
    }

    const capped = matching.slice(0, MAX_SEARCH_RESULTS);
    const groups = new Map();
    for (const feed of capped) {
      const label = activeRegionSlug
        ? feed.province_label || "Altri"
        : `${feed.region || ""} · ${feed.province_label || "Altri"}`;
      if (!groups.has(label)) {
        groups.set(label, { provinceSlug: feed.province_slug || "", feeds: [] });
      }
      groups.get(label).feeds.push(feed);
    }

    for (const [groupLabel, groupObj] of groups.entries()) {
      const feeds = groupObj.feeds;
      const groupViewId = `${LATEST_GROUP_VIEW_PREFIX}${groupObj.provinceSlug}`;
      const details = createEl("details", "province-group");
      const containsActive =
        activeViewId === groupViewId || feeds.some((feed) => feed.slug === activeViewId);
      if (query || containsActive || groups.size <= AUTO_OPEN_GROUP_LIMIT) {
        details.open = true;
      }

      const summary = createEl("summary");
      summary.appendChild(createEl("span", "", groupLabel));
      summary.appendChild(createEl("span", "", `${feeds.length}`));
      details.appendChild(summary);

      const listDiv = createEl("div", "province-list");
      if (activeRegionSlug && groupObj.provinceSlug) {
        const groupLatestBtn = createEl(
          "button",
          `feed-btn${activeViewId === groupViewId ? " is-active" : ""}`
        );
        groupLatestBtn.type = "button";
        groupLatestBtn.appendChild(createEl("span", "feed-btn-label", `Latest in ${groupLabel}`));
        groupLatestBtn.addEventListener("click", () => {
          activeProvinceSlug = groupObj.provinceSlug;
          syncRegionControls();
          selectView(groupViewId, HistoryMode.PUSH);
        });
        listDiv.appendChild(groupLatestBtn);
      }

      for (const feed of feeds) {
        const btn = createEl(
          "button",
          `feed-btn${activeViewId === feed.slug ? " is-active" : ""}`
        );
        btn.type = "button";
        btn.appendChild(createEl("span", "feed-btn-label", feed.title));
        const countText = feed.has_preview ? `${feed.item_count}` : "RSS";
        btn.appendChild(createEl("span", "feed-btn-count", countText));
        btn.addEventListener("click", () => {
          if (!activeRegionSlug && feed.region_slug) {
            activeRegionSlug = feed.region_slug;
          }
          if (feed.province_slug) {
            activeProvinceSlug = feed.province_slug;
          }
          syncRegionControls();
          selectView(feed.slug, HistoryMode.PUSH);
        });
        listDiv.appendChild(btn);
      }

      details.appendChild(listDiv);
      sidebarListEl.appendChild(details);
    }

    if (matching.length > MAX_SEARCH_RESULTS) {
      sidebarListEl.appendChild(
        createEl(
          "p",
          "sidebar-hint",
          `Showing first ${MAX_SEARCH_RESULTS} of ${matching.length} matches. Narrow your filter or select a region.`
        )
      );
    }
  }

  function renderItemsList(container, items, sourceDisplay) {
    const query = activeItemQuery.trim().toLowerCase();
    const filtered = items.filter((item) => {
      if (!query) {
        return true;
      }
      const haystack = `${item.title || ""} ${item.description || ""} ${item.feed_title || ""} ${item.region || ""}`.toLowerCase();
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
      heading.appendChild(createSafeLink(item.link, item.title, "", LinkTarget.NEW_TAB));
      card.appendChild(heading);

      const formattedDate = formatItalianDate(item.pub_date);
      const showPill = sourceDisplay === SourceDisplay.WITH_PILL;
      if (formattedDate || (showPill && item.feed_slug)) {
        const meta = createEl("div", "news-meta");
        if (formattedDate) {
          meta.appendChild(createEl("span", "", formattedDate));
        }
        if (showPill && item.feed_slug && item.feed_title) {
          const pillLabel =
            item.region && !activeRegionSlug
              ? `${item.feed_title} (${item.region})`
              : item.feed_title;
          const pill = createEl("button", "source-pill", pillLabel);
          pill.type = "button";
          pill.addEventListener("click", () => {
            if (item.region_slug) {
              activeRegionSlug = item.region_slug;
              syncRegionControls();
            }
            selectView(item.feed_slug, HistoryMode.PUSH);
          });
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

  function renderLatestView(latestData, regionMeta, groupMeta) {
    readerEl.textContent = "";

    let headingText = "Latest across Italy";
    if (groupMeta) {
      headingText = `Latest in ${groupMeta.label}`;
    } else if (regionMeta) {
      headingText = `Latest in ${regionMeta.name}`;
    }

    const header = createEl("div", "reader-header");
    const titleWrap = createEl("div", "reader-title-wrap");
    titleWrap.appendChild(createEl("h2", "", headingText));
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
        renderItemsList(body, latestData.items, SourceDisplay.WITH_PILL);
      }
    });
    toolbar.appendChild(itemSearch);
    readerEl.appendChild(toolbar);

    const itemsWrap = createEl("div");
    itemsWrap.id = "reader-items";
    renderItemsList(itemsWrap, latestData.items, SourceDisplay.WITH_PILL);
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
    if (feedMeta.region) {
      metaRow.appendChild(createEl("span", "", feedMeta.region));
    }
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
        }, CLIPBOARD_RESET_MS);
      } catch {
        window.prompt("Copy this RSS URL:", fullUrl);
      }
    });
    actions.appendChild(copyBtn);
    actions.appendChild(createSafeLink(feedMeta.rss_url, "Open RSS XML", "btn", LinkTarget.NEW_TAB));
    actions.appendChild(createSafeLink(feedMeta.url, "Visit Portal", "btn", LinkTarget.NEW_TAB));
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
        renderItemsList(body, items, SourceDisplay.NO_PILL);
      }
    });
    toolbar.appendChild(itemSearch);
    readerEl.appendChild(toolbar);

    const itemsWrap = createEl("div");
    itemsWrap.id = "reader-items";
    renderItemsList(itemsWrap, items, SourceDisplay.NO_PILL);
    readerEl.appendChild(itemsWrap);
  }

  async function selectView(viewId, historyMode) {
    activeViewId = viewId;
    activeItemQuery = "";
    updateBrowserUrl(viewId, activeRegionSlug, activeProvinceSlug, historyMode);
    renderSidebar();

    readerEl.textContent = "";
    readerEl.appendChild(createEl("p", "empty-state", "Loading news items..."));

    try {
      if (viewId === LATEST_VIEW_ID) {
        const regionMeta = findRegionMeta(activeRegionSlug);
        const latestUrl = regionMeta
          ? `${LATEST_REGION_PREFIX}${encodeURIComponent(regionMeta.slug)}${JSON_SUFFIX}`
          : LATEST_URL;
        const latestData = await fetchJsonCached(latestUrl);
        renderLatestView(latestData, regionMeta, null);
        return;
      }

      if (viewId.startsWith(LATEST_GROUP_VIEW_PREFIX)) {
        const groupSlug = viewId.slice(LATEST_GROUP_VIEW_PREFIX.length);
        const regionMeta = findRegionMeta(activeRegionSlug);
        const groupMeta = findGroupMeta(regionMeta, groupSlug);
        if (groupMeta && groupMeta.latest_url) {
          const groupData = await fetchJsonCached(groupMeta.latest_url);
          renderLatestView(groupData, regionMeta, groupMeta);
          return;
        }
      }

      const feedMeta = catalogData.feeds.find((feed) => feed.slug === viewId);
      if (!feedMeta) {
        const latestData = await fetchJsonCached(LATEST_URL);
        renderLatestView(latestData, null, null);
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
      const regionCount = Array.isArray(catalogData.regions) ? catalogData.regions.length : 1;
      const regionPart = regionCount > 1 ? ` across ${regionCount} regions` : "";
      summaryEl.textContent = `${total} feeds active${regionPart} (${previews} browsable inline) · Updated ${catalogData.generated_at_utc}`;

      const initialState = getInitialStateFromUrl();
      activeRegionSlug = initialState.regionSlug;
      activeProvinceSlug = initialState.provinceSlug;
      populateRegionSelect();
      syncRegionControls();

      if (regionFilterEl) {
        regionFilterEl.addEventListener("change", () => {
          activeRegionSlug = regionFilterEl.value;
          activeProvinceSlug = ALL_PROVINCES_ID;
          sidebarFilterEl.value = "";
          syncRegionControls();
          selectView(LATEST_VIEW_ID, HistoryMode.PUSH);
        });
      }

      if (provinceFilterEl) {
        provinceFilterEl.addEventListener("change", () => {
          activeProvinceSlug = provinceFilterEl.value;
          sidebarFilterEl.value = "";
          syncRegionControls();
          const targetView = activeProvinceSlug
            ? `${LATEST_GROUP_VIEW_PREFIX}${activeProvinceSlug}`
            : LATEST_VIEW_ID;
          selectView(targetView, HistoryMode.PUSH);
        });
      }

      sidebarFilterEl.addEventListener("input", renderSidebar);
      window.addEventListener("popstate", () => {
        const popped = getInitialStateFromUrl();
        activeRegionSlug = popped.regionSlug;
        activeProvinceSlug = popped.provinceSlug;
        syncRegionControls();
        selectView(popped.viewId, HistoryMode.REPLACE);
      });

      await selectView(initialState.viewId, HistoryMode.REPLACE);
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
