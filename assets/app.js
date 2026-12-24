(() => {
  const BJT_OFFSET_MS = 8 * 60 * 60 * 1000;
  const WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const FAV_STORAGE_KEY = "live_match_hub_favorites_v1";
  const THEME_STORAGE_KEY = "live_match_hub_theme_v1";

  const state = {
    matches: [],
    meta: null,
    category: "all",       // all | football | badminton | cs2 | favorites
    footballSub: "all",    // all | epl | ucl | barca_real
    range: "upcoming",     // upcoming | today | 3d | 7d | all
    highlightOnly: false,
    search: "",
    favorites: new Set(),
    subFeed: "all",        // all | football | badminton | cs2
    activePopoverMatchId: null,
  };

  // DOM 引用
  const els = {
    clock: document.getElementById("bjt-clock"),
    themeToggle: document.getElementById("theme-toggle"),
    subscribeOpenBtn: document.getElementById("subscribe-open-btn"),
    subscribeModal: document.getElementById("subscribe-modal"),
    subscribeCloseBtn: document.getElementById("subscribe-close-btn"),
    subScopeBtns: document.querySelectorAll(".sub-scope-tabs .chip"),
    subAppleLink: document.getElementById("sub-apple-link"),
    subGoogleLink: document.getElementById("sub-google-link"),
    subUrlInput: document.getElementById("sub-url-input"),
    subCopyBtn: document.getElementById("sub-copy-btn"),
    calPopover: document.getElementById("match-cal-popover"),
    popGoogleLink: document.getElementById("pop-google-link"),
    popOutlookLink: document.getElementById("pop-outlook-link"),
    popSubscribeBtn: document.getElementById("pop-subscribe-btn"),
    popIcsBtn: document.getElementById("pop-ics-btn"),
    categoryTabs: document.querySelectorAll(".tab-btn"),
    footballSubRow: document.getElementById("football-subfilters"),
    footballSubBtns: document.querySelectorAll("#football-subfilters .chip"),
    timeBtns: document.querySelectorAll(".time-filters .chip"),
    highlightOnly: document.getElementById("highlight-only"),
    searchInput: document.getElementById("search-input"),
    resultSummary: document.getElementById("result-summary"),
    updatedAt: document.getElementById("updated-at"),
    refreshBtn: document.getElementById("refresh-btn"),
    scheduleRoot: document.getElementById("schedule-root"),
    sourcesNote: document.getElementById("sources-note"),
    countAll: document.getElementById("count-all"),
    countFootball: document.getElementById("count-football"),
    countBadminton: document.getElementById("count-badminton"),
    countCs2: document.getElementById("count-cs2"),
    countFav: document.getElementById("count-favorites"),
  };

  // 工具函数：获取中国北京时间分量（不依赖用户浏览器所在系统时区）
  function toBjtParts(dateObj) {
    const shifted = new Date(dateObj.getTime() + BJT_OFFSET_MS);
    const yyyy = shifted.getUTCFullYear();
    const mm = String(shifted.getUTCMonth() + 1).padStart(2, "0");
    const dd = String(shifted.getUTCDate()).padStart(2, "0");
    const hh = String(shifted.getUTCHours()).padStart(2, "0");
    const mi = String(shifted.getUTCMinutes()).padStart(2, "0");
    const ss = String(shifted.getUTCSeconds()).padStart(2, "0");
    const weekday = WEEKDAYS[shifted.getUTCDay()];
    return {
      yyyy,
      mm,
      dd,
      hh,
      mi,
      ss,
      weekday,
      dateStr: `${yyyy}-${mm}-${dd}`,
      timeStr: `${hh}:${mi}`,
      fullTimeStr: `${hh}:${mi}:${ss}`,
    };
  }

  function dateDiffDays(bjtDateA, bjtDateB) {
    const a = Date.parse(`${bjtDateA}T00:00:00Z`);
    const b = Date.parse(`${bjtDateB}T00:00:00Z`);
    return Math.round((a - b) / (24 * 3600 * 1000));
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // 动态评估比赛实时状态（结合当前时间与抓取状态）
  function getEffectiveStatus(match, nowMs) {
    if (match.status === "finished") return "finished";
    const startMs = Date.parse(match.start_time_utc);
    if (Number.isNaN(startMs)) return match.status || "upcoming";
    if (match.is_tournament_preview) return "upcoming";

    const elapsedMin = (nowMs - startMs) / 60000;
    if (match.status === "live") {
      // 如果距开赛超过 6 小时且源未更新，降级为已结束
      return elapsedMin > 360 ? "finished" : "live";
    }
    if (elapsedMin >= 0 && elapsedMin <= 115) return "live";
    if (elapsedMin > 130) return "finished";
    return "upcoming";
  }

  function formatCountdown(match, nowMs, effectiveStatus) {
    if (effectiveStatus === "live") return "直播中";
    if (effectiveStatus === "finished") return "已结束";
    const startMs = Date.parse(match.start_time_utc);
    if (Number.isNaN(startMs)) return "未开赛";
    const diffMin = Math.round((startMs - nowMs) / 60000);
    if (diffMin <= 0) return "即将开始";
    if (diffMin < 60) return `${diffMin}分钟后`;
    const hours = Math.floor(diffMin / 60);
    const mins = diffMin % 60;
    if (hours < 24) return mins > 0 ? `${hours}小时${mins}分后` : `${hours}小时后`;
    const days = Math.floor(hours / 24);
    return `${days}天后`;
  }

  function formatDayHeading(dateStr, todayBjt) {
    const diff = dateDiffDays(dateStr, todayBjt);
    const [, mm, dd] = dateStr.split("-");
    const dObj = new Date(`${dateStr}T00:00:00Z`);
    const wd = WEEKDAYS[dObj.getUTCDay()];
    let relBadge = "";
    if (diff === 0) relBadge = "今天";
    else if (diff === 1) relBadge = "明天";
    else if (diff === 2) relBadge = "后天";
    else if (diff === -1) relBadge = "昨天";
    return {
      text: `${Number(mm)}月${Number(dd)}日 · ${wd}`,
      badge: relBadge,
    };
  }

  const CS2_WATCHED_TEAM_PATTERNS = [
    /tyloo/i,
    /lynn\s*vision/i,
    /\blvg\b/i,
    /rare\s*atom/i,
    /\bra\b/i,
    /\bfaze\b|faze\s*clan/i,
    /bc\.?\s*game|\bbcg\b/i,
  ];

  function shouldShowCs2Match(match) {
    if (match.category !== "cs2") return true;
    const names = [match.home?.name, match.home?.en, match.away?.name, match.away?.en, match.title]
      .filter(Boolean)
      .join(" ");
    if (CS2_WATCHED_TEAM_PATTERNS.some((re) => re.test(names))) return true;
    const tier = String(match.tier || "").trim().toUpperCase();
    return tier === "S" || tier === "A";
  }

  function isBarcaOrRealMatch(match) {
    const text = `${match.title || ""} ${match.home?.en || ""} ${match.away?.en || ""} ${(match.tags || []).join(" ")}`.toLowerCase();
    return (
      text.includes("barcelona") ||
      text.includes("real madrid") ||
      text.includes("巴塞罗那") ||
      text.includes("巴萨") ||
      text.includes("皇家马德里") ||
      text.includes("皇马")
    );
  }

  // 加载与保存收藏/主题
  function loadPrefs() {
    try {
      const savedFavs = JSON.parse(localStorage.getItem(FAV_STORAGE_KEY) || "[]");
      if (Array.isArray(savedFavs)) state.favorites = new Set(savedFavs);
    } catch (_) {}

    const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "dark";
    applyTheme(savedTheme);
  }

  function saveFavorites() {
    try {
      localStorage.setItem(FAV_STORAGE_KEY, JSON.stringify([...state.favorites]));
    } catch (_) {}
  }

  function applyTheme(theme) {
    const finalTheme = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", finalTheme);
    els.themeToggle.textContent = finalTheme === "dark" ? "☀️" : "🌙";
    try {
      localStorage.setItem(THEME_STORAGE_KEY, finalTheme);
    } catch (_) {}
  }

  const BADGE_PALETTE = [
    "#0f766e", "#1d4ed8", "#7c3aed", "#b45309",
    "#be123c", "#0369a1", "#4338ca", "#047857",
  ];

  function teamBadgeHtml(team, hidden = false) {
    const name = String(team?.name || team?.en || "?").trim();
    let hash = 0;
    for (let i = 0; i < name.length; i++) {
      hash = ((hash << 5) - hash + name.charCodeAt(i)) | 0;
    }
    const color = BADGE_PALETTE[Math.abs(hash) % BADGE_PALETTE.length];
    const isCjk = /[\u4e00-\u9fff]/.test(name);
    const shortText = isCjk
      ? name.replace(/[·\s]/g, "").slice(0, 2)
      : name
          .split(/\s+/)
          .filter(Boolean)
          .slice(0, 2)
          .map((w) => w[0])
          .join("")
          .toUpperCase() || "?";
    const hideStyle = hidden ? "display:none;" : "";
    return `<span class="team-badge" style="${hideStyle}background:${color}">${escapeHtml(shortText)}</span>`;
  }

  function teamIconHtml(team) {
    if (!team?.logo) return teamBadgeHtml(team, false);
    const fallback = teamBadgeHtml(team, true);
    return (
      `<span class="team-logo-wrap">` +
      `<img class="team-logo" src="${escapeHtml(team.logo)}" alt="" loading="lazy" referrerpolicy="no-referrer" ` +
      `onerror="this.parentElement.style.display='none';this.parentElement.nextElementSibling.style.display='inline-flex';" />` +
      `</span>${fallback}`
    );
  }

  function buildCalendarFeedUrls(feedKey) {
    const fileMap = {
      all: "data/calendar.ics",
      football: "data/calendar-football.ics",
      badminton: "data/calendar-badminton.ics",
      cs2: "data/calendar-cs2.ics",
    };
    const relPath = fileMap[feedKey] || fileMap.all;
    const isHttp = window.location.protocol === "http:" || window.location.protocol === "https:";
    const httpsUrl = isHttp
      ? new URL(relPath, window.location.href).href
      : `https://daochouwangu.github.io/live-match-hub/${relPath}`;
    const webcalUrl = httpsUrl.replace(/^https?:\/\//i, "webcal://");
    const googleSubUrl = `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalUrl)}`;
    return { httpsUrl, webcalUrl, googleSubUrl };
  }

  function updateSubscribeModalLinks() {
    const { httpsUrl, webcalUrl, googleSubUrl } = buildCalendarFeedUrls(state.subFeed);
    els.subAppleLink.href = webcalUrl;
    els.subGoogleLink.href = googleSubUrl;
    els.subUrlInput.value = httpsUrl;
    els.subScopeBtns.forEach((b) => b.classList.toggle("active", b.dataset.feed === state.subFeed));
  }

  function openSubscribeModal(defaultFeed) {
    closeCalPopover();
    if (defaultFeed && ["all", "football", "badminton", "cs2"].includes(defaultFeed)) {
      state.subFeed = defaultFeed;
    } else if (["football", "badminton", "cs2"].includes(state.category)) {
      state.subFeed = state.category;
    } else {
      state.subFeed = "all";
    }
    updateSubscribeModalLinks();
    els.subscribeModal.classList.remove("hidden");
  }

  function closeSubscribeModal() {
    els.subscribeModal.classList.add("hidden");
  }

  function buildSingleMatchCalendarUrls(match) {
    const startMs = Date.parse(match.start_time_utc);
    if (Number.isNaN(startMs)) return null;
    const endMs = startMs + 2 * 60 * 60 * 1000;
    const fmtGoogle = (ms) => new Date(ms).toISOString().replace(/[-:]/g, "").split(".")[0] + "Z";
    const fmtIso = (ms) => new Date(ms).toISOString().split(".")[0] + "Z";
    const firstWatch = (match.watch_links && match.watch_links[0]?.url) || "";
    const title = `[${match.league}] ${match.title}`;
    const details = `北京时间：${match.start_time_bjt}\n赛事：${match.league} ${match.round || ""}\n直播入口：${firstWatch}`;
    const location = match.venue || match.league || "";

    const googleUrl =
      "https://calendar.google.com/calendar/render?action=TEMPLATE" +
      `&text=${encodeURIComponent(title)}` +
      `&dates=${fmtGoogle(startMs)}/${fmtGoogle(endMs)}` +
      `&details=${encodeURIComponent(details)}` +
      `&location=${encodeURIComponent(location)}`;

    const outlookUrl =
      "https://outlook.live.com/calendar/0/deeplink/compose?path=/calendar/action/compose&rru=addevent" +
      `&subject=${encodeURIComponent(title)}` +
      `&startdt=${encodeURIComponent(fmtIso(startMs))}` +
      `&enddt=${encodeURIComponent(fmtIso(endMs))}` +
      `&body=${encodeURIComponent(details)}` +
      `&location=${encodeURIComponent(location)}`;

    return { googleUrl, outlookUrl };
  }

  function openCalPopover(match, anchorEl) {
    const urls = buildSingleMatchCalendarUrls(match);
    if (!urls) return;
    state.activePopoverMatchId = match.id;
    els.popGoogleLink.href = urls.googleUrl;
    els.popOutlookLink.href = urls.outlookUrl;
    els.calPopover.classList.remove("hidden");

    const rect = anchorEl.getBoundingClientRect();
    const popW = els.calPopover.offsetWidth || 236;
    const popH = els.calPopover.offsetHeight || 168;
    let left = rect.right - popW;
    if (left < 10) left = 10;
    if (left + popW > window.innerWidth - 10) left = window.innerWidth - popW - 10;

    let top = rect.bottom + 6;
    if (top + popH > window.innerHeight - 10) {
      top = Math.max(10, rect.top - popH - 6);
    }
    els.calPopover.style.left = `${left}px`;
    els.calPopover.style.top = `${top}px`;
  }

  function closeCalPopover() {
    state.activePopoverMatchId = null;
    els.calPopover.classList.add("hidden");
  }

  // 生成单场比赛 .ics 日历文件（备用）
  function downloadMatchIcs(match) {
    const startMs = Date.parse(match.start_time_utc);
    if (Number.isNaN(startMs)) return;
    const endMs = startMs + 2 * 60 * 60 * 1000;
    const fmt = (ms) => new Date(ms).toISOString().replace(/[-:]/g, "").split(".")[0] + "Z";
    const firstWatch = (match.watch_links && match.watch_links[0]?.url) || "";
    const summary = `[${match.league}] ${match.title}`.replace(/\n/g, " ");
    const desc = `北京时间 ${match.start_time_bjt}\\n赛事：${match.league} ${match.round || ""}\\n直播入口：${firstWatch}`;
    const ics = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//LiveMatchHub//Schedule//CN",
      "BEGIN:VEVENT",
      `UID:${match.id}@live-match-hub`,
      `DTSTAMP:${fmt(Date.now())}`,
      `DTSTART:${fmt(startMs)}`,
      `DTEND:${fmt(endMs)}`,
      `SUMMARY:${summary}`,
      `DESCRIPTION:${desc}`,
      `LOCATION:${match.venue || match.league || ""}`,
      "BEGIN:VALARM",
      "TRIGGER:-PT15M",
      "ACTION:DISPLAY",
      `DESCRIPTION:比赛即将开始：${summary}`,
      "END:VALARM",
      "END:VEVENT",
      "END:VCALENDAR",
    ].join("\r\n");

    const blob = new Blob([ics], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${match.date_bjt}-${match.id}.ics`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // 根据时间范围筛选的基础集合（用于顶部各分类角标统计）
  function filterByRangeAndSearch(list, nowMs, todayBjt) {
    const q = state.search.trim().toLowerCase();
    return list.filter((m) => {
      if (!shouldShowCs2Match(m)) return false;
      const effStatus = getEffectiveStatus(m, nowMs);
      const diff = dateDiffDays(m.date_bjt, todayBjt);

      if (state.range === "upcoming" && effStatus === "finished") return false;
      if (state.range === "today" && diff !== 0) return false;
      if (state.range === "3d" && (diff < 0 || diff > 2)) return false;
      if (state.range === "7d" && (diff < 0 || diff > 6)) return false;

      if (state.highlightOnly && !m.highlight) return false;

      if (q) {
        const hay = [
          m.title,
          m.league,
          m.round,
          m.venue,
          m.note,
          m.home?.name,
          m.home?.en,
          m.away?.name,
          m.away?.en,
          ...(m.tags || []),
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }

      return true;
    });
  }

  function render() {
    const nowMs = Date.now();
    const todayBjt = toBjtParts(new Date(nowMs)).dateStr;

    // 1. 计算当前时间/搜索条件下的各分类计数
    const baseFiltered = filterByRangeAndSearch(state.matches, nowMs, todayBjt);
    els.countAll.textContent = baseFiltered.length;
    els.countFootball.textContent = baseFiltered.filter((m) => m.category === "football").length;
    els.countBadminton.textContent = baseFiltered.filter((m) => m.category === "badminton").length;
    els.countCs2.textContent = baseFiltered.filter((m) => m.category === "cs2").length;
    els.countFav.textContent = baseFiltered.filter((m) => state.favorites.has(m.id)).length;

    // 足球子标签显示逻辑
    const showFootballSubs = state.category === "football" || state.category === "all";
    els.footballSubRow.classList.toggle("hidden", !showFootballSubs);

    // 2. 按选中类别过滤
    let visible = baseFiltered.filter((m) => {
      if (state.category === "favorites") return state.favorites.has(m.id);
      if (state.category !== "all" && m.category !== state.category) return false;
      if (showFootballSubs && state.footballSub !== "all") {
        if (m.category !== "football") return false;
        if (state.footballSub === "epl") return m.sub_category === "epl";
        if (state.footballSub === "ucl") return m.sub_category === "ucl";
        if (state.footballSub === "barca_real") return isBarcaOrRealMatch(m);
      }
      return true;
    });

    // 3. 严格按中国北京时间升序排序
    visible.sort((a, b) => (a.start_time_utc || "").localeCompare(b.start_time_utc || ""));

    const liveCount = visible.filter((m) => getEffectiveStatus(m, nowMs) === "live").length;
    els.resultSummary.textContent = `当前显示 ${visible.length} 场比赛` + (liveCount > 0 ? ` · ${liveCount} 场进行中` : "");

    if (visible.length === 0) {
      els.scheduleRoot.innerHTML = `
        <div class="empty-state">
          <p>当前筛选条件下暂无比赛</p>
          <p style="margin-top:6px;font-size:0.82rem;">可尝试切换“时间范围”为“全部”或清空搜索关键词</p>
        </div>
      `;
      return;
    }

    // 4. 按北京时间日期分组渲染
    const groups = new Map();
    for (const m of visible) {
      const key = m.date_bjt || "未知日期";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(m);
    }

    const categoryNameMap = {
      football: "⚽ 足球",
      badminton: "🏸 羽毛球",
      cs2: "🎮 CS2",
    };

    const htmlParts = [];
    for (const [dateStr, items] of groups.entries()) {
      const heading = formatDayHeading(dateStr, todayBjt);
      const cardsHtml = items
        .map((m) => {
          const effStatus = getEffectiveStatus(m, nowMs);
          const countdown = formatCountdown(m, nowMs, effStatus);
          const isFav = state.favorites.has(m.id);
          const catLabel = categoryNameMap[m.category] || m.category;
          const timeDisplay = m.is_tournament_preview ? "赛事日" : escapeHtml(m.time_bjt || "--:--");

          const homeIcon = teamIconHtml(m.home);
          const awayIcon = teamIconHtml(m.away);

          const matchupHtml = m.is_tournament_preview
            ? `<div class="matchup-row"><span>${escapeHtml(m.title)}</span></div>`
            : `<div class="matchup-row">
                <span class="team-inline">${homeIcon}<span>${escapeHtml(m.home?.name || "")}</span></span>
                ${m.score ? `<span class="score-pill">${escapeHtml(m.score)}</span>` : `<span class="vs-sep">VS</span>`}
                <span class="team-inline">${awayIcon}<span>${escapeHtml(m.away?.name || "")}</span></span>
              </div>`;

          const linksHtml = (m.watch_links || [])
            .slice(0, 3)
            .map(
              (lk, idx) =>
                `<a class="watch-btn ${idx === 0 ? "primary" : ""}" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener noreferrer">▶ ${escapeHtml(lk.label)}</a>`
            )
            .join("");

          const extraPieces = [m.venue, m.note].filter(Boolean).join(" · ");

          return `
            <article class="match-card cat-${escapeHtml(m.category)} ${effStatus === "live" ? "is-live" : ""}">
              <div class="time-col">
                <span class="time-main">${timeDisplay}</span>
                <span class="status-pill ${effStatus}">${escapeHtml(countdown)}</span>
              </div>
              <div class="info-col">
                <div class="meta-tags">
                  <span class="sport-tag ${escapeHtml(m.category)}">${catLabel}</span>
                  <span class="league-name">${escapeHtml(m.league)}</span>
                  ${m.round ? `<span class="round-tag">${escapeHtml(m.round)}</span>` : ""}
                  ${m.highlight ? `<span class="highlight-star" title="焦点赛事">★ 焦点</span>` : ""}
                </div>
                ${matchupHtml}
                ${extraPieces ? `<div class="extra-note">${escapeHtml(extraPieces)}</div>` : ""}
              </div>
              <div class="action-col">
                <div class="watch-links">${linksHtml}</div>
                <div class="util-actions">
                  <button class="mini-btn fav-toggle ${isFav ? "favorited" : ""}" data-id="${escapeHtml(m.id)}" type="button">
                    ${isFav ? "★ 已关注" : "☆ 关注"}
                  </button>
                  <button class="mini-btn ics-btn" data-id="${escapeHtml(m.id)}" type="button" title="直接加入日历（免下载）">
                    📅 加日历
                  </button>
                </div>
              </div>
            </article>
          `;
        })
        .join("");

      htmlParts.push(`
        <section class="day-group">
          <div class="day-header">
            <div class="day-title">
              <span>${escapeHtml(heading.text)}</span>
              ${heading.badge ? `<span class="day-badge">${escapeHtml(heading.badge)}</span>` : ""}
            </div>
            <span class="day-count">${items.length} 场</span>
          </div>
          <div class="match-list">${cardsHtml}</div>
        </section>
      `);
    }

    els.scheduleRoot.innerHTML = htmlParts.join("");
  }

  async function loadData(bustCache = false) {
    try {
      const url = bustCache ? `./data/matches.json?t=${Date.now()}` : "./data/matches.json";
      const res = await fetch(url, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.meta = data;
      state.matches = Array.isArray(data.matches) ? data.matches : [];
      els.updatedAt.textContent = `数据更新：${data.updated_at_bjt || "--"} (北京时间)`;
      if (data.sources) {
        els.sourcesNote.textContent = `当前数据源：足球(${data.sources.football}) · 羽毛球(${data.sources.badminton}) · CS2(${data.sources.cs2})`;
      }
      render();
    } catch (err) {
      els.resultSummary.textContent = "赛程加载失败";
      els.scheduleRoot.innerHTML = `
        <div class="empty-state">
          <p>无法加载 <code>data/matches.json</code>（${escapeHtml(err.message)}）</p>
          <p style="margin-top:8px;font-size:0.82rem;">本地预览请运行 <code>python3 -m http.server 8080</code> 后访问 <code>http://localhost:8080</code></p>
        </div>
      `;
    }
  }

  function updateClock() {
    const p = toBjtParts(new Date());
    els.clock.textContent = `${p.mm}-${p.dd} ${p.fullTimeStr}`;
  }

  function bindEvents() {
    els.themeToggle.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      applyTheme(current === "dark" ? "light" : "dark");
    });

    els.categoryTabs.forEach((btn) => {
      btn.addEventListener("click", () => {
        els.categoryTabs.forEach((b) => {
          b.classList.remove("active");
          b.setAttribute("aria-selected", "false");
        });
        btn.classList.add("active");
        btn.setAttribute("aria-selected", "true");
        state.category = btn.dataset.category;
        if (state.category !== "football" && state.category !== "all") {
          state.footballSub = "all";
          els.footballSubBtns.forEach((b) => b.classList.toggle("active", b.dataset.sub === "all"));
        }
        render();
      });
    });

    els.footballSubBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        els.footballSubBtns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.footballSub = btn.dataset.sub;
        render();
      });
    });

    els.timeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        els.timeBtns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.range = btn.dataset.range;
        render();
      });
    });

    els.highlightOnly.addEventListener("change", (e) => {
      state.highlightOnly = e.target.checked;
      render();
    });

    els.searchInput.addEventListener("input", (e) => {
      state.search = e.target.value;
      render();
    });

    els.refreshBtn.addEventListener("click", () => loadData(true));

    els.scheduleRoot.addEventListener("click", (e) => {
      const favBtn = e.target.closest(".fav-toggle");
      if (favBtn) {
        const id = favBtn.dataset.id;
        if (state.favorites.has(id)) state.favorites.delete(id);
        else state.favorites.add(id);
        saveFavorites();
        render();
        return;
      }

      const icsBtn = e.target.closest(".ics-btn");
      if (icsBtn) {
        e.stopPropagation();
        const id = icsBtn.dataset.id;
        if (state.activePopoverMatchId === id) {
          closeCalPopover();
          return;
        }
        const match = state.matches.find((m) => m.id === id);
        if (match) openCalPopover(match, icsBtn);
      }
    });

    // 订阅日历弹窗事件
    els.subscribeOpenBtn.addEventListener("click", () => openSubscribeModal());
    els.subscribeCloseBtn.addEventListener("click", closeSubscribeModal);
    els.subscribeModal.addEventListener("click", (e) => {
      if (e.target === els.subscribeModal) closeSubscribeModal();
    });
    els.subScopeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.subFeed = btn.dataset.feed;
        updateSubscribeModalLinks();
      });
    });
    els.subCopyBtn.addEventListener("click", async () => {
      const text = els.subUrlInput.value;
      try {
        await navigator.clipboard.writeText(text);
        els.subCopyBtn.textContent = "已复制 ✓";
      } catch (_) {
        els.subUrlInput.select();
        document.execCommand("copy");
        els.subCopyBtn.textContent = "已复制 ✓";
      }
      setTimeout(() => {
        els.subCopyBtn.textContent = "复制链接";
      }, 1800);
    });

    // 单场加日历浮层事件
    els.popSubscribeBtn.addEventListener("click", () => {
      const m = state.matches.find((x) => x.id === state.activePopoverMatchId);
      openSubscribeModal(m?.category);
    });
    els.popIcsBtn.addEventListener("click", () => {
      const m = state.matches.find((x) => x.id === state.activePopoverMatchId);
      closeCalPopover();
      if (m) downloadMatchIcs(m);
    });
    els.popGoogleLink.addEventListener("click", closeCalPopover);
    els.popOutlookLink.addEventListener("click", closeCalPopover);

    document.addEventListener("click", (e) => {
      if (!els.calPopover.classList.contains("hidden") && !els.calPopover.contains(e.target)) {
        closeCalPopover();
      }
    });
    window.addEventListener("scroll", closeCalPopover, { passive: true });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeCalPopover();
        closeSubscribeModal();
      }
    });
  }

  loadPrefs();
  bindEvents();
  updateClock();
  setInterval(updateClock, 1000);
  // 每分钟刷新一次倒计时和进行中状态
  setInterval(render, 60000);
  loadData();
})();
