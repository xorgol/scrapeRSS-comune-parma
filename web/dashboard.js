(() => {
  "use strict";

  const DASHBOARD_URL = "./viewer-data/dashboard.json";
  const VIEWER_INDEX_URL = "./index.html";
  const PAGE_SIZE = 250;
  const SECONDS_PER_HOUR = 3600;
  const HOURS_PER_DAY = 24;
  const COVERAGE_HIGH_PCT = 80;
  const COVERAGE_MED_PCT = 40;

  const TabMode = Object.freeze({
    PROVINCES: "provinces",
    PLATFORMS: "platforms",
    FEEDS: "feeds",
  });
  const SortDirection = Object.freeze({
    ASC: "asc",
    DESC: "desc",
  });
  const LinkTarget = Object.freeze({
    NEW_TAB: "new_tab",
    SAME_TAB: "same_tab",
  });

  const FREQUENCY_LABELS = Object.freeze({
    daily: "Daily",
    few_times_week: "Few× / week",
    weekly: "Weekly",
    monthly: "Monthly",
    rare: "Rare (>40d)",
    unknown: "Unknown",
  });
  const STATUS_LABELS = Object.freeze({
    ok: "OK",
    no_preview: "No preview",
    failed: "Failed",
  });

  const UNIDENTIFIED_CMS = "Unidentified";
  const MODE_LABELS = Object.freeze({
    native_rss: "native RSS",
    bootstrap_html: "HTML",
    opencity_api: "OpenCity API",
    myportal_api: "MyPortal API",
    wp_api: "WP API",
    plone_api: "Plone API",
    halley_albo: "Halley albo",
    albo_html: "albo HTML",
  });

  const summaryEl = document.getElementById("dash-summary");
  const rootEl = document.getElementById("dashboard-root");

  let dashData = null;
  let activeTab = TabMode.PROVINCES;
  let selectedRegion = "";
  let selectedProvince = "";
  let selectedKind = "";
  let selectedStatus = "";
  let selectedFreq = "";
  let selectedCms = "";
  let searchQuery = "";
  let provSortKey = "coverage_pct";
  let provSortDir = SortDirection.DESC;
  let cmsSortKey = "feed_count";
  let cmsSortDir = SortDirection.DESC;
  let feedSortKey = "last_updated";
  let feedSortDir = SortDirection.DESC;
  let visibleFeedLimit = PAGE_SIZE;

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

  function createLink(href, text, className, linkTarget) {
    const anchor = createEl("a", className, text);
    anchor.href = href;
    if (linkTarget === LinkTarget.NEW_TAB) {
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
    }
    return anchor;
  }

  function formatRelativeAge(isoString) {
    if (!isoString) {
      return "—";
    }
    const parsed = new Date(isoString);
    if (Number.isNaN(parsed.getTime())) {
      return "—";
    }
    const diffHours = Math.max(0, Math.floor((Date.now() - parsed.getTime()) / (SECONDS_PER_HOUR * 1000)));
    if (diffHours < HOURS_PER_DAY) {
      return `${diffHours}h ago`;
    }
    const diffDays = Math.floor(diffHours / HOURS_PER_DAY);
    return `${diffDays}d ago`;
  }

  function formatDateShort(isoString) {
    if (!isoString) {
      return "Undated";
    }
    const parsed = new Date(isoString);
    if (Number.isNaN(parsed.getTime())) {
      return "Undated";
    }
    return new Intl.DateTimeFormat("it-IT", { dateStyle: "medium" }).format(parsed);
  }

  function buildKpiCard(label, mainValue, subLines) {
    const card = createEl("section", "dash-card");
    card.appendChild(createEl("div", "dash-card-label", label));
    card.appendChild(createEl("div", "dash-card-value", mainValue));
    for (const line of subLines) {
      card.appendChild(createEl("div", "dash-card-sub", line));
    }
    return card;
  }

  function renderSummaryCards(summary) {
    const grid = createEl("div", "dash-kpi-grid");
    const pct = summary.official_comuni_total > 0
      ? ((summary.configured_comuni_total * 100) / summary.official_comuni_total).toFixed(1)
      : "0.0";

    grid.appendChild(
      buildKpiCard(
        "Official Comuni Covered",
        `${summary.configured_comuni_total.toLocaleString()} / ${summary.official_comuni_total.toLocaleString()}`,
        [
          `${pct}% of IndicePA municipalities`,
          `Across ${dashData.provinces.length} provinces`,
        ]
      )
    );

    grid.appendChild(
      buildKpiCard(
        "Native vs Generated Feeds",
        `${summary.configured_total.toLocaleString()} total`,
        [
          `Native RSS: ${summary.native_total.toLocaleString()}`,
          `Generated: ${summary.generated_total.toLocaleString()}`,
        ]
      )
    );

    grid.appendChild(
      buildKpiCard(
        "Feed Build Status",
        `${summary.ok_total.toLocaleString()} OK`,
        [
          `No preview (native): ${summary.no_preview_total.toLocaleString()} · Failed: ${summary.failed_total.toLocaleString()}`,
          `Rebuild cadence: ${summary.cron_schedule}`,
        ]
      )
    );

    const platforms = dashData.platforms || [];
    const namedPlatforms = platforms.filter((p) => p.cms !== UNIDENTIFIED_CMS);
    const topPlatforms = namedPlatforms.slice(0, 3).map((p) => `${p.cms} ${p.feed_count.toLocaleString()}`);
    grid.appendChild(
      buildKpiCard(
        "Platforms (CMS)",
        `${namedPlatforms.length} identified`,
        [
          `${(summary.cms_identified_total || 0).toLocaleString()} of ${summary.configured_total.toLocaleString()} feeds attributed`,
          `Top: ${topPlatforms.join(" · ")}`,
        ]
      )
    );

    const fresh = summary.freshness_counts || {};
    grid.appendChild(
      buildKpiCard(
        "Latest Post Freshness",
        `${(fresh.last_24h || 0).toLocaleString()} in 24h`,
        [
          `7d: ${(fresh.last_7d || 0).toLocaleString()} · 30d: ${(fresh.last_30d || 0).toLocaleString()}`,
          `Older: ${(fresh.older || 0).toLocaleString()} · Undated: ${(fresh.undated || 0).toLocaleString()}`,
        ]
      )
    );

    const freq = summary.frequency_counts || {};
    grid.appendChild(
      buildKpiCard(
        "Posting Frequency",
        `${((freq.daily || 0) + (freq.few_times_week || 0)).toLocaleString()} active/wk`,
        [
          `Daily: ${freq.daily || 0} · Few×/wk: ${freq.few_times_week || 0} · Weekly: ${freq.weekly || 0}`,
          `Monthly: ${freq.monthly || 0} · Rare: ${freq.rare || 0} · Unknown: ${freq.unknown || 0}`,
        ]
      )
    );

    return grid;
  }

  function renderTabs() {
    const bar = createEl("div", "dash-tabs");
    const provBtn = createEl(
      "button",
      `btn${activeTab === TabMode.PROVINCES ? " btn-primary" : ""}`,
      `By Province (${dashData.provinces.length})`
    );
    provBtn.type = "button";
    provBtn.addEventListener("click", () => {
      activeTab = TabMode.PROVINCES;
      renderDashboard();
    });

    const feedBtn = createEl(
      "button",
      `btn${activeTab === TabMode.FEEDS ? " btn-primary" : ""}`,
      `All Feeds (${dashData.feeds.length.toLocaleString()})`
    );
    feedBtn.type = "button";
    feedBtn.addEventListener("click", () => {
      activeTab = TabMode.FEEDS;
      visibleFeedLimit = PAGE_SIZE;
      renderDashboard();
    });

    const platforms = dashData.platforms || [];
    const cmsBtn = createEl(
      "button",
      `btn${activeTab === TabMode.PLATFORMS ? " btn-primary" : ""}`,
      `By Platform (${platforms.length})`
    );
    cmsBtn.type = "button";
    cmsBtn.addEventListener("click", () => {
      activeTab = TabMode.PLATFORMS;
      renderDashboard();
    });

    bar.appendChild(provBtn);
    bar.appendChild(cmsBtn);
    bar.appendChild(feedBtn);
    return bar;
  }

  function populateSelectOptions(selectEl, items, defaultLabel, currentValue) {
    selectEl.textContent = "";
    const def = createEl("option", "", defaultLabel);
    def.value = "";
    selectEl.appendChild(def);
    for (const item of items) {
      const opt = createEl("option", "", item.label);
      opt.value = item.value;
      selectEl.appendChild(opt);
    }
    selectEl.value = currentValue;
  }

  function renderFilters() {
    const bar = createEl("div", "dash-filters");

    if (activeTab === TabMode.PLATFORMS) {
      const cmsSearch = createEl("input", "search-input dash-filter-search");
      cmsSearch.type = "search";
      cmsSearch.placeholder = "Search platform or region...";
      cmsSearch.value = searchQuery;
      cmsSearch.addEventListener("input", () => {
        searchQuery = cmsSearch.value;
        renderTableOnly();
      });
      bar.appendChild(cmsSearch);
      return bar;
    }

    const regions = Array.from(new Set(dashData.provinces.map((p) => p.region))).sort();
    const regionSelect = createEl("select", "region-select dash-filter-select");
    regionSelect.setAttribute("aria-label", "Filter by region");
    populateSelectOptions(
      regionSelect,
      regions.map((r) => ({ value: r, label: r })),
      "All regions",
      selectedRegion
    );
    regionSelect.addEventListener("change", () => {
      selectedRegion = regionSelect.value;
      selectedProvince = "";
      visibleFeedLimit = PAGE_SIZE;
      renderDashboard();
    });
    bar.appendChild(regionSelect);

    if (activeTab === TabMode.FEEDS) {
      const provCandidates = dashData.provinces
        .filter((p) => !selectedRegion || p.region === selectedRegion)
        .map((p) => ({ value: p.province, label: p.province_label }));
      const provSelect = createEl("select", "region-select dash-filter-select");
      provSelect.setAttribute("aria-label", "Filter by province");
      populateSelectOptions(provSelect, provCandidates, "All provinces", selectedProvince);
      provSelect.addEventListener("change", () => {
        selectedProvince = provSelect.value;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      bar.appendChild(provSelect);

      const kindSelect = createEl("select", "region-select dash-filter-select");
      kindSelect.setAttribute("aria-label", "Filter by feed kind");
      populateSelectOptions(
        kindSelect,
        [
          { value: "native", label: "Native RSS" },
          { value: "generated", label: "Generated RSS" },
        ],
        "All kinds",
        selectedKind
      );
      kindSelect.addEventListener("change", () => {
        selectedKind = kindSelect.value;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      bar.appendChild(kindSelect);

      const statusSelect = createEl("select", "region-select dash-filter-select");
      statusSelect.setAttribute("aria-label", "Filter by status");
      populateSelectOptions(
        statusSelect,
        [
          { value: "ok", label: "OK" },
          { value: "no_preview", label: "No preview" },
          { value: "failed", label: "Failed" },
        ],
        "All statuses",
        selectedStatus
      );
      statusSelect.addEventListener("change", () => {
        selectedStatus = statusSelect.value;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      bar.appendChild(statusSelect);

      const freqSelect = createEl("select", "region-select dash-filter-select");
      freqSelect.setAttribute("aria-label", "Filter by posting frequency");
      populateSelectOptions(
        freqSelect,
        Object.entries(FREQUENCY_LABELS).map(([k, v]) => ({ value: k, label: v })),
        "All frequencies",
        selectedFreq
      );
      freqSelect.addEventListener("change", () => {
        selectedFreq = freqSelect.value;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      bar.appendChild(freqSelect);

      const cmsSelect = createEl("select", "region-select dash-filter-select");
      cmsSelect.setAttribute("aria-label", "Filter by platform");
      populateSelectOptions(
        cmsSelect,
        (dashData.platforms || []).map((p) => ({ value: p.cms, label: `${p.cms} (${p.feed_count})` })),
        "All platforms",
        selectedCms
      );
      cmsSelect.addEventListener("change", () => {
        selectedCms = cmsSelect.value;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      bar.appendChild(cmsSelect);
    }

    const searchInput = createEl("input", "search-input dash-filter-search");
    searchInput.type = "search";
    searchInput.placeholder =
      activeTab === TabMode.PROVINCES
        ? "Search province or region..."
        : "Search feed, municipality, mode, or platform...";
    searchInput.value = searchQuery;
    searchInput.addEventListener("input", () => {
      searchQuery = searchInput.value;
      visibleFeedLimit = PAGE_SIZE;
      renderTableOnly();
    });
    bar.appendChild(searchInput);

    return bar;
  }

  function sortRows(rows, key, dir) {
    const mult = dir === SortDirection.ASC ? 1 : -1;
    return [...rows].sort((a, b) => {
      const va = a[key];
      const vb = b[key];
      if (va === null || va === undefined) {
        return 1;
      }
      if (vb === null || vb === undefined) {
        return -1;
      }
      if (typeof va === "number" && typeof vb === "number") {
        return (va - vb) * mult;
      }
      return String(va).localeCompare(String(vb), "it") * mult;
    });
  }

  function createSortableHeader(label, key, activeKey, activeDir, onSort) {
    const th = createEl("th");
    const arrow = activeKey === key ? (activeDir === SortDirection.ASC ? " ▲" : " ▼") : "";
    const btn = createEl("button", "dash-sort-btn", `${label}${arrow}`);
    btn.type = "button";
    btn.addEventListener("click", () => onSort(key));
    th.appendChild(btn);
    return th;
  }

  function renderProvincesTable() {
    const q = searchQuery.trim().toLowerCase();
    const filtered = dashData.provinces.filter((p) => {
      if (selectedRegion && p.region !== selectedRegion) {
        return false;
      }
      if (!q) {
        return true;
      }
      return `${p.province} ${p.province_label} ${p.region}`.toLowerCase().includes(q);
    });

    const sorted = sortRows(filtered, provSortKey, provSortDir);
    const wrap = createEl("div", "dash-table-wrap");
    const table = createEl("table", "dash-table");
    const thead = createEl("thead");
    const headRow = createEl("tr");

    const toggleProvSort = (key) => {
      if (provSortKey === key) {
        provSortDir = provSortDir === SortDirection.ASC ? SortDirection.DESC : SortDirection.ASC;
      } else {
        provSortKey = key;
        provSortDir = typeof sorted[0]?.[key] === "number" ? SortDirection.DESC : SortDirection.ASC;
      }
      renderTableOnly();
    };

    headRow.appendChild(createSortableHeader("Province", "province_label", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Region", "region", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Official", "official_comuni", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Covered", "configured_comuni", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Coverage %", "coverage_pct", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Native", "native_count", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Generated", "generated_count", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("OK", "ok_count", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("No prev / Fail", "failed_count", provSortKey, provSortDir, toggleProvSort));
    headRow.appendChild(createSortableHeader("Latest Post", "latest_post_at", provSortKey, provSortDir, toggleProvSort));
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = createEl("tbody");
    for (const row of sorted) {
      const tr = createEl("tr");

      const provTd = createEl("td");
      const provBtn = createEl("button", "dash-link-btn", row.province_label);
      provBtn.type = "button";
      provBtn.addEventListener("click", () => {
        selectedRegion = row.region;
        selectedProvince = row.province;
        activeTab = TabMode.FEEDS;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      provTd.appendChild(provBtn);
      tr.appendChild(provTd);

      tr.appendChild(createEl("td", "", row.region));
      tr.appendChild(createEl("td", "num", row.official_comuni));
      tr.appendChild(createEl("td", "num", row.configured_comuni));

      const pctTd = createEl("td", "pct-cell");
      const barWrap = createEl("div", "pct-bar-wrap");
      const bar = createEl("div", "pct-bar");
      const pct = Math.min(100, row.coverage_pct);
      bar.style.width = `${pct}%`;
      if (pct >= COVERAGE_HIGH_PCT) {
        bar.classList.add("pct-high");
      } else if (pct >= COVERAGE_MED_PCT) {
        bar.classList.add("pct-med");
      } else {
        bar.classList.add("pct-low");
      }
      barWrap.appendChild(bar);
      pctTd.appendChild(barWrap);
      pctTd.appendChild(createEl("span", "pct-text", `${row.coverage_pct.toFixed(1)}%`));
      tr.appendChild(pctTd);

      tr.appendChild(createEl("td", "num", row.native_count));
      tr.appendChild(createEl("td", "num", row.generated_count));
      tr.appendChild(createEl("td", "num", row.ok_count));
      tr.appendChild(createEl("td", "num", `${row.no_preview_count} / ${row.failed_count}`));
      tr.appendChild(
        createEl(
          "td",
          "nowrap",
          row.latest_post_at ? `${formatDateShort(row.latest_post_at)} (${formatRelativeAge(row.latest_post_at)})` : "—"
        )
      );
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    return wrap;
  }

  function renderPlatformsTable() {
    const q = searchQuery.trim().toLowerCase();
    const filtered = (dashData.platforms || []).filter((p) => {
      if (!q) {
        return true;
      }
      return `${p.cms} ${p.top_regions.join(" ")}`.toLowerCase().includes(q);
    });
    const sorted = sortRows(filtered, cmsSortKey, cmsSortDir);

    const container = createEl("div");
    container.appendChild(
      createEl(
        "p",
        "dash-count-note",
        "Platform is inferred from the feed URL pattern and the hosting network, so treat it as a best guess. " +
          "\"Unidentified\" means no rule matched."
      )
    );

    const wrap = createEl("div", "dash-table-wrap");
    const table = createEl("table", "dash-table");
    const thead = createEl("thead");
    const headRow = createEl("tr");

    const toggleCmsSort = (key) => {
      if (cmsSortKey === key) {
        cmsSortDir = cmsSortDir === SortDirection.ASC ? SortDirection.DESC : SortDirection.ASC;
      } else {
        cmsSortKey = key;
        cmsSortDir = typeof sorted[0]?.[key] === "number" ? SortDirection.DESC : SortDirection.ASC;
      }
      renderTableOnly();
    };

    headRow.appendChild(createSortableHeader("Platform", "cms", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("Feeds", "feed_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("Share", "share_pct", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("Native", "native_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("Generated", "generated_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("OK", "ok_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("No prev / Fail", "failed_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createEl("th", "dash-plain-th", "How fetched"));
    headRow.appendChild(createSortableHeader("Main regions", "region_count", cmsSortKey, cmsSortDir, toggleCmsSort));
    headRow.appendChild(createSortableHeader("Latest Post", "latest_post_at", cmsSortKey, cmsSortDir, toggleCmsSort));
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = createEl("tbody");
    for (const row of sorted) {
      const tr = createEl("tr");

      const nameTd = createEl("td");
      const nameBtn = createEl("button", "dash-link-btn", row.cms);
      nameBtn.type = "button";
      nameBtn.title = "Show this platform's feeds";
      nameBtn.addEventListener("click", () => {
        selectedCms = row.cms;
        selectedRegion = "";
        selectedProvince = "";
        searchQuery = "";
        activeTab = TabMode.FEEDS;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      nameTd.appendChild(nameBtn);
      tr.appendChild(nameTd);

      tr.appendChild(createEl("td", "num", row.feed_count.toLocaleString()));

      const shareTd = createEl("td", "pct-cell");
      const barWrap = createEl("div", "pct-bar-wrap");
      const bar = createEl("div", "pct-bar pct-share");
      const maxShare = Math.max(...(dashData.platforms || []).map((p) => p.share_pct), 1);
      bar.style.width = `${(row.share_pct * 100) / maxShare}%`;
      barWrap.appendChild(bar);
      shareTd.appendChild(barWrap);
      shareTd.appendChild(createEl("span", "pct-text", `${row.share_pct.toFixed(1)}%`));
      tr.appendChild(shareTd);

      tr.appendChild(createEl("td", "num", row.native_count.toLocaleString()));
      tr.appendChild(createEl("td", "num", row.generated_count.toLocaleString()));
      tr.appendChild(createEl("td", "num", row.ok_count.toLocaleString()));
      tr.appendChild(createEl("td", "num", `${row.no_preview_count} / ${row.failed_count}`));
      tr.appendChild(
        createEl(
          "td",
          "",
          Object.entries(row.modes)
            .map(([mode, count]) => `${MODE_LABELS[mode] || mode} ${count}`)
            .join(" · ")
        )
      );
      const regionsLabel = row.top_regions.join(", ");
      const extraRegions = row.region_count - row.top_regions.length;
      tr.appendChild(createEl("td", "", extraRegions > 0 ? `${regionsLabel} +${extraRegions}` : regionsLabel));
      tr.appendChild(
        createEl(
          "td",
          "nowrap",
          row.latest_post_at ? `${formatDateShort(row.latest_post_at)} (${formatRelativeAge(row.latest_post_at)})` : "—"
        )
      );
      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    container.appendChild(wrap);
    return container;
  }

  function renderFeedsTable() {
    const q = searchQuery.trim().toLowerCase();
    const filtered = dashData.feeds.filter((f) => {
      if (selectedRegion && f.region !== selectedRegion) {
        return false;
      }
      if (selectedProvince && f.province !== selectedProvince) {
        return false;
      }
      if (selectedKind && f.kind !== selectedKind) {
        return false;
      }
      if (selectedStatus && f.status !== selectedStatus) {
        return false;
      }
      if (selectedFreq && f.frequency !== selectedFreq) {
        return false;
      }
      if (selectedCms && f.cms !== selectedCms) {
        return false;
      }
      if (!q) {
        return true;
      }
      return `${f.title} ${f.slug} ${f.region} ${f.province_label} ${f.mode} ${f.cms || ""}`.toLowerCase().includes(q);
    });

    const sorted = sortRows(filtered, feedSortKey, feedSortDir);
    const visible = sorted.slice(0, visibleFeedLimit);

    const container = createEl("div");
    const countNote = createEl(
      "p",
      "dash-count-note",
      `Showing ${visible.length.toLocaleString()} of ${filtered.length.toLocaleString()} matching feeds`
    );
    container.appendChild(countNote);

    const wrap = createEl("div", "dash-table-wrap");
    const table = createEl("table", "dash-table");
    const thead = createEl("thead");
    const headRow = createEl("tr");

    const toggleFeedSort = (key) => {
      if (feedSortKey === key) {
        feedSortDir = feedSortDir === SortDirection.ASC ? SortDirection.DESC : SortDirection.ASC;
      } else {
        feedSortKey = key;
        feedSortDir = key === "item_count" || key === "last_updated" ? SortDirection.DESC : SortDirection.ASC;
      }
      renderTableOnly();
    };

    headRow.appendChild(createSortableHeader("Feed", "title", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Region / Province", "province_label", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Kind / Mode", "mode", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Platform", "cms", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Status", "status", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Items", "item_count", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Last Updated", "last_updated", feedSortKey, feedSortDir, toggleFeedSort));
    headRow.appendChild(createSortableHeader("Frequency", "avg_interval_days", feedSortKey, feedSortDir, toggleFeedSort));
    thead.appendChild(headRow);
    table.appendChild(thead);

    const tbody = createEl("tbody");
    for (const f of visible) {
      const tr = createEl("tr");

      const titleTd = createEl("td");
      titleTd.appendChild(
        createLink(`${VIEWER_INDEX_URL}?feed=${encodeURIComponent(f.slug)}`, f.title, "", LinkTarget.SAME_TAB)
      );
      tr.appendChild(titleTd);

      tr.appendChild(createEl("td", "", `${f.region} · ${f.province_label}`));

      const modeTd = createEl("td");
      const kindBadge = createEl(
        "span",
        `badge ${f.kind === "native" ? "badge-native" : "badge-generated"}`,
        f.kind === "native" ? "Native" : "Generated"
      );
      modeTd.appendChild(kindBadge);
      modeTd.appendChild(createEl("span", "dash-mode-text", ` ${f.mode}`));
      tr.appendChild(modeTd);

      const cmsTd = createEl("td");
      const cmsBtn = createEl("button", "dash-link-btn", f.cms || UNIDENTIFIED_CMS);
      cmsBtn.type = "button";
      cmsBtn.title = "Show only feeds on this platform";
      cmsBtn.addEventListener("click", () => {
        selectedCms = f.cms || UNIDENTIFIED_CMS;
        visibleFeedLimit = PAGE_SIZE;
        renderDashboard();
      });
      cmsTd.appendChild(cmsBtn);
      tr.appendChild(cmsTd);

      const statusTd = createEl("td");
      statusTd.appendChild(
        createEl("span", `badge status-${f.status}`, STATUS_LABELS[f.status] || f.status)
      );
      tr.appendChild(statusTd);

      tr.appendChild(createEl("td", "num", f.item_count));
      tr.appendChild(
        createEl(
          "td",
          "nowrap",
          f.last_updated ? `${formatDateShort(f.last_updated)} (${formatRelativeAge(f.last_updated)})` : "Undated"
        )
      );

      const freqLabel = FREQUENCY_LABELS[f.frequency] || f.frequency;
      const intervalNote = f.avg_interval_days !== null ? ` (~${f.avg_interval_days}d)` : "";
      tr.appendChild(createEl("td", "nowrap", `${freqLabel}${intervalNote}`));

      tbody.appendChild(tr);
    }

    table.appendChild(tbody);
    wrap.appendChild(table);
    container.appendChild(wrap);

    if (sorted.length > visible.length) {
      const moreBtn = createEl(
        "button",
        "btn dash-more-btn",
        `Load ${Math.min(PAGE_SIZE, sorted.length - visible.length)} more feeds`
      );
      moreBtn.type = "button";
      moreBtn.addEventListener("click", () => {
        visibleFeedLimit += PAGE_SIZE;
        renderTableOnly();
      });
      container.appendChild(moreBtn);
    }

    return container;
  }

  function renderTableOnly() {
    const slot = document.getElementById("dash-table-slot");
    if (!slot) {
      return;
    }
    slot.textContent = "";
    if (activeTab === TabMode.PROVINCES) {
      slot.appendChild(renderProvincesTable());
    } else if (activeTab === TabMode.PLATFORMS) {
      slot.appendChild(renderPlatformsTable());
    } else {
      slot.appendChild(renderFeedsTable());
    }
  }

  function renderDashboard() {
    if (!dashData) {
      return;
    }
    rootEl.textContent = "";
    rootEl.appendChild(renderSummaryCards(dashData.summary));
    rootEl.appendChild(renderTabs());
    rootEl.appendChild(renderFilters());

    const tableSlot = createEl("div");
    tableSlot.id = "dash-table-slot";
    rootEl.appendChild(tableSlot);
    renderTableOnly();
  }

  async function init() {
    try {
      const resp = await fetch(DASHBOARD_URL);
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} loading dashboard.json`);
      }
      dashData = await resp.json();
      const s = dashData.summary;
      summaryEl.textContent =
        `${s.configured_comuni_total.toLocaleString()} / ${s.official_comuni_total.toLocaleString()} IndicePA comuni covered · ` +
        `${s.native_total.toLocaleString()} native + ${s.generated_total.toLocaleString()} generated · Updated ${dashData.generated_at_utc}`;
      renderDashboard();
    } catch (err) {
      summaryEl.textContent = "Failed to load dashboard metrics.";
      rootEl.textContent = "";
      rootEl.appendChild(createEl("div", "notice", `Unable to load dashboard (${err.message}).`));
    }
  }

  init();
})();
