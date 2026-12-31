(() => {
  const BJT_OFFSET_MS = 8 * 60 * 60 * 1000;
  const WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const FAV_STORAGE_KEY = "live_match_hub_favorites_v1";
  const FOLLOWED_TEAMS_STORAGE_KEY = "live_match_hub_followed_teams_v1";
  const THEME_STORAGE_KEY = "live_match_hub_theme_v1";

  const state = {
    matches: [],
    finishedMatches: [],
    teams: [],
    teamsByKey: new Map(),
    meta: null,
    category: "all",       // all | football | badminton | cs2 | favorites
    footballSub: "all",    // all | epl | laliga | seriea | bundesliga | ligue1 | ucl
    range: "upcoming",     // upcoming | today | 3d | 7d | all
    highlightOnly: false,
    search: "",
    selectedTeamKey: null,
    favorites: new Set(),
    followedTeams: new Set(),
    followedTeamsExpanded: false,
    finishedPanelOpen: false,
    finishedScope: "all",  // all | followed
    subFeed: "all",        // all | football | badminton | cs2
    activePopoverMatchId: null,
    activeTeamPopoverKey: null,
    teamModalLeague: "all",
    teamModalSearch: "",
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
    teamModal: document.getElementById("team-modal"),
    teamModalCloseBtn: document.getElementById("team-modal-close-btn"),
    teamModalSearch: document.getElementById("team-modal-search"),
    teamModalFollowedCount: document.getElementById("team-modal-followed-count"),
    teamLeagueBtns: document.querySelectorAll("#team-league-tabs .chip"),
    teamModalGrid: document.getElementById("team-modal-grid"),
    openTeamModalBtn: document.getElementById("open-team-modal-btn"),
    followedTeamsToggle: document.getElementById("followed-teams-toggle"),
    followedToggleText: document.getElementById("followed-toggle-text"),
    followedEmptyHint: document.getElementById("followed-empty-hint"),
    followedTeamsList: document.getElementById("followed-teams-list"),
    searchTeamSuggestions: document.getElementById("search-team-suggestions"),
    teamActionPopover: document.getElementById("team-action-popover"),
    teamPopTitle: document.getElementById("team-pop-title"),
    teamPopFollowBtn: document.getElementById("team-pop-follow-btn"),
    teamPopFilterBtn: document.getElementById("team-pop-filter-btn"),
    categoryTabs: document.querySelectorAll(".tab-btn"),
    footballSubRow: document.getElementById("football-subfilters"),
    footballSubBtns: document.querySelectorAll("#football-subfilters .chip"),
    timeBtns: document.querySelectorAll(".time-filters .chip"),
    highlightOnly: document.getElementById("highlight-only"),
    searchInput: document.getElementById("search-input"),
    resultSummary: document.getElementById("result-summary"),
    finishedToggleBtn: document.getElementById("finished-toggle-btn"),
    finishedCountBadge: document.getElementById("finished-count-badge"),
    finishedPanel: document.getElementById("finished-panel"),
    finishedCloseBtn: document.getElementById("finished-close-btn"),
    finishedScopeBtns: document.querySelectorAll("#finished-scope-tabs .chip"),
    finishedList: document.getElementById("finished-list"),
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

  function normalizeSearchText(str) {
    return String(str ?? "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[·•\-_.]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  // 动态评估比赛实时状态（结合当前时间与抓取状态）
  function getEffectiveStatus(match, nowMs) {
    if (match.status === "finished") return "finished";
    const startMs = Date.parse(match.start_time_utc);
    if (Number.isNaN(startMs)) return match.status || "upcoming";
    if (match.is_tournament_preview) return "upcoming";

    const elapsedMin = (nowMs - startMs) / 60000;
    if (match.status === "live") {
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

  const CS2_TEAM_CANONICAL_MAP = {
    "faze clan": "faze",
    "team vitality": "vitality",
    "team spirit": "spirit",
    "team liquid": "liquid",
    "team falcons": "falcons",
    "g2 esports": "g2",
    "navi": "natus vincere",
    "nip": "ninjas in pyjamas",
    "lvg": "lynn vision",
    "lynn vision gaming": "lynn vision",
    "ra": "rare atom",
    "bcg": "bc.game",
    "bc.game esports": "bc.game",
    "pain gaming": "pain",
    "aurora gaming": "aurora",
    "betboom team": "betboom",
    "furia esports": "furia",
    "mousesports": "mouz",
    "virtus pro": "virtus.pro",
    "mongolz": "the mongolz",
    "wildcard gaming": "wildcard",
    "team 3dmax": "3dmax",
    "complexity gaming": "complexity",
    "imperial esports": "imperial",
  };

  const CS2_WATCHED_TEAM_PATTERNS = [
    /tyloo/i,
    /lynn\s*vision/i,
    /\blvg\b/i,
    /rare\s*atom/i,
    /\bra\b/i,
    /steel\s*helmet/i,
    /wings\s*up/i,
    /\bfaze\b|faze\s*clan/i,
    /bc\.?\s*game|\bbcg\b/i,
    /vitality/i,
    /\bspirit\b|team\s*spirit/i,
    /natus\s*vincere|\bnavi\b/i,
    /\bg2\b|g2\s*esports/i,
    /\bmouz\b|mousesports/i,
    /\bfalcons\b/i,
    /\bfuria\b/i,
    /mongolz/i,
    /\baurora\b/i,
    /\bliquid\b/i,
    /astralis/i,
    /virtus\.?\s*pro/i,
    /\bheroic\b/i,
    /eternal\s*fire/i,
    /ninjas\s*in\s*pyjamas|\bnip\b/i,
    /\bfnatic\b/i,
    /complexity|3dmax|gamerlegion|\bmibr\b|\bpain\b|imperial|flyquest|betboom|parivision|100\s*thieves|cloud9/i,
  ];

  function shouldShowCs2Match(match) {
    if (match.category !== "cs2") return true;
    if (isMatchFollowedByTeam(match)) return true;
    const names = [match.home?.name, match.home?.en, match.away?.name, match.away?.en, match.title]
      .filter(Boolean)
      .join(" ");
    if (CS2_WATCHED_TEAM_PATTERNS.some((re) => re.test(names))) return true;
    const tier = String(match.tier || "").trim().toUpperCase();
    return tier === "S" || tier === "A";
  }

  function getMatchTeamKey(match, side) {
    if (!match || match.is_tournament_preview) return "";
    if (match.category !== "football" && match.category !== "cs2" && match.category !== "badminton") return "";
    const team = match[side];
    if (!team) return "";
    if (team.key) return team.key;
    let cleaned = String(team.name || team.en || "")
      .trim()
      .replace(/\s+/g, " ")
      .toLowerCase();
    if (!cleaned || cleaned === "tbd" || cleaned === "待定" || cleaned === "具体对阵待开赛公布") return "";
    if (match.category === "cs2" && CS2_TEAM_CANONICAL_MAP[cleaned]) {
      cleaned = CS2_TEAM_CANONICAL_MAP[cleaned];
    }
    if (match.category === "badminton") {
      const parts = cleaned
        .split(/\s*\/\s*/)
        .map((p) =>
          p
            .normalize("NFKD")
            .replace(/[\u0300-\u036f]/g, "")
            .replace(/[^a-z0-9\u4e00-\u9fff]+/g, " ")
            .trim()
            .split(/\s+/)
            .sort()
            .join("")
        )
        .filter(Boolean)
        .sort();
      return parts.length ? `badminton:${parts.join("+")}` : "";
    }
    return `${match.category}:${cleaned}`;
  }

  function isMatchFollowedByTeam(match) {
    if (state.followedTeams.size === 0) return false;
    const hk = getMatchTeamKey(match, "home");
    const ak = getMatchTeamKey(match, "away");
    return Boolean((hk && state.followedTeams.has(hk)) || (ak && state.followedTeams.has(ak)));
  }

  function isMatchInFavorites(match) {
    return state.favorites.has(match.id) || isMatchFollowedByTeam(match);
  }

  function buildTeamsIndex(rawTeams, matches) {
    const map = new Map();
    const list = [];

    const addOrMerge = (t) => {
      if (!t || !t.key) return;
      if (!map.has(t.key)) {
        const entry = {
          key: t.key,
          category: t.category || "football",
          sub_category: t.sub_category || "",
          league: t.league || "",
          leagues: Array.isArray(t.leagues) && t.leagues.length ? [...t.leagues] : t.league ? [t.league] : [],
          rank: typeof t.rank === "number" ? t.rank : null,
          country: t.country || "",
          name: t.name || t.en || "",
          en: t.en || t.name || "",
          aliases: Array.isArray(t.aliases) ? [...t.aliases] : [],
          logo: t.logo || "",
        };
        map.set(entry.key, entry);
        list.push(entry);
      } else {
        const existing = map.get(t.key);
        if (!existing.logo && t.logo) existing.logo = t.logo;
        if (t.league && !existing.leagues.includes(t.league)) existing.leagues.push(t.league);
        if (typeof t.rank === "number" && (existing.rank === null || t.rank < existing.rank)) {
          existing.rank = t.rank;
        }
        if (!existing.country && t.country) existing.country = t.country;
      }
    };

    if (Array.isArray(rawTeams)) {
      rawTeams.forEach(addOrMerge);
    }

    // 兜底：若比赛中有未出现在 teams 目录中的球队/选手（例如旧缓存），自动补全
    for (const m of matches) {
      if (m.category !== "football" && m.category !== "cs2" && m.category !== "badminton") continue;
      if (m.is_tournament_preview) continue;
      for (const side of ["home", "away"]) {
        const key = getMatchTeamKey(m, side);
        if (!key || map.has(key)) continue;
        const t = m[side];
        addOrMerge({
          key,
          category: m.category,
          sub_category: m.category === "cs2" ? "cs2" : m.sub_category || "",
          league: m.category === "cs2" ? "CS2" : m.league || "",
          leagues: [m.category === "cs2" ? "CS2" : m.league || ""],
          name: t.name || t.en,
          en: t.en || t.name,
          aliases: [],
          logo: t.logo || "",
        });
      }
    }

    state.teams = list;
    state.teamsByKey = map;
  }

  function getUpcomingMatchCountForTeam(teamKey, nowMs) {
    let count = 0;
    for (const m of state.matches) {
      if (!shouldShowCs2Match(m)) continue;
      if (getEffectiveStatus(m, nowMs) === "finished") continue;
      if (getMatchTeamKey(m, "home") === teamKey || getMatchTeamKey(m, "away") === teamKey) {
        count += 1;
      }
    }
    return count;
  }

  function scoreTeamSearchMatch(team, rawQuery) {
    const q = normalizeSearchText(rawQuery);
    if (!q) return 1;
    const qNoSpace = q.replace(/\s+/g, "");
    const qTokens = q.split(/\s+/).filter(Boolean);
    const candidates = [
      team.name,
      team.en,
      ...(team.aliases || []),
    ]
      .filter(Boolean)
      .map((s) => normalizeSearchText(s));

    let best = 0;
    for (const c of candidates) {
      const cNoSpace = c.replace(/\s+/g, "");
      if (c === q || cNoSpace === qNoSpace) best = Math.max(best, 100);
      else if (c.startsWith(q) || cNoSpace.startsWith(qNoSpace)) best = Math.max(best, 80);
      else if (c.includes(q) || cNoSpace.includes(qNoSpace)) best = Math.max(best, 60);
      else if (qTokens.length >= 2 && qTokens.every((tk) => c.includes(tk))) {
        // 兼容姓名颠倒或双打拆词搜索（如 "yuqi shi" 匹配 "shi yu qi"）
        best = Math.max(best, 65);
      }
    }
    if (best === 0) {
      const leagueText = normalizeSearchText([team.league, team.country, ...(team.leagues || [])].join(" "));
      if (leagueText.includes(q)) best = 25;
    }
    return best;
  }

  function toggleFollowTeam(teamKey) {
    if (!teamKey) return;
    if (state.followedTeams.has(teamKey)) {
      state.followedTeams.delete(teamKey);
    } else {
      state.followedTeams.add(teamKey);
    }
    saveFollowedTeams();
    render();
    if (!els.teamModal.classList.contains("hidden")) {
      renderTeamModal();
    }
  }

  function selectTeamFilter(teamKey) {
    if (!teamKey) {
      state.selectedTeamKey = null;
    } else {
      state.selectedTeamKey = state.selectedTeamKey === teamKey ? null : teamKey;
    }
    if (state.selectedTeamKey) {
      // 切换单队视图时清空文本搜索，避免双重条件导致误空；同时确保不会因切在羽毛球/CS2 tab 屏蔽足球队
      state.search = "";
      els.searchInput.value = "";
      const team = state.teamsByKey.get(state.selectedTeamKey);
      if (team && state.category !== "all" && state.category !== team.category) {
        setCategory("all", false);
      }
      if (state.footballSub !== "all") {
        setFootballSub("all", false);
      }
    }
    render();
  }

  // 加载与保存收藏/关注球队/主题
  function loadPrefs() {
    try {
      const savedFavs = JSON.parse(localStorage.getItem(FAV_STORAGE_KEY) || "[]");
      if (Array.isArray(savedFavs)) state.favorites = new Set(savedFavs);
    } catch (_) {}

    try {
      const savedTeams = JSON.parse(localStorage.getItem(FOLLOWED_TEAMS_STORAGE_KEY) || "[]");
      if (Array.isArray(savedTeams)) state.followedTeams = new Set(savedTeams);
    } catch (_) {}

    const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "dark";
    applyTheme(savedTheme);

    // 首页进入时若用户已有关注球队或收藏比赛，默认直接展示「⭐ 关注」内容
    if (state.followedTeams.size > 0 || state.favorites.size > 0) {
      setCategory("favorites", false);
    } else {
      setCategory("all", false);
    }
  }

  function saveFavorites() {
    try {
      localStorage.setItem(FAV_STORAGE_KEY, JSON.stringify([...state.favorites]));
    } catch (_) {}
  }

  function saveFollowedTeams() {
    try {
      localStorage.setItem(FOLLOWED_TEAMS_STORAGE_KEY, JSON.stringify([...state.followedTeams]));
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

  function setCategory(cat, shouldRender = true) {
    state.category = cat;
    els.categoryTabs.forEach((b) => {
      const active = b.dataset.category === cat;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    const showFootballSubs = cat === "football" || cat === "all";
    els.footballSubRow.classList.toggle("hidden", !showFootballSubs);
    if (!showFootballSubs) {
      setFootballSub("all", false);
    }
    if (shouldRender) render();
  }

  function setFootballSub(sub, shouldRender = true) {
    state.footballSub = sub;
    els.footballSubBtns.forEach((b) => b.classList.toggle("active", b.dataset.sub === sub));
    if (shouldRender) render();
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
    const isAvatar = team.category === "badminton" || /\/players\/thumbnail\//.test(team.logo);
    return (
      `<span class="team-logo-wrap${isAvatar ? " is-avatar" : ""}">` +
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
    closeTeamPopover();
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

  function openTeamModal(defaultLeague = null) {
    closeCalPopover();
    closeTeamPopover();
    if (defaultLeague) {
      state.teamModalLeague = defaultLeague;
    } else if (state.category === "badminton") {
      state.teamModalLeague = "bwf_ms";
    } else if (state.category === "cs2") {
      state.teamModalLeague = "cs2";
    } else if (state.footballSub !== "all") {
      state.teamModalLeague = state.footballSub;
    } else {
      state.teamModalLeague = "all";
    }
    state.teamModalSearch = "";
    els.teamModalSearch.value = "";
    els.teamLeagueBtns.forEach((b) =>
      b.classList.toggle("active", b.dataset.league === state.teamModalLeague)
    );
    els.teamModal.classList.remove("hidden");
    renderTeamModal();
    setTimeout(() => els.teamModalSearch.focus(), 30);
  }

  function closeTeamModal() {
    els.teamModal.classList.add("hidden");
  }

  function renderTeamModal() {
    const nowMs = Date.now();
    const q = state.teamModalSearch.trim();
    els.teamModalFollowedCount.textContent = `已关注 ${state.followedTeams.size} 项`;

    let list = state.teams.filter((t) => {
      if (state.teamModalLeague === "followed") {
        if (!state.followedTeams.has(t.key)) return false;
      } else if (state.teamModalLeague === "ucl") {
        if (t.sub_category !== "ucl" && !(t.leagues || []).includes("欧冠")) return false;
      } else if (state.teamModalLeague !== "all") {
        if (t.sub_category !== state.teamModalLeague) return false;
      }

      if (q) {
        return scoreTeamSearchMatch(t, q) > 0;
      }
      return true;
    });

    if (q) {
      list = list
        .map((t) => ({ team: t, score: scoreTeamSearchMatch(t, q) }))
        .sort((a, b) => {
          if (b.score !== a.score) return b.score - a.score;
          const aF = state.followedTeams.has(a.team.key) ? 1 : 0;
          const bF = state.followedTeams.has(b.team.key) ? 1 : 0;
          if (bF !== aF) return bF - aF;
          const aR = typeof a.team.rank === "number" ? a.team.rank : 999;
          const bR = typeof b.team.rank === "number" ? b.team.rank : 999;
          return aR - bR;
        })
        .map((x) => x.team);
    }

    if (list.length === 0) {
      const emptyFollowList =
        state.teamModalLeague === "followed" && !q && state.followedTeams.size === 0;
      els.teamModalGrid.innerHTML = `
        <div class="empty-state" style="grid-column:1/-1;padding:28px 12px;">
          <p>${emptyFollowList ? "你还没有关注任何球队或选手" : "没有找到匹配的球队或选手"}</p>
          <p style="margin-top:6px;font-size:0.78rem;">试试输入中文名、英文名、绰号或音译（如 皇马、石宇奇、安洗莹、安赛龙、梁王、小蜜蜂）</p>
        </div>
      `;
      return;
    }

    els.teamModalGrid.innerHTML = list
      .map((t) => {
        const isFollowing = state.followedTeams.has(t.key);
        const upcomingCount = getUpcomingMatchCountForTeam(t.key, nowMs);
        const leagueLabel = (t.leagues || []).join(" / ") || t.league;
        const rankBadge = t.category === "badminton" && typeof t.rank === "number" && t.rank <= 50 ? ` #${t.rank}` : "";
        const countryPart = t.category === "badminton" && t.country ? ` · ${t.country}` : "";
        const upcomingPart = upcomingCount > 0 ? ` · 近期 ${upcomingCount} 场` : "";
        const subText = `${leagueLabel}${rankBadge}${countryPart}${upcomingPart}`;
        return `
          <div class="team-picker-card ${isFollowing ? "following" : ""}">
            <div class="team-picker-info" data-select-team="${escapeHtml(t.key)}" title="点击查看 ${escapeHtml(t.name)} 的全部赛程">
              ${teamIconHtml(t)}
              <div class="team-picker-text">
                <span class="team-picker-name">${escapeHtml(t.name)}</span>
                <span class="team-picker-sub">${escapeHtml(subText)}</span>
              </div>
            </div>
            <button
              class="team-follow-btn ${isFollowing ? "following" : ""}"
              data-follow-team="${escapeHtml(t.key)}"
              type="button"
            >
              ${isFollowing ? "★ 已关注" : "＋ 关注"}
            </button>
          </div>
        `;
      })
      .join("");
  }

  function positionPopover(popoverEl, anchorEl) {
    const rect = anchorEl.getBoundingClientRect();
    const popW = popoverEl.offsetWidth || 228;
    const popH = popoverEl.offsetHeight || 130;
    let left = rect.left;
    if (left + popW > window.innerWidth - 10) left = window.innerWidth - popW - 10;
    if (left < 10) left = 10;

    let top = rect.bottom + 6;
    if (top + popH > window.innerHeight - 10) {
      top = Math.max(10, rect.top - popH - 6);
    }
    popoverEl.style.left = `${left}px`;
    popoverEl.style.top = `${top}px`;
  }

  function openTeamPopover(teamKey, anchorEl) {
    closeCalPopover();
    const team = state.teamsByKey.get(teamKey);
    const displayName = team?.name || teamKey.replace(/^[^:]+:/, "");
    const isFollowing = state.followedTeams.has(teamKey);
    const isSelected = state.selectedTeamKey === teamKey;

    state.activeTeamPopoverKey = teamKey;
    els.teamPopTitle.textContent = team?.league ? `${displayName} · ${team.league}` : displayName;
    els.teamPopFollowBtn.textContent = isFollowing
      ? `★ 取消关注「${displayName}」`
      : `☆ 关注「${displayName}」（自动追踪全部赛程）`;
    els.teamPopFilterBtn.textContent = isSelected
      ? `✕ 取消仅看「${displayName}」`
      : `🔍 只看「${displayName}」的赛程`;

    els.teamActionPopover.classList.remove("hidden");
    positionPopover(els.teamActionPopover, anchorEl);
  }

  function closeTeamPopover() {
    state.activeTeamPopoverKey = null;
    els.teamActionPopover.classList.add("hidden");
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
    closeTeamPopover();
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

  function renderFollowedTeamsBar() {
    const keys = [...state.followedTeams];
    if (keys.length === 0) {
      state.followedTeamsExpanded = false;
      els.followedTeamsToggle.classList.add("hidden");
      els.followedTeamsToggle.classList.remove("expanded");
      els.followedTeamsToggle.setAttribute("aria-expanded", "false");
      els.followedEmptyHint.classList.remove("hidden");
      els.followedTeamsList.classList.add("hidden");
      els.followedTeamsList.innerHTML = "";
      return;
    }

    els.followedEmptyHint.classList.add("hidden");
    els.followedTeamsToggle.classList.remove("hidden");
    els.followedTeamsToggle.classList.toggle("expanded", state.followedTeamsExpanded);
    els.followedTeamsToggle.setAttribute("aria-expanded", state.followedTeamsExpanded ? "true" : "false");
    els.followedToggleText.textContent = state.followedTeamsExpanded
      ? `⭐ 已关注 ${keys.length} 项 · 点击收起`
      : `⭐ 已关注 ${keys.length} 项 · 点击展开`;

    els.followedTeamsList.classList.toggle("hidden", !state.followedTeamsExpanded);

    if (!state.followedTeamsExpanded) {
      return;
    }

    els.followedTeamsList.innerHTML = keys
      .map((key) => {
        const team = state.teamsByKey.get(key) || {
          key,
          name: key.replace(/^[^:]+:/, ""),
          en: "",
          logo: "",
        };
        const isActive = state.selectedTeamKey === key;
        return `
          <span class="followed-team-chip ${isActive ? "active" : ""}">
            <button
              class="followed-team-select"
              data-select-team="${escapeHtml(key)}"
              type="button"
              title="点击只看 ${escapeHtml(team.name)} 赛程"
            >
              ${teamIconHtml(team)}
              <span>${escapeHtml(team.name)}</span>
            </button>
            <button
              class="followed-team-remove"
              data-unfollow-team="${escapeHtml(key)}"
              type="button"
              aria-label="取消关注 ${escapeHtml(team.name)}"
              title="取消关注"
            >✕</button>
          </span>
        `;
      })
      .join("");
  }

  function renderSearchTeamSuggestions(nowMs) {
    const q = state.search.trim();
    if (!q || state.teams.length === 0) {
      els.searchTeamSuggestions.classList.add("hidden");
      els.searchTeamSuggestions.innerHTML = "";
      return;
    }

    const matched = state.teams
      .map((t) => ({ team: t, score: scoreTeamSearchMatch(t, q) }))
      .filter((x) => x.score >= 60)
      .sort((a, b) => {
        if (b.score !== a.score) return b.score - a.score;
        const aF = state.followedTeams.has(a.team.key) ? 1 : 0;
        const bF = state.followedTeams.has(b.team.key) ? 1 : 0;
        return bF - aF;
      })
      .slice(0, 6);

    if (matched.length === 0) {
      els.searchTeamSuggestions.classList.add("hidden");
      els.searchTeamSuggestions.innerHTML = "";
      return;
    }

    const pillsHtml = matched
      .map(({ team }) => {
        const isFollowing = state.followedTeams.has(team.key);
        const upcoming = getUpcomingMatchCountForTeam(team.key, nowMs);
        return `
          <div class="suggestion-team-pill">
            <button
              class="suggestion-team-main"
              data-select-team="${escapeHtml(team.key)}"
              type="button"
              title="只看 ${escapeHtml(team.name)} 赛程"
            >
              ${teamIconHtml(team)}
              <span>${escapeHtml(team.name)}</span>
              <span class="suggestion-team-meta">${escapeHtml(team.league)}${upcoming > 0 ? ` · ${upcoming}场` : ""}</span>
            </button>
            <button
              class="team-follow-btn ${isFollowing ? "following" : ""}"
              data-follow-team="${escapeHtml(team.key)}"
              type="button"
            >
              ${isFollowing ? "★ 已关注" : "＋ 关注"}
            </button>
          </div>
        `;
      })
      .join("");

    els.searchTeamSuggestions.innerHTML = `
      <span class="suggestion-label">匹配球队/选手：</span>
      ${pillsHtml}
    `;
    els.searchTeamSuggestions.classList.remove("hidden");
  }

  // 根据时间范围、选中球队与搜索词筛选的基础集合（用于顶部各分类角标统计）
  function filterByRangeAndSearch(list, nowMs, todayBjt) {
    const q = normalizeSearchText(state.search);
    const qNoSpace = q.replace(/\s+/g, "");
    return list.filter((m) => {
      if (!shouldShowCs2Match(m)) return false;
      const effStatus = getEffectiveStatus(m, nowMs);
      const diff = dateDiffDays(m.date_bjt, todayBjt);

      if (state.range === "upcoming" && effStatus === "finished") return false;
      if (state.range === "today" && diff !== 0) return false;
      if (state.range === "3d" && (diff < 0 || diff > 2)) return false;
      if (state.range === "7d" && (diff < 0 || diff > 6)) return false;

      if (state.highlightOnly && !m.highlight) return false;

      const hk = getMatchTeamKey(m, "home");
      const ak = getMatchTeamKey(m, "away");

      if (state.selectedTeamKey) {
        if (hk !== state.selectedTeamKey && ak !== state.selectedTeamKey) return false;
      }

      if (q) {
        const homeAliases = state.teamsByKey.get(hk)?.aliases || [];
        const awayAliases = state.teamsByKey.get(ak)?.aliases || [];
        const hay = normalizeSearchText(
          [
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
            ...homeAliases,
            ...awayAliases,
          ]
            .filter(Boolean)
            .join(" ")
        );
        if (!hay.includes(q) && !hay.replace(/\s+/g, "").includes(qNoSpace)) return false;
      }

      return true;
    });
  }

  function getMergedFinishedMatches(nowMs) {
    const byId = new Map();
    const pushIfFinished = (m) => {
      if (!m || m.is_tournament_preview) return;
      if (!shouldShowCs2Match(m)) return;
      const effStatus = getEffectiveStatus(m, nowMs);
      if (effStatus !== "finished" || !m.score) return;
      if (!byId.has(m.id)) byId.set(m.id, m);
    };

    (state.finishedMatches || []).forEach(pushIfFinished);
    (state.matches || []).forEach(pushIfFinished);

    return [...byId.values()].sort((a, b) =>
      (b.start_time_utc || "").localeCompare(a.start_time_utc || "")
    );
  }

  function parseScorePair(scoreStr) {
    const m = String(scoreStr || "").match(/^\s*(\d+)\s*[-:]\s*(\d+)\s*$/);
    if (!m) return null;
    return [Number(m[1]), Number(m[2])];
  }

  function renderFinishedPanel(nowMs) {
    const allFinished = getMergedFinishedMatches(nowMs);
    const displayCount = Math.min(allFinished.length, 10);
    els.finishedCountBadge.textContent = displayCount;
    els.finishedToggleBtn.classList.toggle("expanded", state.finishedPanelOpen);
    els.finishedToggleBtn.setAttribute("aria-expanded", state.finishedPanelOpen ? "true" : "false");
    els.finishedPanel.classList.toggle("hidden", !state.finishedPanelOpen);

    if (!state.finishedPanelOpen) return;

    els.finishedScopeBtns.forEach((b) =>
      b.classList.toggle("active", b.dataset.finishedScope === state.finishedScope)
    );

    const scoped =
      state.finishedScope === "followed"
        ? allFinished.filter((m) => isMatchInFavorites(m))
        : allFinished;
    const recent10 = scoped.slice(0, 10);

    if (recent10.length === 0) {
      els.finishedList.innerHTML = `
        <div class="empty-state" style="padding:24px 12px;">
          <p>${state.finishedScope === "followed" ? "近期暂无已关注球队的完赛记录" : "暂无近期已完赛赛果"}</p>
        </div>
      `;
      return;
    }

    const catIconMap = { football: "⚽", badminton: "🏸", cs2: "🎮" };

    els.finishedList.innerHTML = recent10
      .map((m) => {
        const reviewLinks = Array.isArray(m.review_links)
          ? m.review_links.filter((lk) => lk && lk.url)
          : [];
        const primaryUrl = reviewLinks[0]?.url || "";
        const scorePair = parseScorePair(m.score);
        const homeClass =
          scorePair && scorePair[0] !== scorePair[1]
            ? scorePair[0] > scorePair[1]
              ? "finished-team-winner"
              : "finished-team-loser"
            : "";
        const awayClass =
          scorePair && scorePair[0] !== scorePair[1]
            ? scorePair[1] > scorePair[0]
              ? "finished-team-winner"
              : "finished-team-loser"
            : "";

        const shortDate = (m.start_time_bjt || "").slice(5) || `${m.date_bjt || ""} ${m.time_bjt || ""}`.trim();
        const catIcon = catIconMap[m.category] || "🏁";
        const isTeamFollowed = isMatchFollowedByTeam(m);

        const matchupInner = `
          <span class="team-inline ${homeClass}">${teamIconHtml(m.home)}<span class="finished-team-name">${escapeHtml(m.home?.name || "")}</span></span>
          <span class="finished-score-pill">${escapeHtml(m.score)}</span>
          <span class="team-inline ${awayClass}">${teamIconHtml(m.away)}<span class="finished-team-name">${escapeHtml(m.away?.name || "")}</span></span>
        `;

        const matchupBlock = primaryUrl
          ? `<a class="finished-match-link" href="${escapeHtml(primaryUrl)}" target="_blank" rel="noopener noreferrer" title="前往 ${escapeHtml(reviewLinks[0].label)}">${matchupInner}</a>`
          : `<div class="finished-match-link">${matchupInner}</div>`;

        const linksHtml = reviewLinks
          .slice(0, 3)
          .map(
            (lk, idx) =>
              `<a class="review-link-btn ${idx === 0 ? "primary" : ""}" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener noreferrer">${idx === 0 ? "💬" : "🔗"} ${escapeHtml(lk.label)}</a>`
          )
          .join("");

        return `
          <article class="finished-item cat-${escapeHtml(m.category)}">
            <div class="finished-time-col">
              <div class="finished-league-row">
                <span class="sport-tag ${escapeHtml(m.category)}">${catIcon} ${escapeHtml(m.league)}</span>
                ${isTeamFollowed ? `<span class="followed-match-badge">⭐</span>` : ""}
              </div>
              <span>${escapeHtml(shortDate)}</span>
            </div>
            ${matchupBlock}
            <div class="finished-review-links">${linksHtml}</div>
          </article>
        `;
      })
      .join("");
  }

  function render() {
    const nowMs = Date.now();
    const todayBjt = toBjtParts(new Date(nowMs)).dateStr;

    renderFollowedTeamsBar();
    renderSearchTeamSuggestions(nowMs);
    renderFinishedPanel(nowMs);

    // 1. 计算当前时间/搜索条件下的各分类计数
    const baseFiltered = filterByRangeAndSearch(state.matches, nowMs, todayBjt);
    els.countAll.textContent = baseFiltered.length;
    els.countFootball.textContent = baseFiltered.filter((m) => m.category === "football").length;
    els.countBadminton.textContent = baseFiltered.filter((m) => m.category === "badminton").length;
    els.countCs2.textContent = baseFiltered.filter((m) => m.category === "cs2").length;
    els.countFav.textContent = baseFiltered.filter((m) => isMatchInFavorites(m)).length;

    // 足球子标签显示逻辑
    const showFootballSubs = state.category === "football" || state.category === "all";
    els.footballSubRow.classList.toggle("hidden", !showFootballSubs);

    // 2. 按选中类别过滤
    let visible = baseFiltered.filter((m) => {
      if (state.category === "favorites") return isMatchInFavorites(m);
      if (state.category !== "all" && m.category !== state.category) return false;
      if (showFootballSubs && state.footballSub !== "all") {
        if (m.category !== "football") return false;
        return m.sub_category === state.footballSub;
      }
      return true;
    });

    // 3. 严格按中国北京时间升序排序
    visible.sort((a, b) => (a.start_time_utc || "").localeCompare(b.start_time_utc || ""));

    const liveCount = visible.filter((m) => getEffectiveStatus(m, nowMs) === "live").length;
    els.resultSummary.textContent =
      `当前显示 ${visible.length} 场比赛` + (liveCount > 0 ? ` · ${liveCount} 场进行中` : "");

    // 单队筛选横幅
    let activeTeamBannerHtml = "";
    if (state.selectedTeamKey) {
      const team = state.teamsByKey.get(state.selectedTeamKey) || {
        key: state.selectedTeamKey,
        name: state.selectedTeamKey.replace(/^[^:]+:/, ""),
        league: "",
        logo: "",
      };
      const isFollowing = state.followedTeams.has(state.selectedTeamKey);
      activeTeamBannerHtml = `
        <div class="active-team-banner">
          <div class="active-team-banner-left">
            ${teamIconHtml(team)}
            <strong>${escapeHtml(team.name)}</strong>
            ${team.leagues?.length ? `<span class="league-name">(${escapeHtml(team.leagues.join(" / "))})</span>` : ""}
            <span class="round-tag">· 当前仅显示该队赛程</span>
          </div>
          <div class="active-team-banner-actions">
            <button
              class="team-follow-btn ${isFollowing ? "following" : ""}"
              data-follow-team="${escapeHtml(state.selectedTeamKey)}"
              type="button"
            >
              ${isFollowing ? "★ 已关注该队" : "＋ 关注该队"}
            </button>
            <button class="mini-btn" data-clear-team-filter="1" type="button">✕ 显示全部球队</button>
          </div>
        </div>
      `;
    }

    if (visible.length === 0) {
      const isEmptyFav =
        state.category === "favorites" &&
        state.followedTeams.size === 0 &&
        state.favorites.size === 0;
      els.scheduleRoot.innerHTML = `
        ${activeTeamBannerHtml}
        <div class="empty-state">
          <p>${isEmptyFav ? "你还没有关注任何球队或收藏单场比赛" : "当前筛选条件下暂无比赛"}</p>
          <p style="margin-top:6px;font-size:0.82rem;">
            ${
              isEmptyFav
                ? "点击下方按钮搜索并关注你喜欢的五大联赛 / 欧冠 / CS2 战队，赛程会自动汇总到这里"
                : "可尝试切换“时间范围”为“全部”或清空搜索/球队筛选"
            }
          </p>
          ${
            isEmptyFav
              ? `<button class="empty-cta-btn" data-open-team-modal="1" type="button">＋ 搜索并关注球队</button>`
              : ""
          }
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
    if (activeTeamBannerHtml) htmlParts.push(activeTeamBannerHtml);

    for (const [dateStr, items] of groups.entries()) {
      const heading = formatDayHeading(dateStr, todayBjt);
      const cardsHtml = items
        .map((m) => {
          const effStatus = getEffectiveStatus(m, nowMs);
          const countdown = formatCountdown(m, nowMs, effStatus);
          const isFavMatch = state.favorites.has(m.id);
          const homeKey = getMatchTeamKey(m, "home");
          const awayKey = getMatchTeamKey(m, "away");
          const isHomeFollowed = Boolean(homeKey && state.followedTeams.has(homeKey));
          const isAwayFollowed = Boolean(awayKey && state.followedTeams.has(awayKey));
          const isTeamFollowedMatch = isHomeFollowed || isAwayFollowed;
          const catLabel = categoryNameMap[m.category] || m.category;
          const timeDisplay = m.is_tournament_preview ? "赛事日" : escapeHtml(m.time_bjt || "--:--");

          const homeIcon = teamIconHtml(m.home);
          const awayIcon = teamIconHtml(m.away);

          const renderTeamInline = (team, iconHtml, teamKey, isFollowed) => {
            if (!teamKey) {
              return `<span class="team-inline">${iconHtml}<span>${escapeHtml(team?.name || "")}</span></span>`;
            }
            return `
              <span
                class="team-inline team-actionable ${isFollowed ? "is-followed" : ""}"
                data-team-key="${escapeHtml(teamKey)}"
                title="点击关注或筛选 ${escapeHtml(team?.name || "")}"
              >
                ${iconHtml}
                <span>${escapeHtml(team?.name || "")}</span>
                ${isFollowed ? `<span class="team-inline-star" aria-label="已关注球队">★</span>` : ""}
              </span>
            `;
          };

          const matchupHtml = m.is_tournament_preview
            ? `<div class="matchup-row"><span>${escapeHtml(m.title)}</span></div>`
            : `<div class="matchup-row">
                ${renderTeamInline(m.home, homeIcon, homeKey, isHomeFollowed)}
                ${m.score ? `<span class="score-pill">${escapeHtml(m.score)}</span>` : `<span class="vs-sep">VS</span>`}
                ${renderTeamInline(m.away, awayIcon, awayKey, isAwayFollowed)}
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
                  ${isTeamFollowedMatch ? `<span class="followed-match-badge">${m.category === "badminton" ? "⭐ 关注选手" : "⭐ 关注球队"}</span>` : ""}
                  ${m.highlight ? `<span class="highlight-star" title="焦点赛事">★ 焦点</span>` : ""}
                </div>
                ${matchupHtml}
                ${extraPieces ? `<div class="extra-note">${escapeHtml(extraPieces)}</div>` : ""}
              </div>
              <div class="action-col">
                <div class="watch-links">${linksHtml}</div>
                <div class="util-actions">
                  <button class="mini-btn fav-toggle ${isFavMatch ? "favorited" : ""}" data-id="${escapeHtml(m.id)}" type="button" title="单独收藏本场比赛">
                    ${isFavMatch ? "★ 已收藏" : "☆ 收藏本场"}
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
      state.finishedMatches = Array.isArray(data.finished_matches) ? data.finished_matches : [];
      buildTeamsIndex(data.teams, state.matches);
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
        setCategory(btn.dataset.category, true);
      });
    });

    els.footballSubBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        setFootballSub(btn.dataset.sub, true);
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
      if (state.search.trim() && state.selectedTeamKey) {
        state.selectedTeamKey = null;
      }
      render();
    });

    els.refreshBtn.addEventListener("click", () => loadData(true));

    // 已完赛赛果面板交互
    els.finishedToggleBtn.addEventListener("click", () => {
      state.finishedPanelOpen = !state.finishedPanelOpen;
      renderFinishedPanel(Date.now());
    });
    els.finishedCloseBtn.addEventListener("click", () => {
      state.finishedPanelOpen = false;
      renderFinishedPanel(Date.now());
    });
    els.finishedScopeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.finishedScope = btn.dataset.finishedScope;
        renderFinishedPanel(Date.now());
      });
    });

    // 关注球队快捷栏事件
    els.openTeamModalBtn.addEventListener("click", () => openTeamModal());
    els.followedTeamsToggle.addEventListener("click", () => {
      state.followedTeamsExpanded = !state.followedTeamsExpanded;
      renderFollowedTeamsBar();
    });

    els.followedTeamsList.addEventListener("click", (e) => {
      const removeBtn = e.target.closest("[data-unfollow-team]");
      if (removeBtn) {
        const key = removeBtn.dataset.unfollowTeam;
        if (state.selectedTeamKey === key) state.selectedTeamKey = null;
        toggleFollowTeam(key);
        return;
      }
      const selectBtn = e.target.closest("[data-select-team]");
      if (selectBtn) {
        selectTeamFilter(selectBtn.dataset.selectTeam);
      }
    });

    // 搜索建议条事件
    els.searchTeamSuggestions.addEventListener("click", (e) => {
      const followBtn = e.target.closest("[data-follow-team]");
      if (followBtn) {
        toggleFollowTeam(followBtn.dataset.followTeam);
        return;
      }
      const selectBtn = e.target.closest("[data-select-team]");
      if (selectBtn) {
        selectTeamFilter(selectBtn.dataset.selectTeam);
      }
    });

    // 球队搜索弹窗事件
    els.teamModalCloseBtn.addEventListener("click", closeTeamModal);
    els.teamModal.addEventListener("click", (e) => {
      if (e.target === els.teamModal) closeTeamModal();
    });
    els.teamModalSearch.addEventListener("input", (e) => {
      state.teamModalSearch = e.target.value;
      if (state.teamModalSearch.trim() && state.teamModalLeague === "followed") {
        state.teamModalLeague = "all";
        els.teamLeagueBtns.forEach((b) => b.classList.toggle("active", b.dataset.league === "all"));
      }
      renderTeamModal();
    });
    els.teamLeagueBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        els.teamLeagueBtns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.teamModalLeague = btn.dataset.league;
        renderTeamModal();
      });
    });
    els.teamModalGrid.addEventListener("click", (e) => {
      const followBtn = e.target.closest("[data-follow-team]");
      if (followBtn) {
        toggleFollowTeam(followBtn.dataset.followTeam);
        return;
      }
      const selectEl = e.target.closest("[data-select-team]");
      if (selectEl) {
        const key = selectEl.dataset.selectTeam;
        closeTeamModal();
        state.selectedTeamKey = key;
        state.search = "";
        els.searchInput.value = "";
        const team = state.teamsByKey.get(key);
        if (team && state.category !== "all" && state.category !== team.category) {
          setCategory("all", false);
        }
        setFootballSub("all", false);
        render();
      }
    });

    // 比赛列表交互事件（单场收藏、加日历、点击球队快捷操作、横幅操作）
    els.scheduleRoot.addEventListener("click", (e) => {
      const openModalBtn = e.target.closest("[data-open-team-modal]");
      if (openModalBtn) {
        openTeamModal();
        return;
      }

      const clearTeamBtn = e.target.closest("[data-clear-team-filter]");
      if (clearTeamBtn) {
        selectTeamFilter(null);
        return;
      }

      const bannerFollowBtn = e.target.closest("[data-follow-team]");
      if (bannerFollowBtn) {
        toggleFollowTeam(bannerFollowBtn.dataset.followTeam);
        return;
      }

      const teamEl = e.target.closest(".team-actionable[data-team-key]");
      if (teamEl) {
        e.stopPropagation();
        const key = teamEl.dataset.teamKey;
        if (state.activeTeamPopoverKey === key) {
          closeTeamPopover();
          return;
        }
        openTeamPopover(key, teamEl);
        return;
      }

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

    // 球队快捷浮层事件
    els.teamPopFollowBtn.addEventListener("click", () => {
      const key = state.activeTeamPopoverKey;
      closeTeamPopover();
      if (key) toggleFollowTeam(key);
    });
    els.teamPopFilterBtn.addEventListener("click", () => {
      const key = state.activeTeamPopoverKey;
      closeTeamPopover();
      if (key) selectTeamFilter(key);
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
      if (!els.teamActionPopover.classList.contains("hidden") && !els.teamActionPopover.contains(e.target)) {
        closeTeamPopover();
      }
    });
    window.addEventListener(
      "scroll",
      () => {
        closeCalPopover();
        closeTeamPopover();
      },
      { passive: true }
    );
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeCalPopover();
        closeTeamPopover();
        closeSubscribeModal();
        closeTeamModal();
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
