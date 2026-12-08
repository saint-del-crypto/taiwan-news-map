(() => {
  const TAIWAN_CENTER = [23.75, 120.95];
  const TAIWAN_ZOOM = 8;

  const CATEGORY_COLORS = {
    地方: "#0f766e",
    政治: "#2e5eaa",
    社會: "#c94a38",
    財經: "#1b7f5c",
    生活: "#b36b00",
    科技: "#4f46e5",
    焦點: "#475569",
  };

  const state = {
    allEvents: [],
    filteredEvents: [],
    category: "ALL",
    region: "ALL",
    search: "",
    exactGeoOnly: false,
    sortNewestFirst: true,
    hourFilter: null,
    activeId: null,
    isPlaying: false,
    playTimer: null,
  };

  const metaSubtitle = document.getElementById("meta-subtitle");
  const searchInput = document.getElementById("search-input");
  const exactGeoCheckbox = document.getElementById("exact-geo-only");
  const resetViewBtn = document.getElementById("reset-view-btn");
  const categoryPills = document.getElementById("category-pills");
  const regionSelect = document.getElementById("region-select");
  const visibleCount = document.getElementById("visible-count");
  const timelineList = document.getElementById("timeline-list");
  const sortOrderBtn = document.getElementById("sort-order-btn");
  const playBtn = document.getElementById("play-btn");
  const playIcon = document.getElementById("play-icon");
  const playLabel = document.getElementById("play-label");
  const allHoursBtn = document.getElementById("all-hours-btn");
  const hourSlider = document.getElementById("hour-slider");
  const scrubberStatus = document.getElementById("scrubber-status");

  const map = L.map("map", {
    center: TAIWAN_CENTER,
    zoom: TAIWAN_ZOOM,
    zoomControl: true,
  });

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    maxZoom: 18,
  }).addTo(map);

  const markersLayer = L.layerGroup().addTo(map);
  const markerById = new Map();

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatUpdatedTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    return d.toLocaleString("zh-TW", {
      timeZone: "Asia/Taipei",
      month: "numeric",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function populateRegions(events) {
    const counts = new Map();
    events.forEach((ev) => {
      counts.set(ev.region, (counts.get(ev.region) || 0) + 1);
    });
    const sorted = [...counts.entries()].sort((a, b) => b[1] - a[1]);
    regionSelect.innerHTML = '<option value="ALL">所有地區</option>';
    sorted.forEach(([region, count]) => {
      const opt = document.createElement("option");
      opt.value = region;
      opt.textContent = `${region} (${count})`;
      regionSelect.appendChild(opt);
    });
  }

  function applyFilters() {
    const q = state.search.trim().toLowerCase();
    let list = state.allEvents.filter((ev) => {
      if (state.category !== "ALL" && ev.category !== state.category) return false;
      if (state.region !== "ALL" && ev.region !== state.region) return false;
      if (state.exactGeoOnly && ev.geo_precision !== "exact") return false;
      if (state.hourFilter !== null && ev.hour > state.hourFilter) return false;
      if (q) {
        const hay = `${ev.title} ${ev.summary} ${ev.region} ${ev.source}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    list.sort((a, b) => {
      const cmp = a.published_at.localeCompare(b.published_at);
      return state.sortNewestFirst ? -cmp : cmp;
    });

    state.filteredEvents = list;
    visibleCount.textContent = `${list.length} 則事件`;
    renderMap();
    renderTimeline();
  }

  function createPinIcon(ev, isActive) {
    const color = CATEGORY_COLORS[ev.category] || CATEGORY_COLORS["焦點"];
    return L.divIcon({
      className: "",
      html: `<div class="news-pin ${isActive ? "active" : ""}" style="background:${color}"></div>`,
      iconSize: isActive ? [20, 20] : [14, 14],
      iconAnchor: isActive ? [10, 10] : [7, 7],
    });
  }

  function buildPopupHtml(ev) {
    return `
      <div class="popup-body">
        <div class="popup-meta">${escapeHtml(ev.date)} ${escapeHtml(ev.time)} · ${escapeHtml(ev.region)} · ${escapeHtml(ev.source)}</div>
        <h3 class="popup-title">${escapeHtml(ev.title)}</h3>
        <p class="popup-summary">${escapeHtml(ev.summary)}</p>
        <a class="popup-link" href="${escapeHtml(ev.link)}" target="_blank" rel="noopener noreferrer">閱讀原文 →</a>
      </div>
    `;
  }

  function renderMap() {
    markersLayer.clearLayers();
    markerById.clear();

    state.filteredEvents.forEach((ev) => {
      const isActive = ev.id === state.activeId;
      const marker = L.marker([ev.lat, ev.lng], {
        icon: createPinIcon(ev, isActive),
        zIndexOffset: isActive ? 500 : 0,
      });

      marker.bindTooltip(`${ev.time} ${ev.region}｜${ev.title.slice(0, 26)}…`, {
        direction: "top",
        offset: [0, -6],
      });
      marker.bindPopup(buildPopupHtml(ev), { maxWidth: 280 });
      marker.on("click", () => selectEvent(ev.id, { panMap: false, scrollList: true }));

      marker.addTo(markersLayer);
      markerById.set(ev.id, marker);
    });
  }

  function renderTimeline() {
    if (state.filteredEvents.length === 0) {
      timelineList.innerHTML = '<div class="empty-state">目前篩選條件下沒有新聞事件，試著放寬地區或時段條件。</div>';
      return;
    }

    const fragment = document.createDocumentFragment();
    state.filteredEvents.forEach((ev) => {
      const card = document.createElement("article");
      card.className = `timeline-card ${ev.id === state.activeId ? "active" : ""}`;
      card.dataset.id = ev.id;

      card.innerHTML = `
        <div class="card-meta">
          <span class="card-time">${escapeHtml(ev.time)}</span>
          <span class="card-cat cat-${escapeHtml(ev.category)}">${escapeHtml(ev.category)}</span>
          <span class="card-region">${escapeHtml(ev.region)}</span>
        </div>
        <h3 class="card-title">${escapeHtml(ev.title)}</h3>
        <p class="card-summary">${escapeHtml(ev.summary)}</p>
        <div class="card-footer">
          <span>${escapeHtml(ev.source)}</span>
          <a class="card-link" href="${escapeHtml(ev.link)}" target="_blank" rel="noopener noreferrer">原文連結 ↗</a>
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

  function selectEvent(id, { panMap = true, scrollList = true } = {}) {
    state.activeId = id;
    const ev = state.allEvents.find((item) => item.id === id);
    if (!ev) return;

    markerById.forEach((marker, mId) => {
      const item = state.allEvents.find((x) => x.id === mId);
      if (item) {
        marker.setIcon(createPinIcon(item, mId === id));
        marker.setZIndexOffset(mId === id ? 500 : 0);
      }
    });

    const targetMarker = markerById.get(id);
    if (targetMarker) {
      if (panMap) {
        map.flyTo([ev.lat, ev.lng], Math.max(map.getZoom(), 11), { duration: 0.45 });
      }
      targetMarker.openPopup();
    }

    document.querySelectorAll(".timeline-card.active").forEach((el) => el.classList.remove("active"));
    const card = timelineList.querySelector(`.timeline-card[data-id="${id}"]`);
    if (card) {
      card.classList.add("active");
      if (scrollList) {
        card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
  }

  function setHourFilter(hour) {
    state.hourFilter = hour;
    if (hour === null) {
      allHoursBtn.classList.add("active");
      scrubberStatus.textContent = "顯示全部時段";
      hourSlider.value = 23;
    } else {
      allHoursBtn.classList.remove("active");
      hourSlider.value = hour;
      const hh = String(hour).padStart(2, "0");
      scrubberStatus.textContent = `截至 ${hh}:59 事件`;
    }
    applyFilters();
  }

  function stopPlayback() {
    state.isPlaying = false;
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    playIcon.textContent = "▶";
    playLabel.textContent = "播放今日時間軸";
  }

  function startPlayback() {
    if (state.isPlaying) {
      stopPlayback();
      return;
    }
    state.isPlaying = true;
    playIcon.textContent = "⏸";
    playLabel.textContent = "暫停播放";

    let currentHour = state.hourFilter === null || state.hourFilter >= 23 ? 0 : state.hourFilter;
    setHourFilter(currentHour);

    state.playTimer = setInterval(() => {
      currentHour += 1;
      if (currentHour > 23) {
        stopPlayback();
        return;
      }
      setHourFilter(currentHour);
    }, 900);
  }

  searchInput.addEventListener("input", (e) => {
    state.search = e.target.value;
    applyFilters();
  });

  exactGeoCheckbox.addEventListener("change", (e) => {
    state.exactGeoOnly = e.target.checked;
    applyFilters();
  });

  resetViewBtn.addEventListener("click", () => {
    map.flyTo(TAIWAN_CENTER, TAIWAN_ZOOM, { duration: 0.45 });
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
    state.region = e.target.value;
    applyFilters();
  });

  sortOrderBtn.addEventListener("click", () => {
    state.sortNewestFirst = !state.sortNewestFirst;
    sortOrderBtn.textContent = state.sortNewestFirst ? "最新優先 ↓" : "時間順序 ↑";
    applyFilters();
  });

  allHoursBtn.addEventListener("click", () => {
    stopPlayback();
    setHourFilter(null);
  });

  hourSlider.addEventListener("input", (e) => {
    stopPlayback();
    setHourFilter(Number(e.target.value));
  });

  playBtn.addEventListener("click", startPlayback);

  async function init() {
    try {
      const resp = await fetch("data/news.json", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.allEvents = data.events || [];
      metaSubtitle.textContent = `資料更新：${formatUpdatedTime(data.generated_at)}（台北時間）· 共 ${data.total_count} 則不重複新聞`;
      populateRegions(state.allEvents);
      applyFilters();
    } catch (err) {
      metaSubtitle.textContent = "無法載入 data/news.json";
      timelineList.innerHTML = `<div class="empty-state">載入新聞資料失敗：${escapeHtml(err.message)}。<br/>請先執行 <code>python3 scraper.py</code> 並透過本地伺服器開啟。</div>`;
    }
  }

  init();
})();
