(() => {
  const TAIWAN_BOUNDS = [
    [21.75, 119.25],
    [25.45, 122.15],
  ];

  const CATEGORY_COLORS = {
    地方: "#0f766e",
    政治: "#2b59a2",
    社會: "#c8422f",
    財經: "#1a7a58",
    生活: "#b36b00",
    科技: "#4744c9",
    國際: "#6b4c9a",
    運動: "#0284c7",
    娛樂: "#be185d",
    焦點: "#475569",
  };

  const BASIS_LABELS = {
    title: "依標題定位",
    dateline: "依發稿地定位",
    summary: "依摘要定位",
  };

  const TILE_LAYERS = {
    topo: {
      urls: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"],
      attribution: "Tiles &copy; Esri — Esri, HERE, Garmin, Intermap, USGS",
      maxZoom: 18,
    },
    gray: {
      urls: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
      ],
      attribution: "Tiles &copy; Esri — Esri, DeLorme, NAVTEQ",
      maxZoom: 16,
    },
    nlsc: {
      urls: ["https://wmts.nlsc.gov.tw/wmts/EMAP01/default/GoogleMapsCompatible/{z}/{y}/{x}"],
      attribution:
        '底圖：<a href="https://maps.nlsc.gov.tw/" target="_blank" rel="noopener noreferrer">內政部國土測繪中心 NLSC</a>',
      maxZoom: 18,
      fallback: "topo",
    },
  };

  const SPEED_STEPS = [
    { label: "1x", ms: 700 },
    { label: "2x", ms: 350 },
    { label: "0.5x", ms: 1200 },
  ];

  const state = {
    recentEvents: [],
    currentEvents: [],
    filteredBase: [],
    filteredEvents: [],
    eventById: new Map(),
    archiveDates: [],
    archiveCache: new Map(),
    dateKey: "RECENT",
    category: "ALL",
    county: "ALL",
    scope: "all", // "all" | "mapped" | "national"
    search: "",
    sortNewestFirst: true,
    buckets: [],
    bucketIndex: null, // null = 全時段
    activeId: null,
    isPlaying: false,
    speedIdx: 0,
    playTimer: null,
    toastTimer: null,
    searchTimer: null,
    lastVisibleCount: -1,
  };

  // DOM refs
  const metaSubtitle = document.getElementById("meta-subtitle");
  const feedStatusBtn = document.getElementById("feed-status-btn");
  const feedStatusLabel = document.getElementById("feed-status-label");
  const feedStatusPopover = document.getElementById("feed-status-popover");
  const feedStatusSummary = document.getElementById("feed-status-summary");
  const feedStatusList = document.getElementById("feed-status-list");
  const searchInput = document.getElementById("search-input");
  const dateSelect = document.getElementById("date-select");
  const resetViewBtn = document.getElementById("reset-view-btn");
  const categoryPills = document.getElementById("category-pills");
  const regionSelect = document.getElementById("region-select");
  const visibleCount = document.getElementById("visible-count");
  const mapPinnedCount = document.getElementById("map-pinned-count");
  const mapNationalCount = document.getElementById("map-national-count");
  const mapToast = document.getElementById("map-toast");
  const scopeTabs = document.getElementById("scope-tabs");
  const scopeSlider = document.getElementById("scope-slider");
  const tabCountAll = document.getElementById("tab-count-all");
  const tabCountMapped = document.getElementById("tab-count-mapped");
  const tabCountNational = document.getElementById("tab-count-national");
  const timelineList = document.getElementById("timeline-list");
  const sortOrderBtn = document.getElementById("sort-order-btn");
  const playBtn = document.getElementById("play-btn");
  const playIcon = document.getElementById("play-icon");
  const playLabel = document.getElementById("play-label");
  const speedBtn = document.getElementById("speed-btn");
  const allHoursBtn = document.getElementById("all-hours-btn");
  const timeSlider = document.getElementById("time-slider");
  const rangeProgress = document.getElementById("range-progress");
  const sliderTicks = document.getElementById("slider-ticks");
  const sparklineEl = document.getElementById("timeline-sparkline");
  const scrubberStatus = document.getElementById("scrubber-status");

  // Map setup
  const map = L.map("map", {
    zoomControl: true,
    minZoom: 6,
    maxZoom: 18,
    zoomSnap: 0.25,
  });

  function fitTaiwanView({ animate = false } = {}) {
    map.fitBounds(TAIWAN_BOUNDS, {
      paddingTopLeft: [28, 32],
      paddingBottomRight: [28, 92],
      animate,
      duration: 0.55,
    });
  }
  fitTaiwanView({ animate: false });

  let currentTileGroup = null;
  let activeStyleKey = "topo";
  function setTileStyle(styleKey) {
    const cfg = TILE_LAYERS[styleKey] || TILE_LAYERS.topo;
    activeStyleKey = styleKey;
    if (currentTileGroup) {
      map.removeLayer(currentTileGroup);
    }
    let errorCount = 0;
    const layers = cfg.urls.map((url, idx) => {
      const layer = L.tileLayer(url, {
        attribution: idx === 0 ? cfg.attribution : "",
        maxZoom: cfg.maxZoom || 18,
      });
      if (cfg.fallback) {
        layer.on("tileerror", () => {
          errorCount += 1;
          if (errorCount === 4 && activeStyleKey === styleKey) {
            document.querySelectorAll(".map-style-btn").forEach((b) => {
              b.classList.toggle("active", b.dataset.style === cfg.fallback);
            });
            setTileStyle(cfg.fallback);
            showMapToast("此瀏覽器無法載入 NLSC 圖磚，已自動切換為標準底圖");
          }
        });
      }
      return layer;
    });
    currentTileGroup = L.layerGroup(layers).addTo(map);
  }
  setTileStyle("topo");

  const clusterGroup = L.markerClusterGroup({
    maxClusterRadius: 44,
    spiderfyOnMaxZoom: true,
    showCoverageOnHover: false,
    zoomToBoundsOnClick: true,
    animate: true,
    animateAddingMarkers: true,
    iconCreateFunction(cluster) {
      const count = cluster.getChildCount();
      let size = 34;
      let tier = "cluster-sm";
      if (count >= 25) {
        size = 44;
        tier = "cluster-lg";
      } else if (count >= 10) {
        size = 38;
        tier = "cluster-md";
      }
      return L.divIcon({
        html: `<div class="news-cluster-badge ${tier}">${count}</div>`,
        className: "news-cluster",
        iconSize: [size, size],
      });
    },
  });
  map.addLayer(clusterGroup);

  const markerById = new Map();

  // Utilities
  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    const s = String(url || "").trim();
    return /^https?:\/\//i.test(s) ? s : "#";
  }

  function hasCoords(ev) {
    return typeof ev.lat === "number" && typeof ev.lng === "number" && Number.isFinite(ev.lat) && Number.isFinite(ev.lng);
  }

  function prepareEvents(rawList) {
    return (rawList || []).map((ev) => {
      const ts = Date.parse(ev.published_at) || 0;
      const county = ev.county || (hasCoords(ev) ? ev.region : "全國");
      return {
        ...ev,
        county,
        sources: Array.isArray(ev.sources) ? ev.sources : [],
        _ts: ts,
        _hay: `${ev.title || ""} ${ev.summary || ""} ${ev.region || ""} ${county} ${ev.source || ""} ${(ev.sources || []).join(" ")}`.toLowerCase(),
      };
    });
  }

  function formatTaipeiDateTime(ts, { includeDate = true } = {}) {
    const d = new Date(ts);
    const opts = {
      timeZone: "Asia/Taipei",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    };
    if (includeDate) {
      opts.month = "numeric";
      opts.day = "numeric";
    }
    return d.toLocaleString("zh-TW", opts);
  }

  function formatUpdatedTime(isoStr) {
    if (!isoStr) return "";
    const ts = Date.parse(isoStr);
    return Number.isFinite(ts) ? formatTaipeiDateTime(ts, { includeDate: true }) : "";
  }

  function showMapToast(msg) {
    mapToast.textContent = msg;
    mapToast.hidden = false;
    mapToast.style.animation = "none";
    void mapToast.offsetWidth;
    mapToast.style.animation = "";
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      mapToast.hidden = true;
    }, 2600);
  }

  // Feed health popover
  function renderFeedStatus(feedStatus) {
    if (!feedStatus || typeof feedStatus !== "object") {
      feedStatusBtn.hidden = true;
      return;
    }
    const entries = Object.entries(feedStatus);
    if (!entries.length) {
      feedStatusBtn.hidden = true;
      return;
    }
    const okCount = entries.filter(([, s]) => s && s.ok).length;
    const allOk = okCount === entries.length;
    feedStatusBtn.hidden = false;
    feedStatusBtn.classList.toggle("has-warn", !allOk);
    feedStatusLabel.textContent = `${okCount}/${entries.length} 來源正常`;
    feedStatusSummary.textContent = allOk ? "全數正常" : `${entries.length - okCount} 個異常`;

    feedStatusList.innerHTML = entries
      .map(([name, info]) => {
        const ok = info && info.ok;
        const badge = ok
          ? `<span class="status-popover-badge">${info.count} 則</span>`
          : `<span class="status-popover-badge err" title="${escapeHtml(info?.error || "")}">抓取失敗</span>`;
        const dotColor = ok ? "var(--ok)" : "var(--accent)";
        return `<li class="status-popover-item">
          <span class="status-popover-name"><i class="dot" style="background:${dotColor}"></i>${escapeHtml(name)}</span>
          ${badge}
        </li>`;
      })
      .join("");
  }

  // Regions dropdown (by county so it stays clean)
  function populateCounties(events) {
    const counts = new Map();
    events.forEach((ev) => {
      if (hasCoords(ev)) {
        counts.set(ev.county, (counts.get(ev.county) || 0) + 1);
      }
    });
    const sorted = [...counts.entries()].sort((a, b) => b[1] - a[1]);
    const prev = state.county;
    regionSelect.innerHTML = '<option value="ALL">所有縣市</option>';
    sorted.forEach(([county, count]) => {
      const opt = document.createElement("option");
      opt.value = county;
      opt.textContent = `${county} (${count})`;
      regionSelect.appendChild(opt);
    });
    state.county = counts.has(prev) ? prev : "ALL";
    regionSelect.value = state.county;
  }

  // Real chronological time buckets (fixes cross-day mixing bug!)
  function buildTimeBuckets(events) {
    const HOUR_MS = 3600 * 1000;
    const TAIPEI_OFFSET_MS = 8 * HOUR_MS;
    let startTs;
    let endTs;
    let stepHours = 1;
    const isSingleDay = state.dateKey !== "RECENT";

    if (isSingleDay) {
      startTs = Date.parse(`${state.dateKey}T00:00:00+08:00`);
      endTs = startTs + 24 * HOUR_MS;
      stepHours = 1;
    } else if (events.length) {
      let minTs = Infinity;
      let maxTs = -Infinity;
      events.forEach((ev) => {
        if (ev._ts > 0) {
          if (ev._ts < minTs) minTs = ev._ts;
          if (ev._ts > maxTs) maxTs = ev._ts;
        }
      });
      // Floor minTs and ceil maxTs to Taipei hour boundaries
      startTs = Math.floor((minTs + TAIPEI_OFFSET_MS) / HOUR_MS) * HOUR_MS - TAIPEI_OFFSET_MS;
      endTs = (Math.floor((maxTs + TAIPEI_OFFSET_MS) / HOUR_MS) + 1) * HOUR_MS - TAIPEI_OFFSET_MS;
      const totalHours = Math.max(1, Math.round((endTs - startTs) / HOUR_MS));
      stepHours = totalHours > 48 ? 2 : 1;
    } else {
      const now = Date.now();
      endTs = now;
      startTs = now - 24 * HOUR_MS;
    }

    const stepMs = stepHours * HOUR_MS;
    const buckets = [];
    for (let t = startTs; t < endTs; t += stepMs) {
      const bEnd = Math.min(t + stepMs - 1, endTs - 1);
      buckets.push({
        startTs: t,
        endTs: bEnd,
        label: isSingleDay
          ? `${state.dateKey.slice(5)} ${formatTaipeiDateTime(bEnd, { includeDate: false })}`
          : formatTaipeiDateTime(bEnd, { includeDate: true }),
        tickLabel: isSingleDay
          ? formatTaipeiDateTime(t, { includeDate: false })
          : formatTaipeiDateTime(t, { includeDate: true }),
        count: 0,
      });
    }

    events.forEach((ev) => {
      if (ev._ts < startTs || ev._ts >= endTs) return;
      const idx = Math.min(buckets.length - 1, Math.floor((ev._ts - startTs) / stepMs));
      if (idx >= 0) buckets[idx].count += 1;
    });

    state.buckets = buckets;
    const maxIdx = Math.max(0, buckets.length - 1);
    timeSlider.min = "0";
    timeSlider.max = String(maxIdx);
    timeSlider.value = String(maxIdx);
    renderSparkline();
    renderTicks();
  }

  function renderSparkline() {
    const buckets = state.buckets;
    if (!buckets.length) {
      sparklineEl.innerHTML = "";
      return;
    }
    const maxCount = Math.max(1, ...buckets.map((b) => b.count));
    sparklineEl.innerHTML = buckets
      .map((b, i) => {
        const pct = Math.max(12, Math.round((b.count / maxCount) * 100));
        return `<span class="spark-bar in-range" data-idx="${i}" style="height:${pct}%" title="${escapeHtml(b.label)}：${b.count} 則"></span>`;
      })
      .join("");
    updateSparklineHighlight();
  }

  function updateSparklineHighlight() {
    const activeIdx = state.bucketIndex;
    const bars = sparklineEl.children;
    for (let i = 0; i < bars.length; i += 1) {
      const inRange = activeIdx === null || i <= activeIdx;
      bars[i].classList.toggle("in-range", inRange);
      bars[i].classList.toggle("is-current", activeIdx !== null && i === activeIdx);
    }
    const maxIdx = Math.max(1, state.buckets.length - 1);
    const ratio = activeIdx === null ? 1 : activeIdx / maxIdx;
    rangeProgress.style.width = `${Math.round(ratio * 100)}%`;
  }

  function renderTicks() {
    const b = state.buckets;
    if (!b.length) {
      sliderTicks.innerHTML = "";
      return;
    }
    const indices = [0, Math.floor((b.length - 1) * 0.25), Math.floor((b.length - 1) * 0.5), Math.floor((b.length - 1) * 0.75), b.length - 1];
    const unique = [...new Set(indices)];
    sliderTicks.innerHTML = unique
      .map((idx, pos) => {
        const label = pos === unique.length - 1 ? b[idx].label : b[idx].tickLabel;
        return `<span>${escapeHtml(label)}</span>`;
      })
      .join("");
  }

  // Sliding scope tab indicator
  function updateScopeSlider() {
    const activeTab = scopeTabs.querySelector(".scope-tab.active");
    if (!activeTab) return;
    scopeSlider.style.width = `${activeTab.offsetWidth}px`;
    scopeSlider.style.transform = `translateX(${activeTab.offsetLeft - 3}px)`;
  }

  // Marker helpers
  function createPinIcon(ev, isActive, isFresh = false) {
    const color = CATEGORY_COLORS[ev.category] || CATEGORY_COLORS["焦點"];
    const size = isActive ? 22 : 16;
    const cls = `news-pin${isActive ? " active" : ""}${isFresh ? " fresh-arrival" : ""}`;
    return L.divIcon({
      className: "news-pin-wrap",
      html: `<div class="${cls}" style="background:${color}"></div>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  }

  function buildPopupHtml(ev) {
    const basis = BASIS_LABELS[ev.geo_basis] || "";
    const extraSources = ev.sources.length ? ` · +${ev.sources.length} 家報導` : "";
    const summaryBlock = ev.summary ? `<p class="popup-summary">${escapeHtml(ev.summary)}</p>` : "";
    return `
      <div class="popup-body">
        <div class="popup-meta">${escapeHtml(ev.date)} ${escapeHtml(ev.time)} · ${escapeHtml(ev.region)} · ${escapeHtml(ev.source)}${escapeHtml(extraSources)}</div>
        <h3 class="popup-title">${escapeHtml(ev.title)}</h3>
        ${summaryBlock}
        <div class="popup-footer">
          <span class="popup-basis">${escapeHtml(basis)}</span>
          <a class="popup-link" href="${escapeHtml(safeUrl(ev.link))}" target="_blank" rel="noopener noreferrer">閱讀原文 →</a>
        </div>
      </div>
    `;
  }

  // Diff-based map rendering (avoids clearLayers rebuild on every scrub)
  function renderMap({ animateFresh = false } = {}) {
    const targetEvents = state.filteredBase.filter(hasCoords);
    const targetMap = new Map(targetEvents.map((ev) => [ev.id, ev]));

    const toRemove = [];
    markerById.forEach((marker, id) => {
      if (!targetMap.has(id)) {
        toRemove.push(marker);
        markerById.delete(id);
      }
    });
    if (toRemove.length) {
      clusterGroup.removeLayers(toRemove);
    }

    const toAdd = [];
    targetMap.forEach((ev, id) => {
      if (markerById.has(id)) return;
      const isActive = id === state.activeId;
      const marker = L.marker([ev.lat, ev.lng], {
        icon: createPinIcon(ev, isActive, animateFresh),
        zIndexOffset: isActive ? 600 : 0,
      });
      marker.bindTooltip(`${ev.time} ${ev.region}｜${ev.title.slice(0, 26)}${ev.title.length > 26 ? "…" : ""}`, {
        direction: "top",
        offset: [0, -8],
      });
      marker.bindPopup(buildPopupHtml(ev), { maxWidth: 290 });
      marker.on("click", () => selectEvent(ev.id, { panMap: false, scrollList: true }));
      markerById.set(id, marker);
      toAdd.push(marker);
    });
    if (toAdd.length) {
      clusterGroup.addLayers(toAdd);
    }
  }

  // Timeline rendering
  function renderTimeline() {
    if (state.filteredEvents.length === 0) {
      timelineList.innerHTML =
        '<div class="empty-state">目前篩選條件下沒有符合的新聞事件。<br/>試著切換範圍分頁、放寬縣市或時間範圍。</div>';
      return;
    }

    const fragment = document.createDocumentFragment();
    const showDate = state.dateKey === "RECENT";

    state.filteredEvents.forEach((ev, idx) => {
      const isMapped = hasCoords(ev);
      const color = CATEGORY_COLORS[ev.category] || CATEGORY_COLORS["焦點"];
      const card = document.createElement("article");
      card.className = `timeline-card${ev.id === state.activeId ? " active" : ""}${isMapped ? "" : " is-national"}`;
      card.dataset.id = ev.id;
      card.style.setProperty("--card-accent", color);
      card.style.setProperty("--stagger", String(Math.min(idx, 12)));

      const timeText = showDate ? `${ev.date.slice(5)} ${ev.time}` : ev.time;
      const regionCls = ev.geo_precision === "district" ? "district" : isMapped ? "city" : "national";
      const regionText = isMapped ? ev.region : "全國焦點";
      const summaryHtml = ev.summary ? `<p class="card-summary">${escapeHtml(ev.summary)}</p>` : "";
      const multiTag = ev.sources.length
        ? `<span class="multi-source-tag" title="同事件報導：${escapeHtml(ev.sources.join("、"))}">+${ev.sources.length} 家</span>`
        : "";
      const redirectTag = ev.link_type === "google_redirect" ? '<span class="redirect-tag">轉址</span>' : "";

      card.innerHTML = `
        <div class="card-meta">
          <span class="card-time">${escapeHtml(timeText)}</span>
          <span class="card-cat cat-${escapeHtml(ev.category)}">${escapeHtml(ev.category)}</span>
          <span class="card-region ${regionCls}">${escapeHtml(regionText)}</span>
        </div>
        <h3 class="card-title">${escapeHtml(ev.title)}</h3>
        ${summaryHtml}
        <div class="card-footer">
          <span class="card-sources">
            <span>${escapeHtml(ev.source)}</span>
            ${multiTag}
            ${redirectTag}
          </span>
          <a class="card-link" href="${escapeHtml(safeUrl(ev.link))}" target="_blank" rel="noopener noreferrer">原文連結 ↗</a>
        </div>
      `;

      card.addEventListener("click", (e) => {
        if (e.target.closest("a")) return;
        selectEvent(ev.id, { panMap: true, scrollList: false });
      });

      fragment.appendChild(card);
    });

    timelineList.innerHTML = "";
    timelineList.appendChild(fragment);
  }

  // O(1) selection
  function selectEvent(id, { panMap = true, scrollList = true } = {}) {
    const prevId = state.activeId;
    state.activeId = id;

    if (prevId && prevId !== id) {
      const prevEv = state.eventById.get(prevId);
      const prevMarker = markerById.get(prevId);
      if (prevEv && prevMarker) {
        prevMarker.setIcon(createPinIcon(prevEv, false));
        prevMarker.setZIndexOffset(0);
      }
      const prevCard = timelineList.querySelector(`.timeline-card[data-id="${prevId}"]`);
      if (prevCard) prevCard.classList.remove("active");
    }

    const ev = state.eventById.get(id);
    if (!ev) return;

    const targetMarker = markerById.get(id);
    if (targetMarker && hasCoords(ev)) {
      targetMarker.setIcon(createPinIcon(ev, true));
      targetMarker.setZIndexOffset(600);
      if (panMap) {
        clusterGroup.zoomToShowLayer(targetMarker, () => {
          map.flyTo([ev.lat, ev.lng], Math.max(map.getZoom(), 11), { duration: 0.55 });
          targetMarker.openPopup();
        });
      } else {
        targetMarker.openPopup();
      }
    } else if (panMap && !hasCoords(ev)) {
      map.closePopup();
      showMapToast("此則為全國焦點新聞，無單一地理發生地點");
    }

    const card = timelineList.querySelector(`.timeline-card[data-id="${id}"]`);
    if (card) {
      card.classList.add("active");
      if (scrollList) {
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
  }

  function updateCountBadge(count) {
    visibleCount.textContent = `${count} 則事件`;
    if (state.lastVisibleCount !== -1 && state.lastVisibleCount !== count) {
      visibleCount.classList.remove("bump");
      void visibleCount.offsetWidth;
      visibleCount.classList.add("bump");
    }
    state.lastVisibleCount = count;
  }

  // Master filter pipeline
  function applyFilters({ animateFresh = false } = {}) {
    const q = state.search.trim().toLowerCase();
    const cutoffTs =
      state.bucketIndex !== null && state.buckets[state.bucketIndex]
        ? state.buckets[state.bucketIndex].endTs
        : null;

    const base = state.currentEvents.filter((ev) => {
      if (state.category !== "ALL" && ev.category !== state.category) return false;
      if (state.county !== "ALL" && ev.county !== state.county) return false;
      if (cutoffTs !== null && ev._ts > cutoffTs) return false;
      if (q && !ev._hay.includes(q)) return false;
      return true;
    });

    base.sort((a, b) => {
      const diff = a._ts - b._ts || a.id.localeCompare(b.id);
      return state.sortNewestFirst ? -diff : diff;
    });

    const mappedCount = base.reduce((acc, ev) => acc + (hasCoords(ev) ? 1 : 0), 0);
    const nationalCount = base.length - mappedCount;

    state.filteredBase = base;
    state.filteredEvents = base.filter((ev) => {
      if (state.scope === "mapped") return hasCoords(ev);
      if (state.scope === "national") return !hasCoords(ev);
      return true;
    });

    tabCountAll.textContent = String(base.length);
    tabCountMapped.textContent = String(mappedCount);
    tabCountNational.textContent = String(nationalCount);
    mapPinnedCount.textContent = String(mappedCount);
    mapNationalCount.textContent = String(nationalCount);
    updateCountBadge(state.filteredEvents.length);

    renderMap({ animateFresh });
    renderTimeline();
    requestAnimationFrame(updateScopeSlider);
  }

  // Time scrubber controls
  function setBucketIndex(idx, { animateFresh = false } = {}) {
    state.bucketIndex = idx;
    if (idx === null || !state.buckets.length) {
      allHoursBtn.classList.add("active");
      timeSlider.value = String(Math.max(0, state.buckets.length - 1));
      scrubberStatus.textContent = "顯示全部時段";
    } else {
      allHoursBtn.classList.remove("active");
      const clamped = Math.max(0, Math.min(idx, state.buckets.length - 1));
      state.bucketIndex = clamped;
      timeSlider.value = String(clamped);
      scrubberStatus.textContent = `截至 ${state.buckets[clamped].label}`;
    }
    updateSparklineHighlight();
    applyFilters({ animateFresh });
  }

  function stopPlayback() {
    state.isPlaying = false;
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    playBtn.classList.remove("playing");
    playIcon.textContent = "▶";
    playLabel.textContent = "播放時間軸";
  }

  function schedulePlaybackTick() {
    if (state.playTimer) clearInterval(state.playTimer);
    const interval = SPEED_STEPS[state.speedIdx].ms;
    state.playTimer = setInterval(() => {
      const next = (state.bucketIndex ?? -1) + 1;
      if (next >= state.buckets.length) {
        stopPlayback();
        return;
      }
      setBucketIndex(next, { animateFresh: true });
    }, interval);
  }

  function togglePlayback() {
    if (state.isPlaying) {
      stopPlayback();
      return;
    }
    if (!state.buckets.length) return;
    state.isPlaying = true;
    playBtn.classList.add("playing");
    playIcon.textContent = "⏸";
    playLabel.textContent = "暫停播放";

    const startIdx =
      state.bucketIndex === null || state.bucketIndex >= state.buckets.length - 1 ? 0 : state.bucketIndex;
    setBucketIndex(startIdx, { animateFresh: true });
    schedulePlaybackTick();
  }

  // Date scope loader (supports daily archives)
  async function loadDateScope(dateKey) {
    stopPlayback();
    state.dateKey = dateKey;
    state.activeId = null;
    map.closePopup();

    let events = [];
    if (dateKey === "RECENT") {
      events = state.recentEvents;
    } else if (state.archiveCache.has(dateKey)) {
      events = state.archiveCache.get(dateKey);
    } else {
      timelineList.innerHTML =
        '<div class="skeleton-stack"><div class="skeleton-card"></div><div class="skeleton-card"></div><div class="skeleton-card"></div></div>';
      try {
        const resp = await fetch(`data/archive/${dateKey}.json`, { cache: "no-store" });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        events = prepareEvents(data.events || []);
        state.archiveCache.set(dateKey, events);
      } catch {
        // Fallback to slicing from recentEvents
        events = state.recentEvents.filter((ev) => ev.date === dateKey);
      }
    }

    state.currentEvents = events;
    state.eventById = new Map(events.map((ev) => [ev.id, ev]));
    populateCounties(events);
    buildTimeBuckets(events);
    setBucketIndex(null);
  }

  function populateDateSelect(archiveDates, recentEvents) {
    const mapByDate = new Map();
    (archiveDates || []).forEach((item) => {
      if (item && item.date) mapByDate.set(item.date, item.count);
    });
    if (!mapByDate.size) {
      recentEvents.forEach((ev) => {
        if (ev.date) mapByDate.set(ev.date, (mapByDate.get(ev.date) || 0) + 1);
      });
    }

    const sortedDates = [...mapByDate.entries()].sort((a, b) => b[0].localeCompare(a[0]));
    dateSelect.innerHTML = `<option value="RECENT">近 72 小時 (${recentEvents.length})</option>`;
    sortedDates.forEach(([day, count]) => {
      const opt = document.createElement("option");
      opt.value = day;
      opt.textContent = `${day} (${count})`;
      dateSelect.appendChild(opt);
    });
  }

  // Event listeners
  searchInput.addEventListener("input", (e) => {
    clearTimeout(state.searchTimer);
    const val = e.target.value;
    state.searchTimer = setTimeout(() => {
      state.search = val;
      applyFilters();
    }, 110);
  });

  dateSelect.addEventListener("change", (e) => {
    loadDateScope(e.target.value);
    fitTaiwanView({ animate: true });
  });

  resetViewBtn.addEventListener("click", () => {
    fitTaiwanView({ animate: true });
  });

  document.querySelector(".map-toolbar").addEventListener("click", (e) => {
    const btn = e.target.closest(".map-style-btn");
    if (!btn) return;
    document.querySelectorAll(".map-style-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    setTileStyle(btn.dataset.style);
  });

  categoryPills.addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");
    if (!btn) return;
    categoryPills.querySelectorAll(".pill").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    state.category = btn.dataset.category;
    applyFilters();
  });

  regionSelect.addEventListener("change", (e) => {
    state.county = e.target.value;
    if (state.county !== "ALL" && state.scope === "national") {
      setScope("all");
    } else {
      applyFilters();
    }
  });

  function setScope(scope) {
    state.scope = scope;
    scopeTabs.querySelectorAll(".scope-tab").forEach((btn) => {
      const active = btn.dataset.scope === scope;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    updateScopeSlider();
    applyFilters();
  }

  scopeTabs.addEventListener("click", (e) => {
    const btn = e.target.closest(".scope-tab");
    if (!btn) return;
    setScope(btn.dataset.scope);
  });

  sortOrderBtn.addEventListener("click", () => {
    state.sortNewestFirst = !state.sortNewestFirst;
    sortOrderBtn.textContent = state.sortNewestFirst ? "最新優先 ↓" : "時間順序 ↑";
    applyFilters();
  });

  allHoursBtn.addEventListener("click", () => {
    stopPlayback();
    setBucketIndex(null);
  });

  timeSlider.addEventListener("input", (e) => {
    stopPlayback();
    setBucketIndex(Number(e.target.value));
  });

  playBtn.addEventListener("click", togglePlayback);

  speedBtn.addEventListener("click", () => {
    state.speedIdx = (state.speedIdx + 1) % SPEED_STEPS.length;
    speedBtn.textContent = SPEED_STEPS[state.speedIdx].label;
    if (state.isPlaying) {
      schedulePlaybackTick();
    }
  });

  // Feed status popover toggle
  feedStatusBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const isOpen = !feedStatusPopover.hidden;
    feedStatusPopover.hidden = isOpen;
    feedStatusBtn.setAttribute("aria-expanded", String(!isOpen));
  });

  document.addEventListener("click", (e) => {
    if (!feedStatusPopover.hidden && !e.target.closest(".feed-status-wrap")) {
      feedStatusPopover.hidden = true;
      feedStatusBtn.setAttribute("aria-expanded", "false");
    }
  });

  // Keyboard navigation
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, textarea")) return;
    if (e.key === "Escape") {
      feedStatusPopover.hidden = true;
      feedStatusBtn.setAttribute("aria-expanded", "false");
      map.closePopup();
      return;
    }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && state.filteredEvents.length) {
      e.preventDefault();
      const idx = state.filteredEvents.findIndex((ev) => ev.id === state.activeId);
      const nextIdx =
        e.key === "ArrowDown"
          ? idx < 0
            ? 0
            : Math.min(state.filteredEvents.length - 1, idx + 1)
          : idx <= 0
          ? 0
          : idx - 1;
      selectEvent(state.filteredEvents[nextIdx].id, { panMap: true, scrollList: true });
    }
  });

  window.addEventListener("resize", () => {
    requestAnimationFrame(updateScopeSlider);
  });

  // Bootstrap
  async function init() {
    try {
      const [newsRes, idxRes] = await Promise.allSettled([
        fetch("data/news.json", { cache: "no-store" }),
        fetch("data/archive/index.json", { cache: "no-store" }),
      ]);

      if (newsRes.status !== "fulfilled" || !newsRes.value.ok) {
        const status = newsRes.status === "fulfilled" ? `HTTP ${newsRes.value.status}` : newsRes.reason.message;
        throw new Error(status);
      }

      const data = await newsRes.value.json();
      let archiveDates = [];
      if (idxRes.status === "fulfilled" && idxRes.value.ok) {
        try {
          const idxData = await idxRes.value.json();
          archiveDates = idxData.dates || [];
        } catch {
          archiveDates = [];
        }
      }

      state.recentEvents = prepareEvents(data.events || []);
      state.archiveDates = archiveDates;

      const updated = formatUpdatedTime(data.generated_at);
      metaSubtitle.textContent = `資料更新：${updated}（台北時間）· 近 ${data.window_hours || 72} 小時共 ${state.recentEvents.length} 則不重複新聞`;
      renderFeedStatus(data.feed_status);
      populateDateSelect(archiveDates, state.recentEvents);

      await loadDateScope("RECENT");
      requestAnimationFrame(updateScopeSlider);
    } catch (err) {
      metaSubtitle.textContent = "無法載入 data/news.json";
      timelineList.innerHTML = `<div class="empty-state">載入新聞資料失敗：${escapeHtml(err.message)}。<br/>請先執行 <code>python3 scraper.py</code> 並透過本地伺服器開啟。</div>`;
    }
  }

  init();
})();
