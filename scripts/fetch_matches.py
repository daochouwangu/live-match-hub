#!/usr/bin/env python3
"""
Live Match Hub - 多项目比赛直播赛程采集脚本
纯 Python 3 标准库实现（零第三方依赖），聚合以下比赛赛程并统一输出 UTC 与中国北京时间（UTC+8）：
  1. 足球：英超（主力）、欧冠、西甲（巴萨 & 皇马）
     - 默认免费免 Key 源：FixtureDownload 公开赛程 JSON + ESPN 公开赛程（若可直连则自动增强实时状态）
     - 可选免费官方 API 源：FOOTBALL_DATA_API_KEY (football-data.org v4)
  2. 羽毛球：BWF 世界羽联公开赛事日历与每日具体场次时间
     - 默认免费免 Key 源：BWF 官方 extranet JSON API（低频限速抓取，保护目标服务）
  3. CS2：正在进行与即将开始的职业赛事
     - 默认免费免 Key 源：BO3.gg 公开 JSON API（含直播流链接与赛事评级）
     - 可选免费官方 API 源：PANDASCORE_API_TOKEN (PandaScore 免费套餐，含官方 streams_list)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# 时区常量
UTC = timezone.utc
BJT = timezone(timedelta(hours=8))

# 路径配置
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_FILE = DATA_DIR / "matches.json"

# 礼貌请求配置（克制频率，避免风控）
REQUEST_DELAY_SEC = 0.45
REQUEST_TIMEOUT_SEC = 15
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 常见足球球队中文名映射（英超 + 西甲巴萨/皇马 + 欧冠主要豪门）
FOOTBALL_TEAM_ZH: dict[str, str] = {
    # 英超
    "Arsenal": "阿森纳",
    "Aston Villa": "阿斯顿维拉",
    "AFC Bournemouth": "伯恩茅斯",
    "Bournemouth": "伯恩茅斯",
    "Brentford": "布伦特福德",
    "Brighton": "布莱顿",
    "Brighton & Hove Albion": "布莱顿",
    "Brighton and Hove Albion": "布莱顿",
    "Burnley": "伯恩利",
    "Chelsea": "切尔西",
    "Coventry": "考文垂",
    "Coventry City": "考文垂",
    "Crystal Palace": "水晶宫",
    "Everton": "埃弗顿",
    "Fulham": "富勒姆",
    "Hull": "赫尔城",
    "Hull City": "赫尔城",
    "Ipswich": "伊普斯维奇",
    "Ipswich Town": "伊普斯维奇",
    "Leeds": "利兹联",
    "Leeds United": "利兹联",
    "Leicester": "莱斯特城",
    "Leicester City": "莱斯特城",
    "Liverpool": "利物浦",
    "Luton": "卢顿",
    "Luton Town": "卢顿",
    "Man City": "曼城",
    "Manchester City": "曼城",
    "Man Utd": "曼联",
    "Manchester United": "曼联",
    "Middlesbrough": "米德尔斯堡",
    "Newcastle": "纽卡斯尔联",
    "Newcastle United": "纽卡斯尔联",
    "Norwich": "诺维奇",
    "Norwich City": "诺维奇",
    "Nott'm Forest": "诺丁汉森林",
    "Nottingham Forest": "诺丁汉森林",
    "Sheffield Utd": "谢菲尔德联",
    "Sheffield United": "谢菲尔德联",
    "Southampton": "南安普顿",
    "Spurs": "热刺",
    "Tottenham": "热刺",
    "Tottenham Hotspur": "热刺",
    "Sunderland": "桑德兰",
    "Watford": "沃特福德",
    "West Brom": "西布朗",
    "West Ham": "西汉姆联",
    "West Ham United": "西汉姆联",
    "Wolves": "狼队",
    "Wolverhampton Wanderers": "狼队",
    # 西甲重点及巴萨皇马常见对手
    "FC Barcelona": "巴塞罗那",
    "Barcelona": "巴塞罗那",
    "Real Madrid": "皇家马德里",
    "Real Madrid CF": "皇家马德里",
    "Atlético de Madrid": "马德里竞技",
    "Atlético Madrid": "马德里竞技",
    "Atletico Madrid": "马德里竞技",
    "Atleti": "马德里竞技",
    "Athletic Club": "毕尔巴鄂竞技",
    "Athletic Bilbao": "毕尔巴鄂竞技",
    "Real Sociedad": "皇家社会",
    "Villarreal": "比利亚雷亚尔",
    "Villarreal CF": "比利亚雷亚尔",
    "Real Betis": "皇家贝蒂斯",
    "Real Betis Balompié": "皇家贝蒂斯",
    "Sevilla": "塞维利亚",
    "Sevilla FC": "塞维利亚",
    "Valencia": "瓦伦西亚",
    "Valencia CF": "瓦伦西亚",
    "Girona": "赫罗纳",
    "Girona FC": "赫罗纳",
    "Getafe": "赫塔费",
    "Getafe CF": "赫塔费",
    "CA Osasuna": "奥萨苏纳",
    "Osasuna": "奥萨苏纳",
    "RC Celta": "塞尔塔",
    "Celta Vigo": "塞尔塔",
    "Rayo Vallecano": "巴列卡诺",
    "RCD Mallorca": "马略卡",
    "Mallorca": "马略卡",
    "RCD Espanyol": "西班牙人",
    "RCD Espanyol de Barcelona": "西班牙人",
    "Espanyol": "西班牙人",
    "Deportivo Alavés": "阿拉维斯",
    "Alavés": "阿拉维斯",
    "UD Las Palmas": "拉斯帕尔马斯",
    "Real Valladolid": "巴拉多利德",
    "CD Leganés": "莱加内斯",
    "Levante UD": "莱万特",
    "Elche CF": "埃尔切",
    "Málaga CF": "马拉加",
    "Málaga": "马拉加",
    "Real Oviedo": "奥维耶多",
    # 欧冠常见豪门及参赛队
    "Bayern München": "拜仁慕尼黑",
    "Bayern Munich": "拜仁慕尼黑",
    "FC Bayern München": "拜仁慕尼黑",
    "Borussia Dortmund": "多特蒙德",
    "B. Dortmund": "多特蒙德",
    "Bayer Leverkusen": "勒沃库森",
    "Bayer 04 Leverkusen": "勒沃库森",
    "RB Leipzig": "RB莱比锡",
    "Leipzig": "RB莱比锡",
    "VfB Stuttgart": "斯图加特",
    "Stuttgart": "斯图加特",
    "Eintracht Frankfurt": "法兰克福",
    "Paris Saint-Germain": "巴黎圣日耳曼",
    "Paris": "巴黎圣日耳曼",
    "PSG": "巴黎圣日耳曼",
    "AS Monaco": "摩纳哥",
    "Monaco": "摩纳哥",
    "Lille": "里尔",
    "LOSC Lille": "里尔",
    "Lens": "朗斯",
    "RC Lens": "朗斯",
    "Marseille": "马赛",
    "Olympique de Marseille": "马赛",
    "Inter": "国际米兰",
    "Inter Milan": "国际米兰",
    "FC Internazionale Milano": "国际米兰",
    "AC Milan": "AC米兰",
    "Milan": "AC米兰",
    "Juventus": "尤文图斯",
    "Atalanta": "亚特兰大",
    "Napoli": "那不勒斯",
    "SSC Napoli": "那不勒斯",
    "Bologna": "博洛尼亚",
    "AS Roma": "罗马",
    "Roma": "罗马",
    "Como": "科莫",
    "Como 1907": "科莫",
    "Benfica": "本菲卡",
    "SL Benfica": "本菲卡",
    "Sporting CP": "葡萄牙体育",
    "FC Porto": "波尔图",
    "Porto": "波尔图",
    "PSV": "埃因霍温",
    "PSV Eindhoven": "埃因霍温",
    "Feyenoord": "费耶诺德",
    "Ajax": "阿贾克斯",
    "Celtic": "凯尔特人",
    "Club Brugge": "布鲁日",
    "Shakhtar Donetsk": "顿涅茨克矿工",
    "Shakhtar": "顿涅茨克矿工",
    "Galatasaray": "加拉塔萨雷",
    "Fenerbahçe": "费内巴切",
    "Salzburg": "萨尔茨堡红牛",
    "RB Salzburg": "萨尔茨堡红牛",
    "LASK": "林茨",
    "Slavia Praha": "布拉格斯拉维亚",
    "Sparta Praha": "布拉格斯巴达",
    "S. Bratislava": "布拉迪斯拉发",
    "Slovan Bratislava": "布拉迪斯拉发",
    "Dinamo Zagreb": "萨格勒布迪纳摩",
    "Olympiacos": "奥林匹亚科斯",
    "AEK Athens": "雅典AEK",
    "Bodø/Glimt": "博德闪耀",
    "Viking": "维京",
    "Sabah": "萨巴赫",
}

# 足球队徽映射辅助：别名 -> luukhopman/football-logos 常见标准英文名
FOOTBALL_LOGO_ALIASES: dict[str, str] = {
    "man utd": "manchester united",
    "man city": "manchester city",
    "spurs": "tottenham hotspur",
    "nott'm forest": "nottingham forest",
    "wolves": "wolverhampton wanderers",
    "atleti": "atletico de madrid",
    "b. dortmund": "borussia dortmund",
    "paris": "paris saint germain",
    "psg": "paris saint germain",
    "inter": "inter milan",
    "bayern münchen": "bayern munich",
    "ipswich": "ipswich town",
    "leeds": "leeds united",
    "brighton": "brighton hove albion",
    "newcastle": "newcastle united",
    "west ham": "west ham united",
    "leicester": "leicester city",
    "porto": "fc porto",
    "roma": "as roma",
    "leipzig": "rb leipzig",
    "stuttgart": "vfb stuttgart",
    "lens": "rc lens",
    "lille": "losc lille",
    "como": "como 1907",
    "shakhtar": "shakhtar donetsk",
    "psv": "psv eindhoven",
    "rcd espanyol de barcelona": "rcd espanyol barcelona",
    "real betis": "real betis balompie",
    "slavia praha": "sk slavia prague",
}

# 已实测验证的官方队徽直链兜底（用于未收录在开源仓库中的部分升班马/球队）
FOOTBALL_LOGO_DIRECT: dict[str, str] = {
    "hull": "https://crests.football-data.org/322.png",
    "hull city": "https://crests.football-data.org/322.png",
    "coventry": "https://crests.football-data.org/1076.png",
    "coventry city": "https://crests.football-data.org/1076.png",
    "málaga cf": "https://crests.football-data.org/84.png",
    "málaga": "https://crests.football-data.org/84.png",
    "malaga cf": "https://crests.football-data.org/84.png",
}

_FOOTBALL_LOGO_INDEX_CACHE: tuple[dict[str, str], dict[str, str]] | None = None


def _norm_logo_strict(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _norm_logo_loose(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(
        r"\b(fc|cf|afc|sc|ud|cd|ca|rc|rcd|sl|ac|as|ss|ssc|sk|fk|bk|if|nk|ogc|osc|losc|rb|vfb|sv|tsg|fsv|bsc|sg|tsv|de|la|el|club|city|united|utd|town|albion|hotspur|wanderers|athletic|atletico)\b",
        " ",
        s,
    )
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def get_football_logo_index() -> tuple[dict[str, str], dict[str, str]]:
    """拉取一次 jsDelivr 开源队徽目录索引（1,700+ 支俱乐部透明 PNG）。"""
    global _FOOTBALL_LOGO_INDEX_CACHE
    if _FOOTBALL_LOGO_INDEX_CACHE is not None:
        return _FOOTBALL_LOGO_INDEX_CACHE

    by_strict: dict[str, str] = {}
    by_loose: dict[str, str] = {}
    try:
        log("加载开源足球队徽索引 (jsDelivr)")
        data = http_get_json("https://data.jsdelivr.com/v1/packages/gh/luukhopman/football-logos@master?structure=flat")
        pngs = [f["name"] for f in data.get("files", []) if isinstance(f, dict) and str(f.get("name", "")).endswith(".png")]
        # 优先使用 /logos/ 最新版队徽，其次 /history/
        pngs.sort(key=lambda p: (0 if p.startswith("/logos/") else 1, p))
        for path in pngs:
            stem = path.rsplit("/", 1)[-1][:-4]
            encoded_path = urllib.parse.quote(path, safe="/")
            url = f"https://cdn.jsdelivr.net/gh/luukhopman/football-logos@master{encoded_path}"
            by_strict.setdefault(_norm_logo_strict(stem), url)
            loose = _norm_logo_loose(stem)
            if loose:
                by_loose.setdefault(loose, url)
    except Exception as exc:
        log(f"队徽索引加载失败（将使用直链与前端文字徽章兜底）: {exc}")

    _FOOTBALL_LOGO_INDEX_CACHE = (by_strict, by_loose)
    return _FOOTBALL_LOGO_INDEX_CACHE


def resolve_football_logo(team_en: str) -> str:
    if not team_en:
        return ""
    low = team_en.strip().lower()
    if low in FOOTBALL_LOGO_DIRECT:
        return FOOTBALL_LOGO_DIRECT[low]

    by_strict, by_loose = get_football_logo_index()
    alias = FOOTBALL_LOGO_ALIASES.get(low, team_en)
    strict_key = _norm_logo_strict(alias)
    if strict_key in by_strict:
        return by_strict[strict_key]
    loose_key = _norm_logo_loose(alias)
    if loose_key and loose_key in by_loose:
        return by_loose[loose_key]
    return ""

BWF_EVENT_ZH = {
    "MS": "男单",
    "WS": "女单",
    "MD": "男双",
    "WD": "女双",
    "XD": "混双",
    "MT": "男团",
    "WT": "女团",
    "XT": "混团",
}

# 重点关注的羽毛球赛事级别关键词
BWF_MAJOR_KEYWORDS = (
    "world tour",
    "super 1000",
    "super 750",
    "super 500",
    "super 300",
    "super 100",
    "finals",
    "world championships",
    "thomas",
    "uber",
    "sudirman",
    "olympic",
    "asian games",
    "asia championships",
    "asia mixed team",
    "asia team",
    "all england",
    "china open",
    "china masters",
    "hong kong open",
    "malaysia open",
    "indonesia open",
    "japan open",
    "korea open",
    "india open",
    "singapore open",
    "denmark open",
    "french open",
)


def log(msg: str) -> None:
    print(f"[{datetime.now(BJT).strftime('%H:%M:%S')}] {msg}", file=sys.stderr)


def http_get_json(url: str, extra_headers: dict[str, str] | None = None) -> Any:
    headers = dict(DEFAULT_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def translate_football_team(name: str) -> str:
    if not name:
        return "待定"
    cleaned = name.strip()
    if cleaned in FOOTBALL_TEAM_ZH:
        return FOOTBALL_TEAM_ZH[cleaned]
    # 尝试去除常见后缀再匹配
    simplified = re.sub(r"\b(FC|CF|AFC|SC|UD|CD|CA|RC|RCD|SL)\b", "", cleaned).strip()
    if simplified in FOOTBALL_TEAM_ZH:
        return FOOTBALL_TEAM_ZH[simplified]
    return cleaned


def is_barca_or_real(team_name: str) -> bool:
    low = (team_name or "").lower()
    return ("barcelona" in low) or ("real madrid" in low)


def format_times(dt_utc: datetime) -> dict[str, str]:
    dt_utc = dt_utc.astimezone(UTC)
    dt_bjt = dt_utc.astimezone(BJT)
    return {
        "start_time_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "start_time_bjt": dt_bjt.strftime("%Y-%m-%d %H:%M"),
        "date_bjt": dt_bjt.strftime("%Y-%m-%d"),
        "time_bjt": dt_bjt.strftime("%H:%M"),
    }


def football_watch_links(sub_category: str, home_zh: str, away_zh: str) -> list[dict[str, str]]:
    query = urllib.parse.quote(f"{home_zh} {away_zh}")
    links: list[dict[str, str]] = []
    if sub_category == "epl":
        links.append({"label": "咪咕视频（英超）", "url": "https://www.miguvideo.com/p/home/16ed73096e0244d1ba1034d973a020fe"})
        links.append({"label": "爱奇艺体育", "url": f"https://sports.iqiyi.com/search?key={query}"})
    elif sub_category == "ucl":
        links.append({"label": "爱奇艺体育（欧冠）", "url": "https://sports.iqiyi.com/"})
        links.append({"label": "咪咕视频", "url": "https://www.miguvideo.com/p/home/16ed73096e0244d1ba1034d973a020fe"})
        links.append({"label": "央视频", "url": "https://www.yangshipin.cn/"})
    else:
        links.append({"label": "咪咕视频（西甲）", "url": "https://www.miguvideo.com/p/home/16ed73096e0244d1ba1034d973a020fe"})
        links.append({"label": "爱奇艺体育", "url": f"https://sports.iqiyi.com/search?key={query}"})
    return links


def determine_football_status(dt_utc: datetime, home_score: Any, away_score: Any, now_utc: datetime) -> str:
    if home_score is not None and away_score is not None:
        # 如果比赛开球超过 130 分钟且已有比分，视为已结束
        if now_utc >= dt_utc + timedelta(minutes=125):
            return "finished"
        if now_utc >= dt_utc:
            return "live"
    if dt_utc <= now_utc <= dt_utc + timedelta(minutes=115):
        return "live"
    if now_utc > dt_utc + timedelta(minutes=125):
        return "finished"
    return "upcoming"


def get_football_season_year(now_utc: datetime) -> int:
    # 欧洲足球赛季通常从 8 月跨越至次年 5 月
    return now_utc.year if now_utc.month >= 7 else now_utc.year - 1


def fetch_football_fixturedownload(now_utc: datetime, window_past_days: int = 2, window_future_days: int = 21) -> list[dict[str, Any]]:
    season = get_football_season_year(now_utc)
    feeds = [
        ("epl", "英超", f"https://fixturedownload.com/feed/json/epl-{season}", False),
        ("ucl", "欧冠", f"https://fixturedownload.com/feed/json/champions-league-{season}", False),
        ("laliga", "西甲 · 巴萨/皇马", f"https://fixturedownload.com/feed/json/la-liga-{season}", True),
    ]

    start_bound = now_utc - timedelta(days=window_past_days)
    end_bound = now_utc + timedelta(days=window_future_days)
    # 欧冠赛程间隔有时较长（如冬歇期到1月下旬），适当放宽欧冠和巴萨/皇马的预告窗口
    ucl_end_bound = now_utc + timedelta(days=45)

    matches: list[dict[str, Any]] = []
    for sub_cat, league_label, url, filter_barca_real in feeds:
        try:
            log(f"抓取足球数据: {league_label} ({url})")
            raw_list = http_get_json(url)
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"FixtureDownload {sub_cat} 获取失败: {exc}")
            continue

        if not isinstance(raw_list, list):
            continue

        upper_bound = ucl_end_bound if sub_cat in ("ucl", "laliga") else end_bound
        kept = 0
        for row in raw_list:
            date_str = row.get("DateUtc")
            home_en = (row.get("HomeTeam") or "").strip()
            away_en = (row.get("AwayTeam") or "").strip()
            if not date_str or not home_en or not away_en:
                continue

            if filter_barca_real and not (is_barca_or_real(home_en) or is_barca_or_real(away_en)):
                continue

            try:
                dt_utc = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=UTC)
            except ValueError:
                continue

            if not (start_bound <= dt_utc <= upper_bound):
                continue

            home_zh = translate_football_team(home_en)
            away_zh = translate_football_team(away_en)
            h_score = row.get("HomeTeamScore")
            a_score = row.get("AwayTeamScore")
            status = determine_football_status(dt_utc, h_score, a_score, now_utc)
            score_str = f"{h_score} - {a_score}" if (h_score is not None and a_score is not None) else None

            round_num = row.get("RoundNumber")
            round_label = f"第 {round_num} 轮" if round_num else ""
            highlight = (
                sub_cat == "ucl"
                or is_barca_or_real(home_en)
                or is_barca_or_real(away_en)
                or any(big in f"{home_en} {away_en}" for big in ("Arsenal", "Liverpool", "Man City", "Manchester City", "Chelsea", "Man Utd", "Manchester United", "Spurs", "Tottenham"))
            )

            tags = [league_label]
            if is_barca_or_real(home_en) or is_barca_or_real(away_en):
                if "Barcelona" in f"{home_en} {away_en}":
                    tags.append("巴萨")
                if "Real Madrid" in f"{home_en} {away_en}":
                    tags.append("皇马")

            times = format_times(dt_utc)
            matches.append({
                "id": f"fb-{sub_cat}-{season}-{row.get('MatchNumber', kept)}",
                "category": "football",
                "sub_category": sub_cat,
                "league": league_label,
                "round": round_label,
                "title": f"{home_zh} vs {away_zh}",
                "home": {"name": home_zh, "en": home_en, "logo": resolve_football_logo(home_en)},
                "away": {"name": away_zh, "en": away_en, "logo": resolve_football_logo(away_en)},
                "venue": row.get("Location") or "",
                "status": status,
                "score": score_str,
                "highlight": highlight,
                "tags": tags,
                "watch_links": football_watch_links(sub_cat, home_zh, away_zh),
                "source": "FixtureDownload",
                **times,
            })
            kept += 1
        log(f"  -> {league_label} 收录 {kept} 场")

    return matches


def fetch_football_data_org(api_key: str, now_utc: datetime) -> list[dict[str, Any]]:
    """可选官方免费 API: football-data.org v4（若配置 FOOTBALL_DATA_API_KEY 环境变量则启用）"""
    if not api_key:
        return []
    date_from = (now_utc - timedelta(days=2)).strftime("%Y-%m-%d")
    date_to = (now_utc + timedelta(days=21)).strftime("%Y-%m-%d")
    comps = [
        ("epl", "英超", "PL", False),
        ("ucl", "欧冠", "CL", False),
        ("laliga", "西甲 · 巴萨/皇马", "PD", True),
    ]
    status_map = {
        "IN_PLAY": "live",
        "PAUSED": "live",
        "LIVE": "live",
        "FINISHED": "finished",
        "SCHEDULED": "upcoming",
        "TIMED": "upcoming",
    }
    matches: list[dict[str, Any]] = []
    for sub_cat, league_label, code, filter_barca_real in comps:
        url = f"https://api.football-data.org/v4/competitions/{code}/matches?dateFrom={date_from}&dateTo={date_to}"
        try:
            log(f"抓取 football-data.org: {league_label}")
            data = http_get_json(url, {"X-Auth-Token": api_key})
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"football-data.org {code} 失败: {exc}")
            continue

        for m in data.get("matches", []):
            home_en = (m.get("homeTeam", {}).get("shortName") or m.get("homeTeam", {}).get("name") or "").strip()
            away_en = (m.get("awayTeam", {}).get("shortName") or m.get("awayTeam", {}).get("name") or "").strip()
            if not home_en or not away_en:
                continue
            if filter_barca_real and not (is_barca_or_real(home_en) or is_barca_or_real(away_en)):
                continue
            utc_str = m.get("utcDate")
            if not utc_str:
                continue
            try:
                dt_utc = datetime.fromisoformat(utc_str.replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                continue

            home_zh = translate_football_team(home_en)
            away_zh = translate_football_team(away_en)
            ft = m.get("score", {}).get("fullTime", {})
            h_s, a_s = ft.get("home"), ft.get("away")
            score_str = f"{h_s} - {a_s}" if (h_s is not None and a_s is not None) else None
            status = status_map.get(m.get("status", ""), "upcoming")
            matchday = m.get("matchday")

            tags = [league_label]
            if "barcelona" in f"{home_en} {away_en}".lower():
                tags.append("巴萨")
            if "real madrid" in f"{home_en} {away_en}".lower():
                tags.append("皇马")

            matches.append({
                "id": f"fb-fd-{m.get('id')}",
                "category": "football",
                "sub_category": sub_cat,
                "league": league_label,
                "round": f"第 {matchday} 轮" if matchday else "",
                "title": f"{home_zh} vs {away_zh}",
                "home": {"name": home_zh, "en": home_en, "logo": m.get("homeTeam", {}).get("crest", "")},
                "away": {"name": away_zh, "en": away_en, "logo": m.get("awayTeam", {}).get("crest", "")},
                "venue": "",
                "status": status,
                "score": score_str,
                "highlight": True,
                "tags": tags,
                "watch_links": football_watch_links(sub_cat, home_zh, away_zh),
                "source": "football-data.org",
                **format_times(dt_utc),
            })
    return matches


BWF_TOURNAMENT_ZH_HINTS: list[tuple[str, str]] = [
    ("world tour finals", "世界羽联巡回赛总决赛"),
    ("all england", "全英羽毛球公开赛"),
    ("malaysia open", "马来西亚羽毛球公开赛"),
    ("malaysia masters", "马来西亚羽毛球大师赛"),
    ("india open", "印度羽毛球公开赛"),
    ("indonesia open", "印尼羽毛球公开赛"),
    ("indonesia masters", "印尼羽毛球大师赛"),
    ("thailand masters", "泰国羽毛球大师赛"),
    ("thailand open", "泰国羽毛球公开赛"),
    ("china open", "中国羽毛球公开赛"),
    ("china masters", "中国羽毛球大师赛"),
    ("hong kong open", "中国香港羽毛球公开赛"),
    ("japan open", "日本羽毛球公开赛"),
    ("korea open", "韩国羽毛球公开赛"),
    ("singapore open", "新加坡羽毛球公开赛"),
    ("denmark open", "丹麦羽毛球公开赛"),
    ("french open", "法国羽毛球公开赛"),
    ("german open", "德国羽毛球公开赛"),
    ("swiss open", "瑞士羽毛球公开赛"),
    ("asia mixed team", "亚洲羽毛球混合团体锦标赛"),
    ("asia championships", "亚洲羽毛球锦标赛"),
    ("world championships", "世界羽毛球锦标赛"),
    ("sudirman cup", "苏迪曼杯"),
    ("thomas", "汤姆斯杯/尤伯杯"),
]


def translate_bwf_tournament(name: str) -> str:
    low = (name or "").lower()
    for kw, zh in BWF_TOURNAMENT_ZH_HINTS:
        if kw in low:
            return f"{zh}（{name}）"
    return name


def is_major_bwf_tournament(t: dict[str, Any]) -> bool:
    name = (t.get("name") or "").lower()
    cat = (t.get("category") or "").lower()
    if "para" in cat or "junior" in cat or "senior" in cat or "u17" in name or "u19" in name:
        return False
    combined = f"{name} {cat}"
    return any(kw in combined for kw in BWF_MAJOR_KEYWORDS)


def parse_bwf_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def bwf_player_names(team_obj: dict[str, Any] | None) -> tuple[str, str, str]:
    if not isinstance(team_obj, dict):
        return "待定", "", ""
    players = team_obj.get("players") or []
    names = [p.get("nameDisplay") or p.get("nameShort") or "" for p in players if isinstance(p, dict)]
    names = [n.strip() for n in names if n.strip()]
    country = (team_obj.get("countryCode") or "").strip()
    flag_url = (team_obj.get("countryFlagUrl") or "").strip()
    display = " / ".join(names) if names else (team_obj.get("teamName") or "待定")
    return display, country, flag_url


def bwf_watch_links(tmt_name: str, tmt_url: str | None = None) -> list[dict[str, str]]:
    links = [
        {"label": "BWF TV 官方直播 (YouTube)", "url": "https://www.youtube.com/@bwftv/streams"},
        {"label": "优酷体育（羽毛球）", "url": "https://sports.youku.com/"},
        {"label": "央视频（羽毛球）", "url": "https://www.yangshipin.cn/"},
    ]
    if tmt_url:
        links.append({"label": "BWF 官方赛程页", "url": tmt_url})
    return links


def fetch_badminton_bwf(now_utc: datetime) -> list[dict[str, Any]]:
    bwf_headers = {
        "Origin": "https://bwfworldtour.bwfbadminton.com",
        "Referer": "https://bwfworldtour.bwfbadminton.com/",
    }
    now_bjt = now_utc.astimezone(BJT)
    years = sorted({now_bjt.year, (now_bjt + timedelta(days=45)).year})

    tournaments: list[dict[str, Any]] = []
    for yr in years:
        url = f"https://extranet-lv.bwfbadminton.com/api/vue-grouped-year-tournaments?year={yr}"
        try:
            log(f"抓取 BWF {yr} 年赛事日历")
            cal = http_get_json(url, bwf_headers)
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"BWF 日历 {yr} 获取失败: {exc}")
            continue

        for month_block in cal.get("results", []):
            for t in month_block.get("tournaments", []):
                if is_major_bwf_tournament(t):
                    tournaments.append(t)

    matches: list[dict[str, Any]] = []
    today_date = now_bjt.date()
    active_window_start = today_date - timedelta(days=1)
    active_window_end = today_date + timedelta(days=3)
    upcoming_tmt_end = today_date + timedelta(days=65)

    active_tournaments: list[dict[str, Any]] = []
    upcoming_tournaments: list[dict[str, Any]] = []

    for t in tournaments:
        s_dt = parse_bwf_date(t.get("start_date"))
        e_dt = parse_bwf_date(t.get("end_date"))
        if not s_dt or not e_dt:
            continue
        s_d, e_d = s_dt.date(), e_dt.date()
        # 正在进行或未来 3 天内开赛的赛事 -> 拉取每日精确对阵时间
        if e_d >= active_window_start and s_d <= active_window_end:
            active_tournaments.append(t)
        elif today_date < s_d <= upcoming_tmt_end:
            upcoming_tournaments.append(t)

    # 1. 对正在进行/即将开打的重点赛事，克制地拉取今天和明天的精确场次时间
    for t in active_tournaments[:3]:
        code = t.get("code")
        tmt_name = (t.get("name") or "BWF 赛事").strip()
        cat = (t.get("category") or "BWF World Tour").replace("\n", " ").strip()
        tmt_url = t.get("url") or f"https://bwfworldtour.bwfbadminton.com/tournament/{t.get('id', '')}/"
        if not code:
            continue

        s_d = parse_bwf_date(t.get("start_date")).date()
        e_d = parse_bwf_date(t.get("end_date")).date()
        target_dates = [today_date + timedelta(days=offset) for offset in (0, 1, 2)]
        target_dates = [d for d in target_dates if s_d <= d <= e_d]

        fetched_any = False
        for d in target_dates[:2]:
            d_str = d.strftime("%Y-%m-%d")
            dm_url = (
                "https://extranet-lv.bwfbadminton.com/api/tournaments/day-matches"
                f"?tournamentCode={urllib.parse.quote(str(code))}&date={d_str}&order=0&court=0"
            )
            try:
                log(f"抓取 BWF 每日对阵: {tmt_name} ({d_str})")
                day_list = http_get_json(dm_url, bwf_headers)
                time.sleep(REQUEST_DELAY_SEC)
            except Exception as exc:
                log(f"BWF day-matches 失败 ({tmt_name} {d_str}): {exc}")
                continue

            if not isinstance(day_list, list):
                continue

            # 限制每赛事每天最多收录 30 场（优先 1/2 号直播球场）
            day_list_sorted = sorted(
                day_list,
                key=lambda x: (x.get("courtIndex") or 99, x.get("matchTimeUtc") or "9999"),
            )
            for m in day_list_sorted[:30]:
                utc_raw = m.get("matchTimeUtc")
                dt_utc = parse_bwf_date(utc_raw)
                if not dt_utc:
                    continue

                p1_name, p1_cc, p1_flag = bwf_player_names(m.get("team1"))
                p2_name, p2_cc, p2_flag = bwf_player_names(m.get("team2"))
                ev_code = (m.get("eventName") or "").strip().upper()
                ev_zh = BWF_EVENT_ZH.get(ev_code, ev_code or "单项")
                court = (m.get("courtName") or "").strip()
                rnd = (m.get("roundName") or "").strip()

                raw_status = (m.get("matchStatus") or "").upper()
                if raw_status == "F":
                    status = "finished"
                elif raw_status in ("L", "P", "I"):
                    status = "live"
                else:
                    status = "upcoming"

                # 格式化局分
                scores = m.get("score") or []
                score_parts = []
                for s in scores:
                    if isinstance(s, dict) and s.get("home") is not None and s.get("away") is not None:
                        score_parts.append(f"{s['home']}-{s['away']}")
                score_str = " / ".join(score_parts) if score_parts else None

                is_tv_court = court.lower() in ("court 1", "court 2", "tv court") or "1" in court
                has_chn = ("CHN" in (p1_cc, p2_cc))

                tags = [ev_zh]
                if court:
                    tags.append(court)
                if has_chn:
                    tags.append("国羽")

                matches.append({
                    "id": f"bwf-m-{m.get('id')}",
                    "category": "badminton",
                    "sub_category": "bwf_match",
                    "league": tmt_name,
                    "round": f"{ev_zh} · {rnd}".strip(" ·"),
                    "title": f"{p1_name} vs {p2_name}",
                    "home": {"name": p1_name, "en": p1_name, "country": p1_cc, "logo": p1_flag},
                    "away": {"name": p2_name, "en": p2_name, "country": p2_cc, "logo": p2_flag},
                    "venue": f"{t.get('city') or ''} {court}".strip(),
                    "status": status,
                    "score": score_str,
                    "highlight": bool(has_chn or is_tv_court),
                    "tags": tags,
                    "note": cat,
                    "watch_links": bwf_watch_links(tmt_name, tmt_url),
                    "source": "BWF Official",
                    **format_times(dt_utc),
                })
                fetched_any = True

        # 如果该活跃赛事今日签表/对阵暂未公布，也放一条赛事直播预告卡片
        if not fetched_any:
            upcoming_tournaments.insert(0, t)

    # 2. 补充未来 65 天内的 BWF 重点锦标赛预告（在巡回赛休赛期避免羽毛球栏目空白）
    seen_tmt_ids = set()
    for t in sorted(upcoming_tournaments, key=lambda x: str(x.get("start_date", "")))[:10]:
        tid = t.get("id")
        if tid in seen_tmt_ids:
            continue
        seen_tmt_ids.add(tid)

        s_dt = parse_bwf_date(t.get("start_date"))
        e_dt = parse_bwf_date(t.get("end_date"))
        if not s_dt:
            continue
        # 赛事日历不含具体小时，按当地常见开赛时间近似折合北京时间 10:00 展示预告
        approx_bjt = datetime(s_dt.year, s_dt.month, s_dt.day, 10, 0, tzinfo=BJT)
        approx_utc = approx_bjt.astimezone(UTC)

        tmt_name = (t.get("name") or "BWF 赛事").strip()
        tmt_display = translate_bwf_tournament(tmt_name)
        cat = (t.get("category") or "BWF 巡回赛").replace("\n", " ").strip()
        loc = ", ".join(p for p in [t.get("city"), t.get("country")] if p)
        date_span = f"{s_dt.strftime('%m/%d')} - {e_dt.strftime('%m/%d')}" if e_dt else s_dt.strftime("%m/%d")
        tmt_url = t.get("url") or f"https://bwfworldtour.bwfbadminton.com/tournament/{tid}/"

        matches.append({
            "id": f"bwf-tmt-{tid}",
            "category": "badminton",
            "sub_category": "bwf_tournament",
            "league": cat,
            "round": f"赛期 {date_span}（开赛后自动更新单场时间）",
            "title": tmt_display,
            "home": {"name": tmt_display, "en": tmt_name},
            "away": {"name": "具体对阵待开赛公布", "en": "TBD"},
            "venue": loc,
            "status": "upcoming",
            "score": None,
            "highlight": any(k in cat.lower() for k in ("1000", "750", "500", "finals", "world", "asia")),
            "tags": ["赛事预告", cat],
            "note": "开赛当日自动拉取各球场具体对阵与直播时间",
            "watch_links": bwf_watch_links(tmt_name, tmt_url),
            "source": "BWF Official",
            "is_tournament_preview": True,
            **format_times(approx_utc),
        })

    log(f"  -> 羽毛球共收录 {len(matches)} 条（含活跃对阵与重点赛事预告）")
    return matches


# CS2 特别关注战队（即使是 B/C 级及以下赛事也保留并高亮显示）
CS2_WATCHED_TEAM_PATTERNS = [
    re.compile(r"tyloo", re.IGNORECASE),
    re.compile(r"lynn\s*vision", re.IGNORECASE),
    re.compile(r"\blvg\b", re.IGNORECASE),
    re.compile(r"rare\s*atom", re.IGNORECASE),
    re.compile(r"\bra\b", re.IGNORECASE),
    re.compile(r"\bfaze\b|faze\s*clan", re.IGNORECASE),
    re.compile(r"bc\.?\s*game|\bbcg\b", re.IGNORECASE),
]


def is_watched_cs2_team(name: str) -> bool:
    s = (name or "").strip()
    if not s:
        return False
    return any(p.search(s) for p in CS2_WATCHED_TEAM_PATTERNS)


def should_keep_cs2_match(tier: str, team1: str, team2: str) -> bool:
    """CS2 过滤规则：仅保留 S/A 级赛事，或包含 TYLOO / LVG / RA / FaZe / BCG 的任意级别比赛。"""
    if is_watched_cs2_team(team1) or is_watched_cs2_team(team2):
        return True
    return (tier or "").strip().upper() in ("S", "A")


def cs2_fallback_watch_links(team1: str, team2: str, tournament: str, slug: str | None = None) -> list[dict[str, str]]:
    q = urllib.parse.quote(f"CS2 {team1} {team2}")
    links: list[dict[str, str]] = []
    if slug:
        links.append({"label": "BO3.gg 赛事详情", "url": f"https://bo3.gg/matches/{slug}"})
    links.append({"label": "B站 CS2 直播", "url": "https://live.bilibili.com/p/eden/area-tags?parentAreaId=2&areaId=89"})
    links.append({"label": "虎牙 CS2 直播", "url": "https://www.huya.com/g/862"})
    links.append({"label": "斗鱼 CS2 直播", "url": "https://www.douyu.com/g_CSGO"})
    links.append({"label": "HLTV 赛程", "url": f"https://www.hltv.org/matches"})
    return links


def format_stream_label(raw_url: str, lang: str | None, official: bool) -> str:
    low = raw_url.lower()
    if "twitch.tv" in low:
        plat = "Twitch"
    elif "youtube.com" in low or "youtu.be" in low:
        plat = "YouTube"
    elif "kick.com" in low:
        plat = "Kick"
    elif "huya.com" in low:
        plat = "虎牙"
    elif "bilibili.com" in low:
        plat = "B站"
    elif "douyu.com" in low:
        plat = "斗鱼"
    else:
        plat = "直播间"
    lang_tag = f"({lang.upper()})" if lang else ""
    off_tag = "官方 " if official else ""
    return f"{off_tag}{plat}{lang_tag}"


def fetch_cs2_bo3(now_utc: datetime) -> list[dict[str, Any]]:
    bo3_headers = {"Origin": "https://bo3.gg", "Referer": "https://bo3.gg/"}
    query_urls = [
        # 1. 优先单独拉取 S/A 级大赛（避免被低级别赛事挤出分页）
        (
            "BO3.gg S/A级",
            "https://api.bo3.gg/api/v1/matches"
            "?page[offset]=0&page[limit]=50"
            "&sort=start_date"
            "&filter[matches.status][in]=current,upcoming"
            "&filter[matches.discipline_id][eq]=1"
            "&filter[matches.tier][in]=s,a"
            "&with=teams,tournament,streams",
        ),
        # 2. 拉取近期全部赛事以捕获关注战队（TYLOO/LVG/RA/FaZe/BCG）参加的 B/C 级赛事
        (
            "BO3.gg 全量扫描",
            "https://api.bo3.gg/api/v1/matches"
            "?page[offset]=0&page[limit]=100"
            "&sort=start_date"
            "&filter[matches.status][in]=current,upcoming"
            "&filter[matches.discipline_id][eq]=1"
            "&with=teams,tournament,streams",
        ),
    ]

    raw_items_by_id: dict[Any, dict[str, Any]] = {}
    for label, url in query_urls:
        try:
            log(f"抓取 CS2 赛程: {label}")
            data = http_get_json(url, bo3_headers)
            for item in data.get("results", []):
                mid = item.get("id")
                if mid is not None and mid not in raw_items_by_id:
                    raw_items_by_id[mid] = item
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"{label} 获取失败: {exc}")

    matches: list[dict[str, Any]] = []
    for item in raw_items_by_id.values():
        start_raw = item.get("start_date")
        if not start_raw:
            continue
        try:
            dt_utc = datetime.fromisoformat(start_raw.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            continue

        # 过滤过旧未更新数据
        if dt_utc < now_utc - timedelta(hours=12):
            continue

        t1 = item.get("team1") or {}
        t2 = item.get("team2") or {}
        tmt = item.get("tournament") or {}
        t1_name = (t1.get("name") or "TBD").strip()
        t2_name = (t2.get("name") or "TBD").strip()
        tmt_name = (tmt.get("name") or "CS2 Tournament").strip()
        tier = (item.get("tier") or "").upper()

        if not should_keep_cs2_match(tier, t1_name, t2_name):
            continue

        watched = is_watched_cs2_team(t1_name) or is_watched_cs2_team(t2_name)
        bo_type = item.get("bo_type")
        bo_label = f"BO{bo_type}" if bo_type else "CS2"
        raw_status = (item.get("status") or "").lower()
        status = "live" if raw_status == "current" else "upcoming"

        score_str = None
        if status == "live":
            score_str = f"{item.get('team1_score', 0)} - {item.get('team2_score', 0)}"

        # 整理直播流链接（优先官方流和高人气流）
        watch_links: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        raw_streams = sorted(
            item.get("streams") or [],
            key=lambda s: (not bool(s.get("official")), -(s.get("viewers_number") or 0)),
        )
        for st in raw_streams[:3]:
            rurl = (st.get("raw_url") or "").strip()
            if not rurl or rurl in seen_urls:
                continue
            seen_urls.add(rurl)
            watch_links.append({
                "label": format_stream_label(rurl, st.get("language"), bool(st.get("official"))),
                "url": rurl,
            })

        for fb in cs2_fallback_watch_links(t1_name, t2_name, tmt_name, item.get("slug")):
            if fb["url"] not in seen_urls and len(watch_links) < 5:
                seen_urls.add(fb["url"])
                watch_links.append(fb)

        tags = [bo_label]
        if tier:
            tags.append(f"{tier}级赛事")
        if watched:
            tags.append("关注战队")

        matches.append({
            "id": f"cs2-bo3-{item.get('id')}",
            "category": "cs2",
            "sub_category": f"tier_{tier.lower()}" if tier else "cs2_match",
            "league": tmt_name,
            "round": f"{bo_label}" + (f" · {tier}级" if tier else ""),
            "title": f"{t1_name} vs {t2_name}",
            "home": {"name": t1_name, "en": t1_name, "logo": t1.get("image_url") or ""},
            "away": {"name": t2_name, "en": t2_name, "logo": t2.get("image_url") or ""},
            "venue": "线上/线下赛",
            "status": status,
            "score": score_str,
            "highlight": bool(tier in ("S", "A") or watched),
            "tier": tier or "C",
            "tags": tags,
            "watch_links": watch_links,
            "source": "BO3.gg",
            **format_times(dt_utc),
        })

    log(f"  -> BO3.gg CS2 过滤后收录 {len(matches)} 场")
    return matches


def fetch_cs2_pandascore(token: str, now_utc: datetime) -> list[dict[str, Any]]:
    """可选官方免费 API: PandaScore CS2（配置 PANDASCORE_API_TOKEN 启用，含官方 streams_list）"""
    if not token:
        return []
    matches: list[dict[str, Any]] = []
    endpoints = [
        ("live", "https://api.pandascore.co/csgo/matches/running?per_page=20"),
        ("upcoming", "https://api.pandascore.co/csgo/matches/upcoming?per_page=30"),
    ]
    for status, url in endpoints:
        try:
            log(f"抓取 PandaScore CS2 ({status})")
            items = http_get_json(url, {"Authorization": f"Bearer {token}"})
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"PandaScore {status} 失败: {exc}")
            continue

        if not isinstance(items, list):
            continue

        for m in items:
            sched = m.get("scheduled_at") or m.get("begin_at")
            if not sched:
                continue
            try:
                dt_utc = datetime.fromisoformat(sched.replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                continue

            opps = m.get("opponents") or []
            t1 = opps[0].get("opponent", {}) if len(opps) > 0 else {}
            t2 = opps[1].get("opponent", {}) if len(opps) > 1 else {}
            t1_name = (t1.get("name") or "TBD").strip()
            t2_name = (t2.get("name") or "TBD").strip()
            league_name = (m.get("league", {}).get("name") or "CS2").strip()
            serie_name = (m.get("serie", {}).get("full_name") or "").strip()
            full_league = f"{league_name} {serie_name}".strip()
            bo = m.get("number_of_games")
            bo_label = f"BO{bo}" if bo else "CS2"
            tier = (m.get("tournament", {}).get("tier") or "").upper()
            if not should_keep_cs2_match(tier, t1_name, t2_name):
                continue
            watched = is_watched_cs2_team(t1_name) or is_watched_cs2_team(t2_name)

            watch_links: list[dict[str, str]] = []
            seen: set[str] = set()
            for st in m.get("streams_list") or []:
                rurl = (st.get("raw_url") or "").strip()
                if rurl and rurl not in seen:
                    seen.add(rurl)
                    watch_links.append({
                        "label": format_stream_label(rurl, st.get("language"), bool(st.get("main"))),
                        "url": rurl,
                    })
            for fb in cs2_fallback_watch_links(t1_name, t2_name, full_league):
                if fb["url"] not in seen and len(watch_links) < 5:
                    seen.add(fb["url"])
                    watch_links.append(fb)

            results = m.get("results") or []
            score_str = None
            if status == "live" and len(results) >= 2:
                score_str = f"{results[0].get('score', 0)} - {results[1].get('score', 0)}"

            matches.append({
                "id": f"cs2-ps-{m.get('id')}",
                "category": "cs2",
                "sub_category": f"tier_{tier.lower()}" if tier else "cs2_match",
                "league": full_league,
                "round": f"{bo_label}" + (f" · {tier}级" if tier else ""),
                "title": f"{t1_name} vs {t2_name}",
                "home": {"name": t1_name, "en": t1_name, "logo": t1.get("image_url") or ""},
                "away": {"name": t2_name, "en": t2_name, "logo": t2.get("image_url") or ""},
                "venue": "线上/线下赛",
                "status": status,
                "score": score_str,
                "highlight": bool(tier in ("S", "A") or watched),
                "tier": tier or "B",
                "tags": [bo_label] + ([f"{tier}级赛事"] if tier else []) + (["关注战队"] if watched else []),
                "watch_links": watch_links,
                "source": "PandaScore",
                **format_times(dt_utc),
            })
    log(f"  -> PandaScore CS2 收录 {len(matches)} 场")
    return matches


def load_previous_cache() -> dict[str, Any]:
    if OUTPUT_FILE.exists():
        try:
            return json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def deduplicate_matches(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_keys: set[tuple[str, ...]] = set()
    result: list[dict[str, Any]] = []
    for m in matches:
        home_key = (m.get("home", {}).get("en") or m.get("home", {}).get("name") or "").lower()
        away_key = (m.get("away", {}).get("en") or m.get("away", {}).get("name") or "").lower()
        # 若双方或一方为 TBD，按具体时间与 ID 保留，避免不同场次的待定淘汰赛被误合并
        if home_key in ("tbd", "待定", "") or away_key in ("tbd", "待定", ""):
            key: tuple[str, ...] = (m.get("category", ""), m.get("start_time_utc", ""), m.get("league", "").lower(), m.get("id", ""))
        else:
            key = (m.get("category", ""), m.get("date_bjt", ""), home_key, away_key)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        result.append(m)
    return result


def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def write_ics_subscription_feeds(all_matches: list[dict[str, Any]], now_utc: datetime) -> None:
    """生成可直接通过 webcal:// 订阅的静态日历文件（支持 Apple/Google/Outlook/手机日历自动同步）。"""
    stamp = now_utc.strftime("%Y%m%dT%H%M%SZ")
    feeds = [
        ("calendar.ics", "观赛时间表 · 全部赛程", all_matches),
        ("calendar-football.ics", "观赛时间表 · 足球（英超/欧冠/巴萨皇马）", [m for m in all_matches if m.get("category") == "football"]),
        ("calendar-badminton.ics", "观赛时间表 · 羽毛球（BWF）", [m for m in all_matches if m.get("category") == "badminton"]),
        ("calendar-cs2.ics", "观赛时间表 · CS2 赛事", [m for m in all_matches if m.get("category") == "cs2"]),
    ]

    for filename, cal_name, items in feeds:
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//LiveMatchHub//CalendarFeed//CN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            f"X-WR-CALNAME:{_ics_escape(cal_name)}",
            "X-WR-TIMEZONE:Asia/Shanghai",
            "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
            "X-PUBLISHED-TTL:PT1H",
        ]
        for m in items:
            if m.get("status") == "finished":
                continue
            utc_str = m.get("start_time_utc")
            if not utc_str:
                continue
            try:
                dt_start = datetime.fromisoformat(utc_str.replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                continue
            dt_end = dt_start + timedelta(hours=2)
            first_link = (m.get("watch_links") or [{}])[0].get("url", "")
            summary = f"[{m.get('league', '')}] {m.get('title', '')}".strip()
            desc = f"北京时间 {m.get('start_time_bjt', '')}\n赛事：{m.get('league', '')} {m.get('round', '')}\n直播入口：{first_link}"
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:{m.get('id')}@live-match-hub",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%SZ')}",
                f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%SZ')}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(desc)}",
                f"LOCATION:{_ics_escape(m.get('venue') or m.get('league') or '')}",
                "BEGIN:VALARM",
                "TRIGGER:-PT15M",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_ics_escape('比赛即将开始：' + summary)}",
                "END:VALARM",
                "END:VEVENT",
            ])
        lines.append("END:VCALENDAR")
        (DATA_DIR / filename).write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    log("已生成日历订阅源: calendar.ics / calendar-football.ics / calendar-badminton.ics / calendar-cs2.ics")


def main() -> int:
    now_utc = datetime.now(UTC)
    now_bjt = now_utc.astimezone(BJT)
    prev_cache = load_previous_cache()
    prev_matches = prev_cache.get("matches", [])

    fd_key = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
    ps_token = os.environ.get("PANDASCORE_API_TOKEN", "").strip()

    # 1. 足球
    football_matches = fetch_football_data_org(fd_key, now_utc) if fd_key else []
    if not football_matches:
        football_matches = fetch_football_fixturedownload(now_utc)
    if not football_matches:
        # 容错降级：保留上次有效缓存，防止上游临时波动导致页面变空
        football_matches = [m for m in prev_matches if m.get("category") == "football"]
        if football_matches:
            log("足球源暂不可用，沿用上次缓存")

    # 2. 羽毛球
    badminton_matches = fetch_badminton_bwf(now_utc)
    if not badminton_matches:
        badminton_matches = [m for m in prev_matches if m.get("category") == "badminton"]
        if badminton_matches:
            log("羽毛球源暂不可用，沿用上次缓存")

    # 3. CS2（若配置 PandaScore 则与 BO3.gg 合并，PandaScore 优先）
    cs2_matches = []
    if ps_token:
        cs2_matches.extend(fetch_cs2_pandascore(ps_token, now_utc))
    cs2_matches.extend(fetch_cs2_bo3(now_utc))
    if not cs2_matches:
        cs2_matches = [
            m for m in prev_matches
            if m.get("category") == "cs2"
            and should_keep_cs2_match(m.get("tier", ""), m.get("home", {}).get("name", ""), m.get("away", {}).get("name", ""))
        ]
        if cs2_matches:
            log("CS2 源暂无符合条件的新赛程，沿用上次过滤后的缓存")

    all_matches = deduplicate_matches(football_matches + badminton_matches + cs2_matches)

    # 严格按中国北京时间（UTC 时间戳升序）排序
    all_matches.sort(key=lambda m: (m.get("start_time_utc", "9999"), m.get("category", ""), m.get("title", "")))

    counts = {
        "total": len(all_matches),
        "football": sum(1 for m in all_matches if m.get("category") == "football"),
        "badminton": sum(1 for m in all_matches if m.get("category") == "badminton"),
        "cs2": sum(1 for m in all_matches if m.get("category") == "cs2"),
        "live": sum(1 for m in all_matches if m.get("status") == "live"),
    }

    payload = {
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "updated_at_bjt": now_bjt.strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": "Asia/Shanghai (UTC+8)",
        "counts": counts,
        "sources": {
            "football": "football-data.org" if fd_key else "FixtureDownload",
            "badminton": "BWF Official API",
            "cs2": "PandaScore + BO3.gg" if ps_token else "BO3.gg",
        },
        "matches": all_matches,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_ics_subscription_feeds(all_matches, now_utc)
    log(
        f"写入完成: {OUTPUT_FILE} | 总计 {counts['total']} 条 "
        f"(足球 {counts['football']}, 羽毛球 {counts['badminton']}, CS2 {counts['cs2']}, 进行中 {counts['live']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
