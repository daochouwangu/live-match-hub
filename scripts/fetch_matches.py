#!/usr/bin/env python3
"""
Live Match Hub - 多项目比赛直播赛程采集脚本
纯 Python 3 标准库实现（零第三方依赖），聚合以下比赛赛程并统一输出 UTC 与中国北京时间（UTC+8）：
  1. 足球：五大联赛（英超、西甲、意甲、德甲、法甲）+ 欧冠
     - 默认免费免 Key 源：FixtureDownload 公开赛程 JSON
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

# 常见足球球队中文名映射（五大联赛全覆盖 + 欧冠参赛队）
FOOTBALL_TEAM_ZH: dict[str, str] = {
    # 英超 (Premier League)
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
    # 西甲 (La Liga)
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
    "Celta": "塞尔塔",
    "RC Celta": "塞尔塔",
    "RC Celta de Vigo": "塞尔塔",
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
    "Las Palmas": "拉斯帕尔马斯",
    "Real Valladolid": "巴拉多利德",
    "Real Valladolid CF": "巴拉多利德",
    "CD Leganés": "莱加内斯",
    "Leganés": "莱加内斯",
    "Levante UD": "莱万特",
    "Levante": "莱万特",
    "Elche CF": "埃尔切",
    "Elche": "埃尔切",
    "Málaga CF": "马拉加",
    "Málaga": "马拉加",
    "R. Racing Club": "桑坦德竞技",
    "Racing Santander": "桑坦德竞技",
    "RC Deportivo": "拉科鲁尼亚",
    "Deportivo La Coruña": "拉科鲁尼亚",
    "Real Oviedo": "奥维耶多",
    "Granada CF": "格拉纳达",
    "Cádiz CF": "加的斯",
    "UD Almería": "阿尔梅里亚",
    # 意甲 (Serie A)
    "Internazionale": "国际米兰",
    "Inter": "国际米兰",
    "Inter Milan": "国际米兰",
    "FC Internazionale Milano": "国际米兰",
    "AC Milan": "AC米兰",
    "Milan": "AC米兰",
    "Juventus": "尤文图斯",
    "Juventus FC": "尤文图斯",
    "Atalanta": "亚特兰大",
    "Atalanta BC": "亚特兰大",
    "Napoli": "那不勒斯",
    "SSC Napoli": "那不勒斯",
    "AS Roma": "罗马",
    "Roma": "罗马",
    "Lazio": "拉齐奥",
    "SS Lazio": "拉齐奥",
    "Fiorentina": "佛罗伦萨",
    "ACF Fiorentina": "佛罗伦萨",
    "Bologna": "博洛尼亚",
    "Bologna FC 1909": "博洛尼亚",
    "Torino": "都灵",
    "Torino FC": "都灵",
    "Udinese": "乌迪内斯",
    "Udinese Calcio": "乌迪内斯",
    "Genoa": "热那亚",
    "Genoa CFC": "热那亚",
    "Cagliari": "卡利亚里",
    "Cagliari Calcio": "卡利亚里",
    "Parma": "帕尔马",
    "Parma Calcio 1913": "帕尔马",
    "Como": "科莫",
    "Como 1907": "科莫",
    "Lecce": "莱切",
    "US Lecce": "莱切",
    "Monza": "蒙扎",
    "AC Monza": "蒙扎",
    "Sassuolo": "萨索洛",
    "US Sassuolo Calcio": "萨索洛",
    "Venezia": "威尼斯",
    "Venezia FC": "威尼斯",
    "Frosinone": "弗罗西诺内",
    "Frosinone Calcio": "弗罗西诺内",
    "Empoli": "恩波利",
    "Empoli FC": "恩波利",
    "Hellas Verona": "维罗纳",
    "Verona": "维罗纳",
    "Cremonese": "克雷莫纳",
    "Pisa": "比萨",
    "Salernitana": "萨勒尼塔纳",
    "Spezia": "斯佩齐亚",
    # 德甲 (Bundesliga)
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
    "Frankfurt": "法兰克福",
    "Sport-Club Freiburg": "弗赖堡",
    "SC Freiburg": "弗赖堡",
    "Freiburg": "弗赖堡",
    "TSG Hoffenheim": "霍芬海姆",
    "TSG 1899 Hoffenheim": "霍芬海姆",
    "Hoffenheim": "霍芬海姆",
    "SV Werder Bremen": "云达不莱梅",
    "Werder Bremen": "云达不莱梅",
    "Bremen": "云达不莱梅",
    "Borussia Mönchengladbach": "门兴格拉德巴赫",
    "Mönchengladbach": "门兴格拉德巴赫",
    "1. FC Union Berlin": "柏林联合",
    "Union Berlin": "柏林联合",
    "1. FSV Mainz 05": "美因茨",
    "FSV Mainz 05": "美因茨",
    "Mainz 05": "美因茨",
    "Mainz": "美因茨",
    "FC Augsburg": "奥格斯堡",
    "Augsburg": "奥格斯堡",
    "1. FC Köln": "科隆",
    "FC Köln": "科隆",
    "Köln": "科隆",
    "FC Schalke 04": "沙尔克04",
    "Schalke 04": "沙尔克04",
    "Hamburger SV": "汉堡",
    "HSV": "汉堡",
    "SC Paderborn 07": "帕德博恩",
    "Paderborn": "帕德博恩",
    "SV Elversberg": "埃尔弗斯贝格",
    "Elversberg": "埃尔弗斯贝格",
    "VfL Wolfsburg": "沃尔夫斯堡",
    "Wolfsburg": "沃尔夫斯堡",
    "VfL Bochum": "波鸿",
    "VfL Bochum 1848": "波鸿",
    "FC St. Pauli": "圣保利",
    "1. FC Heidenheim 1846": "海登海姆",
    "Heidenheim": "海登海姆",
    "Holstein Kiel": "基尔",
    "Hertha BSC": "柏林赫塔",
    # 法甲 (Ligue 1)
    "Paris Saint-Germain": "巴黎圣日耳曼",
    "Paris": "巴黎圣日耳曼",
    "PSG": "巴黎圣日耳曼",
    "AS Monaco": "摩纳哥",
    "Monaco": "摩纳哥",
    "Lille": "里尔",
    "LOSC Lille": "里尔",
    "LOSC": "里尔",
    "Lens": "朗斯",
    "RC Lens": "朗斯",
    "Marseille": "马赛",
    "Olympique de Marseille": "马赛",
    "Olympique Lyonnais": "里昂",
    "Lyon": "里昂",
    "OGC Nice": "尼斯",
    "Nice": "尼斯",
    "Stade Rennais FC": "雷恩",
    "Stade Rennais": "雷恩",
    "Rennes": "雷恩",
    "Stade Brestois 29": "布雷斯特",
    "Brest": "布雷斯特",
    "RC Strasbourg Alsace": "斯特拉斯堡",
    "RC Strasbourg": "斯特拉斯堡",
    "Strasbourg": "斯特拉斯堡",
    "Toulouse FC": "图卢兹",
    "Toulouse": "图卢兹",
    "AJ Auxerre": "欧塞尔",
    "Auxerre": "欧塞尔",
    "Angers SCO": "昂热",
    "Angers": "昂热",
    "FC Lorient": "洛里昂",
    "Lorient": "洛里昂",
    "Havre Athletic Club": "勒阿弗尔",
    "Le Havre AC": "勒阿弗尔",
    "Le Havre": "勒阿弗尔",
    "ESTAC Troyes": "特鲁瓦",
    "Troyes": "特鲁瓦",
    "Paris FC": "巴黎FC",
    "Le Mans FC": "勒芒",
    "FC Nantes": "南特",
    "Nantes": "南特",
    "Stade de Reims": "兰斯",
    "Reims": "兰斯",
    "Montpellier HSC": "蒙彼利埃",
    "AS Saint-Étienne": "圣埃蒂安",
    "FC Metz": "梅斯",
    # 欧冠其他常见参赛队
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

# 足球球队中文简称与绰号别名（用于搜索匹配）
FOOTBALL_TEAM_ALIASES: dict[str, list[str]] = {
    "阿森纳": ["枪手", "兵工厂", "ARS"],
    "利物浦": ["红军", "利村", "LIV"],
    "曼城": ["蓝月", "曼彻斯特城", "MCI"],
    "曼联": ["红魔", "曼彻斯特联", "MUN"],
    "切尔西": ["蓝军", "车子", "CHE"],
    "热刺": ["托特纳姆", "白百合", "TOT"],
    "纽卡斯尔联": ["喜鹊", "纽卡", "NEW"],
    "阿斯顿维拉": ["维拉", "AVL"],
    "布莱顿": ["海鸥"],
    "西汉姆联": ["铁锤帮", "西汉姆"],
    "诺丁汉森林": ["森林"],
    "巴塞罗那": ["巴萨", "红蓝军团", "FCB", "Barca"],
    "皇家马德里": ["皇马", "银河战舰", "RMA"],
    "马德里竞技": ["马竞", "床单军团", "ATM"],
    "毕尔巴鄂竞技": ["毕巴", "毕尔巴鄂"],
    "比利亚雷亚尔": ["黄潜", "黄色潜水艇"],
    "皇家贝蒂斯": ["贝蒂斯"],
    "皇家社会": ["皇社"],
    "国际米兰": ["国米", "蓝黑军团", "Inter"],
    "AC米兰": ["米兰", "红黑军团", "ACM"],
    "尤文图斯": ["尤文", "斑马军团", "老妇人", "JUV"],
    "那不勒斯": ["拿波里"],
    "罗马": ["红狼"],
    "拉齐奥": ["蓝鹰"],
    "亚特兰大": ["真蓝黑"],
    "佛罗伦萨": ["紫百合"],
    "拜仁慕尼黑": ["拜仁", "南部之星", "FCB", "Bayern"],
    "多特蒙德": ["多特", "大黄蜂", "BVB"],
    "勒沃库森": ["药厂", "B04"],
    "RB莱比锡": ["莱比锡", "红牛"],
    "门兴格拉德巴赫": ["门兴"],
    "云达不莱梅": ["不莱梅"],
    "法兰克福": ["雄鹰"],
    "巴黎圣日耳曼": ["巴黎", "大巴黎", "PSG"],
    "马赛": ["OM"],
    "里昂": ["OL"],
    "摩纳哥": ["ASM"],
}

# 五大联赛传统豪门与焦点球队集合（用于焦点赛自动标记）
FOOTBALL_BIG_CLUBS: set[str] = {
    "阿森纳", "利物浦", "曼城", "曼联", "切尔西", "热刺",
    "巴塞罗那", "皇家马德里", "马德里竞技",
    "国际米兰", "AC米兰", "尤文图斯", "那不勒斯", "罗马",
    "拜仁慕尼黑", "多特蒙德", "勒沃库森", "RB莱比锡",
    "巴黎圣日耳曼", "马赛", "摩纳哥", "里昂",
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
    "internazionale": "inter milan",
    "milan": "ac milan",
    "bayern münchen": "bayern munich",
    "fc bayern münchen": "bayern munich",
    "ipswich": "ipswich town",
    "leeds": "leeds united",
    "brighton": "brighton hove albion",
    "newcastle": "newcastle united",
    "west ham": "west ham united",
    "leicester": "leicester city",
    "porto": "fc porto",
    "roma": "as roma",
    "lazio": "ss lazio",
    "fiorentina": "acf fiorentina",
    "napoli": "ssc napoli",
    "atalanta": "atalanta bc",
    "leipzig": "rb leipzig",
    "stuttgart": "vfb stuttgart",
    "sport-club freiburg": "sc freiburg",
    "1. fc köln": "1 fc koln",
    "1. fsv mainz 05": "1 fsv mainz 05",
    "1. fc union berlin": "1 fc union berlin",
    "borussia mönchengladbach": "borussia monchengladbach",
    "sv werder bremen": "sv werder bremen",
    "tsg hoffenheim": "tsg 1899 hoffenheim",
    "lens": "rc lens",
    "lille": "losc lille",
    "havre athletic club": "le havre ac",
    "rc strasbourg alsace": "rc strasbourg alsace",
    "stade brestois 29": "stade brestois 29",
    "stade rennais fc": "stade rennais fc",
    "estac troyes": "estac troyes",
    "celta": "celta de vigo",
    "r. racing club": "racing santander",
    "rc deportivo": "deportivo de la coruna",
    "como": "como 1907",
    "shakhtar": "shakhtar donetsk",
    "psv": "psv eindhoven",
    "rcd espanyol de barcelona": "rcd espanyol barcelona",
    "real betis": "real betis balompie",
    "athletic club": "athletic bilbao",
    "bologna": "bologna fc 1909",
    "cagliari": "cagliari calcio",
    "frosinone": "frosinone calcio",
    "genoa": "genoa cfc",
    "lecce": "us lecce",
    "parma": "parma calcio 1913",
    "udinese": "udinese calcio",
    "olympique lyonnais": "olympique lyon",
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

BWF_COUNTRY_ZH: dict[str, str] = {
    "China": "中国",
    "Korea": "韩国",
    "Japan": "日本",
    "Indonesia": "印尼",
    "Malaysia": "马来西亚",
    "Denmark": "丹麦",
    "Thailand": "泰国",
    "India": "印度",
    "Chinese Taipei": "中国台北",
    "Hong Kong China": "中国香港",
    "France": "法国",
    "Singapore": "新加坡",
    "England": "英格兰",
    "Canada": "加拿大",
    "USA": "美国",
    "Germany": "德国",
    "Spain": "西班牙",
    "Scotland": "苏格兰",
    "Ireland": "爱尔兰",
    "Bulgaria": "保加利亚",
    "Vietnam": "越南",
    "Ukraine": "乌克兰",
    "Turkiye": "土耳其",
    "Brazil": "巴西",
    "Czechia": "捷克",
    "Australia": "澳大利亚",
    "Netherlands": "荷兰",
}

# 羽毛球选手中文译名及多平台音译/常用别名表
# 格式: (主中文名, [英文原名/变体], [不同平台音译与常用中文别名])
BWF_INDIVIDUAL_SPECS: list[tuple[str, list[str], list[str]]] = [
    # === 中国大陆 ===
    ("石宇奇", ["SHI Yu Qi", "Shi Yuqi"], ["石头", "小石头"]),
    ("李诗沣", ["LI Shi Feng", "Li Shifeng"], ["沣仔"]),
    ("翁泓阳", ["WENG Hong Yang", "Weng Hongyang"], []),
    ("陆光祖", ["LU Guang Zu", "Lu Guangzu"], ["阿祖"]),
    ("胡哲安", ["HU Zhe An", "Hu Zhean"], []),
    ("朱轩辰", ["ZHU Xuan Chen", "Zhu Xuanchen"], []),
    ("董天尧", ["DONG Tian Yao", "Dong Tianyao"], []),
    ("王正行", ["WANG Zheng Xing", "Wang Zhengxing"], []),
    ("雷兰曦", ["LEI Lan Xi", "Lei Lanxi"], []),
    ("王祉怡", ["WANG Zhi Yi", "Wang Zhiyi"], []),
    ("陈雨菲", ["CHEN Yu Fei", "Chen Yufei"], ["菲菲"]),
    ("韩悦", ["HAN Yue", "Han Yue"], []),
    ("韩千禧", ["HAN Qian Xi", "Han Qianxi"], []),
    ("徐文婧", ["XU Wen Jing", "Xu Wenjing"], []),
    ("高昉洁", ["GAO Fang Jie", "Gao Fangjie"], []),
    ("梁伟铿", ["LIANG Wei Keng", "Liang Weikeng"], ["肥仔"]),
    ("王昶", ["WANG Chang", "Wang Chang"], []),
    ("陈柏阳", ["CHEN Bo Yang", "Chen Boyang"], []),
    ("刘毅", ["LIU Yi", "Liu Yi"], []),
    ("胡珂源", ["HU Ke Yuan", "Hu Keyuan"], []),
    ("林祥毅", ["LIN Xiang Yi", "Lin Xiangyi"], []),
    ("何济霆", ["HE Ji Ting", "He Jiting"], []),
    ("任翔宇", ["REN Xiang Yu", "Ren Xiangyu"], []),
    ("刘圣书", ["LIU Sheng Shu", "Liu Shengshu"], []),
    ("谭宁", ["TAN Ning", "Tan Ning"], []),
    ("陈清晨", ["CHEN Qing Chen", "Chen Qingchen"], []),
    ("贾一凡", ["JIA Yi Fan", "Jia Yifan"], []),
    ("张殊贤", ["ZHANG Shu Xian", "Zhang Shuxian"], []),
    ("鲍骊婧", ["BAO Li Jing", "Bao Lijing"], []),
    ("曹梓涵", ["CAO Zi Han", "Cao Zihan"], []),
    ("李怡婧", ["LI Yi Jing", "Li Yijing"], []),
    ("罗徐敏", ["LUO Xu Min", "Luo Xumin"], []),
    ("罗意", ["LUO Yi", "Luo Yi"], []),
    ("王汀戈", ["WANG Ting Ge", "Wang Tingge"], []),
    ("廖立曦", ["LIAO Li Xi", "Liao Lixi"], []),
    ("沈诗瑶", ["SHEN Shi Yao", "Shen Shiyao"], []),
    ("陈樊淑湉", ["CHEN Fan Shu Tian", "Chen Fanshutian"], []),
    ("冯彦哲", ["FENG Yan Zhe", "Feng Yanzhe"], []),
    ("黄东萍", ["HUANG Dong Ping", "Huang Dongping"], ["东萍"]),
    ("蒋振邦", ["JIANG Zhen Bang", "Jiang Zhenbang"], []),
    ("魏雅欣", ["WEI Ya Xin", "Wei Yaxin"], []),
    ("郭新娃", ["GUO Xin Wa", "Guo Xinwa"], []),
    ("陈芳卉", ["CHEN Fang Hui", "Chen Fanghui"], []),
    ("程星", ["CHENG Xing", "Cheng Xing"], []),
    ("张驰", ["ZHANG Chi", "Zhang Chi"], []),
    ("高家炫", ["GAO Jia Xuan", "Gao Jiaxuan"], []),
    ("吴梦莹", ["WU Meng Ying", "Wu Mengying"], []),
    ("朱一珺", ["ZHU Yi Jun", "Zhu Yijun"], []),
    ("李茜", ["LI Qian", "Li Qian"], []),
    ("李泓毅", ["LI Hong Yi", "Li Hongyi"], []),
    ("黄可欣", ["HUANG Ke Xin", "Huang Kexin"], []),
    ("马曦翔", ["MA Xi Xiang", "Ma Xixiang"], []),
    ("秦慧芷", ["QIN Hui Zhi", "Qin Huizhi"], []),
    ("郑思维", ["ZHENG Si Wei", "Zheng Siwei"], []),
    ("黄雅琼", ["HUANG Ya Qiong", "Huang Yaqiong"], []),
    # === 中国台北 / 中国香港 ===
    ("周天成", ["CHOU Tien Chen", "Chou Tienchen"], ["小天"]),
    ("林俊易", ["LIN Chun-Yi", "LIN Chun Yi", "Lin Chunyi"], ["左手重炮"]),
    ("戚又仁", ["CHI Yu Jen", "Chi Yujen"], []),
    ("王柏崴", ["WANG Po-Wei", "WANG Po Wei"], []),
    ("苏力扬", ["SU Li Yang", "Su Liyang"], []),
    ("李佳豪", ["LEE Chia Hao", "Lee Chiahao"], []),
    ("王子维", ["WANG Tzu Wei", "Wang Tzuwei"], []),
    ("戴资颖", ["TAI Tzu Ying", "Tai Tzuying"], ["小戴"]),
    ("林湘缇", ["LIN Hsiang Ti", "Lin Hsiangti"], []),
    ("邱品蒨", ["CHIU Pin-Chian", "CHIU Pin Chian"], []),
    ("黄宥薰", ["HUANG Yu-Hsun", "HUANG Yu Hsun"], []),
    ("宋硕芸", ["SUNG Shuo Yun", "Sung Shuoyun"], []),
    ("董秋彤", ["TUNG Ciou-Tong", "TUNG Ciou Tong"], []),
    ("李哲辉", ["LEE Jhe-Huei", "LEE Jhe Huei"], []),
    ("杨博轩", ["YANG Po-Hsuan", "YANG Po Hsuan"], []),
    ("李芳至", ["Fang-Chih LEE", "LEE Fang-Chih", "LEE Fang Chih"], []),
    ("李芳任", ["Fang-Jen LEE", "LEE Fang-Jen", "LEE Fang Jen"], []),
    ("邱相榤", ["CHIU Hsiang Chieh", "Chiu Hsiangchieh"], []),
    ("王齐麟", ["WANG Chi-Lin", "WANG Chi Lin"], ["麟洋"]),
    ("许尹鏸", ["HSU Yin-Hui", "HSU Yin Hui"], []),
    ("林芝昀", ["LIN Jhih Yun", "Lin Jhihyun"], []),
    ("谢沛珊", ["HSIEH Pei Shan", "Hsieh Peishan"], []),
    ("洪恩慈", ["HUNG En-Tzu", "HUNG En Tzu"], []),
    ("许雅晴", ["HSU Ya Ching", "Hsu Yaching"], []),
    ("宋祐媗", ["SUNG Yu-Hsuan", "SUNG Yu Hsuan"], []),
    ("叶宏蔚", ["YE Hong Wei", "Ye Hongwei"], []),
    ("詹又蓁", ["Nicole Gonzales CHAN", "CHAN Nicole Gonzales"], []),
    ("胡绫芳", ["HU Ling Fang", "Hu Lingfang"], []),
    ("刘广珩", ["LIU Kuang Heng", "Liu Kuangheng"], []),
    ("李卓耀", ["LEE Cheuk Yiu", "Lee Cheukyiu"], []),
    ("伍家朗", ["NG Ka Long Angus", "NG Ka Long", "Angus Ng Ka Long"], ["伍家朗"]),
    ("吴英伦", ["Jason GUNAWAN", "Gunawan Jason"], []),
    ("杨雅婷", ["YEUNG Nga Ting", "Yeung Ngating"], []),
    ("杨霈霖", ["YEUNG Pui Lam", "Yeung Puilam"], []),
    ("邓俊文", ["TANG Chun Man", "Tang Chunman"], []),
    ("谢影雪", ["TSE Ying Suet", "Tse Yingsuet"], []),
    ("吕乐乐", ["LUI Lok Lok", "Lui Loklok"], []),
    ("曾晓昕", ["TSANG Hiu Yan", "Tsang Hiuyan"], []),
    ("陈延泽", ["CHAN Yin Chak", "Chan Yinchak"], []),
    ("吴芷柔", ["NG Tsz Yau", "Ng Tszyau"], []),
    # === 韩国 ===
    ("安洗莹", ["AN Se Young", "An Seyoung"], ["安洗荣", "安少女", "小安"]),
    ("金佳恩", ["KIM Ga Eun", "Kim Gaeun"], []),
    ("沈有振", ["SIM Yu Jin", "Sim Yujin"], ["沈有珍"]),
    ("金元昊", ["KIM Won Ho", "Kim Wonho", "Won Ho Kim"], ["金元浩"]),
    ("徐承宰", ["SEO Seung Jae", "Seo Seungjae", "Seung Jae Seo"], ["徐承载"]),
    ("姜珉赫", ["KANG Min Hyuk", "Kang Minhyuk"], ["姜敏赫"]),
    ("奇东柱", ["KI Dong Ju", "Ki Dongju"], []),
    ("白荷娜", ["BAEK Ha Na", "Baek Hana"], []),
    ("李昭希", ["LEE So Hee", "Lee Sohee"], ["李绍希"]),
    ("金慧贞", ["KIM Hye Jeong", "Kim Hyejeong"], ["金慧贞"]),
    ("孔熙容", ["KONG Hee Yong", "Kong Heeyong"], []),
    ("金裕贞", ["KIM Yu Jung", "Kim Yujung"], []),
    ("李幽琳", ["LEE Yu Lim", "Lee Yulim"], []),
    ("全奕陈", ["JEON Hyeok Jin", "Jeon Hyeokjin"], ["全奕珍"]),
    ("金载贤", ["KIM Jae Hyeon", "Kim Jaehyeon"], []),
    ("张河静", ["JANG Ha Jeong", "Jang Hajeong"], []),
    # === 日本 ===
    ("奈良冈功大", ["Kodai NARAOKA", "NARAOKA Kodai"], ["奈良冈", "磨王"]),
    ("渡边航贵", ["Koki WATANABE", "WATANABE Koki"], []),
    ("田中涌士", ["Yushi TANAKA", "TANAKA Yushi"], []),
    ("西本拳太", ["Kenta NISHIMOTO", "NISHIMOTO Kenta"], []),
    ("冲本优大", ["Yudai OKIMOTO", "OKIMOTO Yudai"], []),
    ("山口茜", ["Akane YAMAGUCHI", "YAMAGUCHI Akane"], ["小马达"]),
    ("宫崎友花", ["Tomoka MIYAZAKI", "MIYAZAKI Tomoka"], ["宫崎"]),
    ("奥原希望", ["Nozomi OKUHARA", "OKUHARA Nozomi"], ["奥原"]),
    ("郡司莉子", ["Riko GUNJI", "GUNJI Riko"], []),
    ("明地阳菜", ["Hina AKECHI", "AKECHI Hina"], []),
    ("仁平菜月", ["Natsuki NIDAIRA", "NIDAIRA Natsuki"], []),
    ("保木卓朗", ["Takuro HOKI", "HOKI Takuro"], []),
    ("小林优吾", ["Yugo KOBAYASHI", "KOBAYASHI Yugo"], []),
    ("福岛由纪", ["Yuki FUKUSHIMA", "FUKUSHIMA Yuki"], []),
    ("松本麻佑", ["Mayu MATSUMOTO", "MATSUMOTO Mayu"], []),
    ("岩永铃", ["Rin IWANAGA", "IWANAGA Rin"], []),
    ("中西贵映", ["Kie NAKANISHI", "NAKANISHI Kie"], []),
    ("广田彩花", ["Sayaka HIROTA", "HIROTA Sayaka"], []),
    ("樱本绚子", ["Ayako SAKURAMOTO", "SAKURAMOTO Ayako"], []),
    ("松山奈未", ["Nami MATSUYAMA", "MATSUYAMA Nami"], []),
    ("志田千阳", ["Chiharu SHIDA", "SHIDA Chiharu"], ["志田"]),
    ("五十岚有纱", ["Arisa IGARASHI", "IGARASHI Arisa", "Arisa HIGASHINO", "HIGASHINO Arisa"], ["东野有纱"]),
    ("渡边勇大", ["Yuta WATANABE", "WATANABE Yuta"], ["东渡"]),
    ("田口真彩", ["Maya TAGUCHI", "TAGUCHI Maya"], []),
    ("古贺辉", ["Akira KOGA", "KOGA Akira"], []),
    ("斋藤夏", ["Natsu SAITO", "SAITO Natsu"], []),
    ("霜上雄一", ["Yuichi SHIMOGAMI", "SHIMOGAMI Yuichi"], []),
    ("保原彩夏", ["Sayaka HOBARA", "HOBARA Sayaka"], []),
    ("广上瑠依", ["Rui HIROKAMI", "HIROKAMI Rui"], []),
    # === 丹麦 / 欧洲 ===
    ("安赛龙", ["Viktor AXELSEN", "AXELSEN Viktor"], ["阿萨尔森", "维克托·阿萨尔森", "阿克塞尔森", "龙王"]),
    ("安东森", ["Anders ANTONSEN", "ANTONSEN Anders"], ["安童生", "安德斯·安东森"]),
    ("格姆克", ["Rasmus GEMKE", "GEMKE Rasmus"], ["杰姆克", "拉斯穆斯·格姆克"]),
    ("阿斯特鲁普", ["Kim ASTRUP", "ASTRUP Kim"], ["金·阿斯特鲁普"]),
    ("拉斯姆森", ["Anders Skaarup RASMUSSEN", "RASMUSSEN Anders Skaarup", "Anders RASMUSSEN"], ["安德斯·拉斯姆森"]),
    ("克里斯蒂安森", ["Mathias CHRISTIANSEN", "CHRISTIANSEN Mathias"], ["马蒂亚斯"]),
    ("博尔", ["Alexandra BØJE", "Alexandra BOJE", "BOJE Alexandra"], ["博耶", "亚历山德拉·博尔"]),
    ("莱恩", ["Line Højmark KJAERSFELDT", "Line KJAERSFELDT", "KJAERSFELDT Line"], ["杰克斯菲德", "凯尔斯菲尔特"]),
    ("克里斯托弗森", ["Line CHRISTOPHERSEN", "CHRISTOPHERSEN Line"], []),
    ("米娅", ["Mia BLICHFELDT", "BLICHFELDT Mia"], ["布里西费尔特", "布利希费尔特"]),
    ("拉尼尔", ["Alex LANIER", "LANIER Alex"], ["亚历克斯·拉尼尔", "拉尼耶"]),
    ("小波波夫", ["Christo POPOV", "POPOV Christo"], ["克里斯托·波波夫", "波波夫"]),
    ("大波波夫", ["Toma Junior POPOV", "POPOV Toma Junior"], ["托马·波波夫", "波波夫"]),
    ("吉凯尔", ["Thom GICQUEL", "GICQUEL Thom"], ["汤姆·吉凯尔", "吉奎尔"]),
    ("德尔吕", ["Delphine DELRUE", "DELRUE Delphine"], ["德尔鲁"]),
    ("本·莱恩", ["Ben LANE", "LANE Ben"], ["莱恩"]),
    ("文迪", ["Sean VENDY", "VENDY Sean"], ["肖恩·文迪"]),
    ("斯托伊娃姐妹", ["Gabriela STOEVA", "STOEWA Gabriela"], ["加布里埃拉·斯托伊娃"]),
    ("吉尔莫", ["Kirsty GILMOUR", "GILMOUR Kirsty"], ["克里斯蒂·吉尔莫"]),
    ("阮日", ["Nhat NGUYEN", "NGUYEN Nhat"], []),
    # === 泰国 / 东南亚 / 印度 / 美洲 ===
    ("昆拉武特", ["Kunlavut VITIDSARN", "VITIDSARN Kunlavut"], ["坤拉武特", "昆拉", "昆昆", "维提讪"]),
    ("因达农", ["Ratchanok INTANON", "INTANON Ratchanok"], ["拉差诺", "拉差诺·因达农", "小拉"]),
    ("李美妙", ["Pornpawee CHOCHUWONG", "CHOCHUWONG Pornpawee"], ["磋楚沃", "波恩帕薇"]),
    ("革通", ["Supanida KATETHONG", "KATETHONG Supanida"], ["苏帕尼达", "卡特通"]),
    ("布桑南", ["Busanan ONGBAMRUNGPHAN", "ONGBAMRUNGPHAN Busanan"], ["布桑兰", "翁巴本攀"]),
    ("碧查梦", ["Pitchamon OPATNIPUTH", "OPATNIPUTH Pitchamon"], ["欧帕妮普"]),
    ("德差波", ["Dechapol PUAVARANUKROH", "PUAVARANUKROH Dechapol"], ["德查波", "德差波尔"]),
    ("苏皮萨拉", ["Supissara PAEWSAMPRAN", "PAEWSAMPRAN Supissara"], ["素比莎拉"]),
    ("沙西丽", ["Sapsiree TAERATTANACHAI", "TAERATTANACHAI Sapsiree"], ["萨普斯莉", "莎西丽"]),
    ("帕克卡波", ["Pakkapon TEERARATSAKUL", "TEERARATSAKUL Pakkapon"], ["帕卡蓬"]),
    ("帕尼查蓬", ["Panitchaphon TEERARATSAKUL", "TEERARATSAKUL Panitchaphon"], []),
    ("乔纳坦", ["Jonatan CHRISTIE", "CHRISTIE Jonatan"], ["克里斯蒂", "乔纳坦·克里斯蒂", "柯震东"]),
    ("金廷", ["Anthony Sinisuka GINTING", "GINTING Anthony Sinisuka", "Anthony GINTING"], ["金庭", "安东尼·金廷"]),
    ("法汉", ["Alwi FARHAN", "FARHAN Alwi"], ["阿尔维·法汉"]),
    ("乌拜迪拉", ["Moh. Zaki UBAIDILLAH", "Zaki UBAIDILLAH"], []),
    ("玛丽斯卡", ["Gregoria Mariska TUNJUNG", "TUNJUNG Gregoria Mariska", "Gregoria TUNJUNG"], ["东宗", "图恩琼", "玛莉丝卡"]),
    ("瓦尔达尼", ["Putri Kusuma WARDANI", "WARDANI Putri Kusuma"], ["普特里·瓦尔达尼", "沃达尼"]),
    ("阿尔菲安", ["Fajar ALFIAN", "ALFIAN Fajar"], ["法加尔", "法贾尔"]),
    ("菲克里", ["Muhammad Shohibul FIKRI", "FIKRI Muhammad Shohibul"], ["菲克里"]),
    ("卡尔南多", ["Leo Rolly CARNANDO", "CARNANDO Leo Rolly"], ["卡南多"]),
    ("马丁", ["Daniel MARTHIN", "MARTHIN Daniel"], []),
    ("古塔马", ["Sabar Karyaman GUTAMA", "GUTAMA Sabar Karyaman"], ["萨巴尔"]),
    ("伊斯法哈尼", ["Moh Reza Pahlevi ISFAHANI", "ISFAHANI Moh Reza Pahlevi"], ["雷扎"]),
    ("普拉蒂维", ["Amallia Cahaya PRATIWI", "PRATIWI Amallia Cahaya"], ["阿玛莉亚"]),
    ("拉马丹蒂", ["Siti Fadia Silva RAMADHANTI", "RAMADHANTI Siti Fadia Silva"], ["法迪亚", "拉玛丹蒂"]),
    ("李梓嘉", ["LEE Zii Jia", "Lee Ziijia"], ["小李", "梓嘉"]),
    ("梁峻豪", ["LEONG Jun Hao", "Leong Junhao"], []),
    ("谢定峰", ["Aaron CHIA", "CHIA Aaron"], []),
    ("苏伟译", ["SOH Wooi Yik", "Soh Wooiyik"], []),
    ("吴世飞", ["GOH Sze Fei", "Goh Szefei"], []),
    ("伊祖丁", ["Nur IZZUDDIN", "IZZUDDIN Nur"], ["努尔·伊祖丁"]),
    ("万炜聪", ["MAN Wei Chong", "Man Weichong"], ["聪文"]),
    ("郑凯文", ["TEE Kai Wun", "Tee Kaiwun"], ["聪文"]),
    ("陈康乐", ["Pearly TAN", "TAN Pearly"], []),
    ("蒂娜", ["THINAAH Muralitharan", "Muralitharan THINAAH", "THINAAH"], ["穆拉利塔兰"]),
    ("陈堂杰", ["CHEN Tang Jie", "Chen Tangjie"], []),
    ("杜颐沩", ["TOH Ee Wei", "Toh Eewei"], ["杜依蔚"]),
    ("吴埙阀", ["GOH Soon Huat", "Goh Soonhuat"], []),
    ("赖洁敏", ["LAI Shevon Jemie", "Shevon Jemie LAI"], []),
    ("许邦荣", ["HOO Pang Ron", "Hoo Pangron"], []),
    ("赖沛君", ["LAI Pei Jing", "Lai Peijing"], []),
    ("骆建佑", ["LOH Kean Yew", "Loh Keanyew"], ["骆健佑"]),
    ("郑加恒", ["Jia Heng TEH", "TEH Jia Heng", "Jason TEH"], []),
    ("杨佳敏", ["YEO Jia Min", "Yeo Jiamin"], []),
    ("拉克什亚", ["Lakshya SEN", "SEN Lakshya"], ["森", "拉克什亚·森", "拉什亚"]),
    ("辛杜", ["PUSARLA V. Sindhu", "PV Sindhu", "P. V. Sindhu", "SINDHU P. V."], ["辛德胡", "普萨拉·辛杜"]),
    ("普兰诺伊", ["PRANNOY H. S.", "H. S. PRANNOY", "HS Prannoy"], ["普拉诺伊"]),
    ("斯里坎特", ["KIDAMBI Srikanth", "Srikanth KIDAMBI"], ["基达姆比"]),
    ("兰基雷迪", ["Satwiksairaj RANKIREDDY", "RANKIREDDY Satwiksairaj"], ["萨特维克", "黑塔"]),
    ("谢提", ["Chirag SHETTY", "SHETTY Chirag"], ["奇拉格·谢提", "黑塔"]),
    ("赖浩俊", ["Victor LAI", "LAI Victor"], []),
    ("李文珊", ["Michelle LI", "LI Michelle"], []),
    ("杨灿", ["Brian YANG", "YANG Brian"], []),
    ("张蓓雯", ["Beiwen ZHANG", "ZHANG Beiwen"], []),
    ("阮翠玲", ["NGUYEN Thuy Linh", "Thuy Linh NGUYEN"], []),
]

# 双打组合常用中文昵称（跨平台简称）
BWF_PAIR_NICKNAMES: dict[tuple[str, str], list[str]] = {
    ("liangweikeng", "wangchang"): ["梁王", "梁王组合"],
    ("fengyanzhe", "huangdongping"): ["凤凰", "凤凰组合"],
    ("jiangzhenbang", "weiyaxin"): ["酱板鸭", "丫邦", "邦丫"],
    ("liushengshu", "tanning"): ["圣坛", "圣坛组合"],
    ("chenqingchen", "jiayifan"): ["凡尘", "凡尘组合"],
    ("zhengsiwei", "huangyaqiong"): ["雅思", "雅思组合"],
    ("chenboyang", "liuyi"): ["一百分", "一百分组合"],
    ("hejiting", "renxiangyu"): ["任何", "任何组合"],
    ("guoxinwa", "chenfanghui"): ["娃卉", "新卉"],
    ("chengxing", "zhangchi"): ["星驰", "星驰组合"],
    ("aaronchia", "sohwooiyik"): ["谢苏", "谢苏组合"],
    ("gohszefei", "nurizzuddin"): ["飞丁", "飞丁组合"],
    ("manweichong", "teekaiwun"): ["聪文", "聪文组合"],
    ("kimwonho", "seoseungjae"): ["金徐", "金徐组合"],
    ("baekhana", "leesohee"): ["白李", "白李组合"],
    ("pearlytan", "thinaahmuralitharan"): ["乐蒂", "乐蒂组合"],
    ("chiragshetty", "satwiksairajrankireddy"): ["黑塔", "印度双塔"],
    ("andersskaaruprasmussen", "kimastrup"): ["小黄人"],
    ("fajaralfian", "muhammadshohibulfikri"): ["双阿"],
    ("tangchunman", "tseyingsuet"): ["邓谢", "邓谢组合"],
    ("chentangjie", "toheewei"): ["杰蔚", "杰蔚组合"],
    ("gohsoonhuat", "laishevonjemie"): ["阀敏", "夫妻档"],
    ("chiharushida", "namimatsuyama"): ["山羊", "山羊组合"],
    ("arisaigarashi", "chiharushida"): ["志田东野", "五十岚志田"],
    ("takurohoki", "yugokobayashi"): ["保木小林", "小保姆"],
    ("mayumatsumoto", "yukifukushima"): ["福松"],
}

# 休赛/伤病保护排名期间可能暂时掉出前 50 但球迷常搜的明星兜底名单
BWF_STAR_FALLBACKS: list[tuple[str, str, str, str, str]] = [
    ("MS", "Viktor AXELSEN", "Denmark", "https://img.bwfbadminton.com/image/upload/v1697434685/assets/players/thumbnail/25831.jpg", ""),
    ("MS", "Anthony Sinisuka GINTING", "Indonesia", "", ""),
    ("WS", "HAN Yue", "China", "", ""),
    ("WS", "GAO Fang Jie", "China", "", ""),
    ("WS", "Gregoria Mariska TUNJUNG", "Indonesia", "", ""),
    ("WS", "TAI Tzu Ying", "Chinese Taipei", "", ""),
    ("WD", "CHEN Qing Chen / JIA Yi Fan", "China", "", ""),
    ("WD", "Nami MATSUYAMA / Chiharu SHIDA", "Japan", "", ""),
    ("XD", "ZHENG Si Wei / HUANG Ya Qiong", "China", "", ""),
]


def _bwf_ascii_tokens(name: str) -> list[str]:
    norm = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii").lower()
    return [t for t in re.split(r"[^a-z0-9]+", norm) if t]


def _bwf_compact(name: str) -> str:
    return "".join(_bwf_ascii_tokens(name))


def _bwf_sorted_sig(name: str) -> str:
    return " ".join(sorted(_bwf_ascii_tokens(name)))


def _build_bwf_lookup() -> tuple[dict[str, tuple[str, str, list[str]]], dict[str, tuple[str, str, list[str]]]]:
    by_compact: dict[str, tuple[str, str, list[str]]] = {}
    by_sorted: dict[str, tuple[str, str, list[str]]] = {}
    for zh_name, en_variants, zh_aliases in BWF_INDIVIDUAL_SPECS:
        canonical_id = _bwf_compact(en_variants[0])
        all_aliases = list(dict.fromkeys(en_variants + zh_aliases + [zh_name]))
        info = (canonical_id, zh_name, all_aliases)
        for ev in en_variants:
            comp = _bwf_compact(ev)
            if comp:
                by_compact[comp] = info
            sig = _bwf_sorted_sig(ev)
            if sig:
                by_sorted[sig] = info
    return by_compact, by_sorted


_BWF_BY_COMPACT, _BWF_BY_SORTED = _build_bwf_lookup()


def resolve_bwf_person(raw_name: str) -> tuple[str, str, list[str]]:
    """返回 (canonical_id, display_zh_or_en, aliases)。支持姓名顺序颠倒与音译变体。"""
    cleaned = re.sub(r"\s+", " ", (raw_name or "").strip())
    if not cleaned:
        return "", "", []
    comp = _bwf_compact(cleaned)
    if comp in _BWF_BY_COMPACT:
        return _BWF_BY_COMPACT[comp]
    sig = _bwf_sorted_sig(cleaned)
    if sig in _BWF_BY_SORTED:
        return _BWF_BY_SORTED[sig]
    # 未知选手：以排序 token 去空格作为稳定 ID，兼容 First LAST / LAST First
    fallback_id = "".join(sorted(_bwf_ascii_tokens(cleaned))) or comp or cleaned.lower()
    return fallback_id, cleaned, [cleaned]


def resolve_bwf_side(raw_side: str) -> tuple[str, str, str, list[str]]:
    """解析单打选手或双打组合，返回 (team_key, display_name, en_name, aliases)。"""
    cleaned = re.sub(r"\s+", " ", (raw_side or "").strip())
    if not cleaned or cleaned.lower() in ("tbd", "待定", "具体对阵待开赛公布"):
        return "", cleaned or "待定", cleaned or "TBD", []

    parts = [p.strip() for p in re.split(r"\s*/\s*", cleaned) if p.strip()]
    ids: list[str] = []
    displays: list[str] = []
    aliases: list[str] = [cleaned]
    for p in parts:
        pid, disp, pals = resolve_bwf_person(p)
        if pid:
            ids.append(pid)
        displays.append(disp or p)
        aliases.extend(pals)
        comp = _bwf_compact(p)
        if comp:
            aliases.append(comp)

    sorted_ids = sorted(ids)
    key = f"badminton:{'+'.join(sorted_ids)}" if sorted_ids else ""
    display_name = " / ".join(displays)
    if len(sorted_ids) == 2:
        pair_key = (sorted_ids[0], sorted_ids[1])
        aliases.extend(BWF_PAIR_NICKNAMES.get(pair_key, []))
    # 去重
    dedup_aliases: list[str] = []
    seen_al: set[str] = set()
    for a in aliases:
        a_s = (a or "").strip()
        if a_s and a_s not in (display_name, cleaned) and a_s.lower() not in seen_al:
            seen_al.add(a_s.lower())
            dedup_aliases.append(a_s)
    return key, display_name, cleaned, dedup_aliases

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


def canonical_team_key(category: str, name: str) -> str:
    cleaned = re.sub(r"\s+", " ", (name or "").strip()).lower()
    if not cleaned or cleaned in ("tbd", "待定"):
        return ""
    if category == "cs2":
        cleaned = CS2_TEAM_CANONICAL_MAP.get(cleaned, cleaned)
    return f"{category}:{cleaned}"


def build_review_links(
    category: str,
    home_name: str,
    away_name: str,
    slug: str | None = None,
) -> list[dict[str, str]]:
    """构造国内主流体育/电竞社区的公开赛后讨论与评论检索入口（纯公开 URL，不做任何非法抓取）。"""
    h = (home_name or "").strip()
    a = (away_name or "").strip()
    invalid = {"", "tbd", "待定", "具体对阵待开赛公布"}
    if h.lower() in invalid or a.lower() in invalid:
        return []

    if category == "football":
        q = urllib.parse.quote(f"{h} {a}")
        return [
            {"label": "虎扑赛后热议", "url": f"https://bbs.hupu.com/search?q={q}"},
            {"label": "B站赛后评论", "url": f"https://search.bilibili.com/all?keyword={q}"},
        ]
    if category == "cs2":
        q = urllib.parse.quote(f"CS2 {h} {a}")
        links = [
            {"label": "虎扑 CS2 热议", "url": f"https://bbs.hupu.com/search?q={q}"},
            {"label": "B站赛后复盘", "url": f"https://search.bilibili.com/all?keyword={q}"},
        ]
        if slug:
            links.append({"label": "BO3.gg 赛后数据", "url": f"https://bo3.gg/matches/{slug}"})
        return links
    if category == "badminton":
        q = urllib.parse.quote(f"{h} {a}")
        q_bili = urllib.parse.quote(f"羽毛球 {h} {a}")
        return [
            {"label": "虎扑羽毛球热议", "url": f"https://bbs.hupu.com/search?q={q}"},
            {"label": "B站赛后评论", "url": f"https://search.bilibili.com/all?keyword={q_bili}"},
        ]
    return []


def football_watch_links(sub_category: str, home_zh: str, away_zh: str) -> list[dict[str, str]]:
    query = urllib.parse.quote(f"{home_zh} {away_zh}")
    league_title_map = {
        "epl": "英超",
        "laliga": "西甲",
        "seriea": "意甲",
        "bundesliga": "德甲",
        "ligue1": "法甲",
        "ucl": "欧冠",
    }
    label = league_title_map.get(sub_category, "足球")
    links: list[dict[str, str]] = []
    if sub_category == "ucl":
        links.append({"label": "爱奇艺体育（欧冠）", "url": "https://sports.iqiyi.com/"})
        links.append({"label": "咪咕视频", "url": "https://www.miguvideo.com/p/home/16ed73096e0244d1ba1034d973a020fe"})
        links.append({"label": "央视频", "url": "https://www.yangshipin.cn/"})
    else:
        links.append({"label": f"咪咕视频（{label}）", "url": "https://www.miguvideo.com/p/home/16ed73096e0244d1ba1034d973a020fe"})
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


def register_team_entry(
    catalog: dict[str, dict[str, Any]],
    category: str,
    sub_category: str,
    league_label: str,
    name_zh: str,
    name_en: str,
    logo: str = "",
) -> str:
    key = canonical_team_key(category, name_zh)
    if not key:
        return ""
    entry = catalog.get(key)
    if category == "football":
        aliases = set(FOOTBALL_TEAM_ALIASES.get(name_zh, []))
    elif category == "cs2":
        aliases = set(CS2_TEAM_ALIASES.get(key, []))
    else:
        aliases = set()
    if name_en and name_en != name_zh:
        aliases.add(name_en)

    if entry is None:
        catalog[key] = {
            "key": key,
            "category": category,
            "sub_category": sub_category,
            "league": league_label,
            "leagues": [league_label] if league_label else [],
            "name": name_zh,
            "en": name_en or name_zh,
            "aliases": sorted(aliases),
            "logo": logo or "",
        }
    else:
        # 优先以国内五大联赛作为主联赛标签（而不是欧冠）
        if entry["sub_category"] == "ucl" and sub_category != "ucl":
            entry["sub_category"] = sub_category
            entry["league"] = league_label
        if league_label and league_label not in entry["leagues"]:
            entry["leagues"].append(league_label)
        if not entry["logo"] and logo:
            entry["logo"] = logo
        existing_aliases = set(entry.get("aliases") or [])
        existing_aliases.update(aliases)
        if entry["en"] and entry["en"] != name_en and name_en:
            existing_aliases.add(name_en)
            if len(name_en) > len(entry["en"]):
                existing_aliases.add(entry["en"])
                entry["en"] = name_en
        existing_aliases.discard(entry["name"])
        existing_aliases.discard(entry["en"])
        entry["aliases"] = sorted(existing_aliases)
    return key


def fetch_football_fixturedownload(
    now_utc: datetime,
    team_catalog: dict[str, dict[str, Any]],
    finished_bucket: list[dict[str, Any]] | None = None,
    window_past_days: int = 2,
    window_future_days: int = 28,
) -> list[dict[str, Any]]:
    season = get_football_season_year(now_utc)
    feeds = [
        ("epl", "英超", f"https://fixturedownload.com/feed/json/epl-{season}"),
        ("laliga", "西甲", f"https://fixturedownload.com/feed/json/la-liga-{season}"),
        ("seriea", "意甲", f"https://fixturedownload.com/feed/json/serie-a-{season}"),
        ("bundesliga", "德甲", f"https://fixturedownload.com/feed/json/bundesliga-{season}"),
        ("ligue1", "法甲", f"https://fixturedownload.com/feed/json/ligue-1-{season}"),
        ("ucl", "欧冠", f"https://fixturedownload.com/feed/json/champions-league-{season}"),
    ]

    start_bound = now_utc - timedelta(days=window_past_days)
    finished_start_bound = now_utc - timedelta(days=14)
    end_bound = now_utc + timedelta(days=window_future_days)
    ucl_end_bound = now_utc + timedelta(days=45)

    matches: list[dict[str, Any]] = []
    for sub_cat, league_label, url in feeds:
        try:
            log(f"抓取足球数据: {league_label} ({url})")
            raw_list = http_get_json(url)
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"FixtureDownload {sub_cat} 获取失败: {exc}")
            continue

        if not isinstance(raw_list, list):
            continue

        # 先登记整个赛季的所有球队，确保休赛期/冬歇期也能搜到并关注任意球队
        for row in raw_list:
            for side_field in ("HomeTeam", "AwayTeam"):
                t_en = (row.get(side_field) or "").strip()
                if not t_en:
                    continue
                t_zh = translate_football_team(t_en)
                register_team_entry(
                    team_catalog,
                    category="football",
                    sub_category=sub_cat,
                    league_label=league_label,
                    name_zh=t_zh,
                    name_en=t_en,
                    logo=resolve_football_logo(t_en),
                )

        upper_bound = ucl_end_bound if sub_cat == "ucl" else end_bound
        kept = 0
        for row in raw_list:
            date_str = row.get("DateUtc")
            home_en = (row.get("HomeTeam") or "").strip()
            away_en = (row.get("AwayTeam") or "").strip()
            if not date_str or not home_en or not away_en:
                continue

            try:
                dt_utc = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=UTC)
            except ValueError:
                continue

            in_main_window = start_bound <= dt_utc <= upper_bound
            in_finished_window = finished_bucket is not None and (finished_start_bound <= dt_utc <= now_utc)
            if not in_main_window and not in_finished_window:
                continue

            home_zh = translate_football_team(home_en)
            away_zh = translate_football_team(away_en)
            home_key = canonical_team_key("football", home_zh)
            away_key = canonical_team_key("football", away_zh)
            h_score = row.get("HomeTeamScore")
            a_score = row.get("AwayTeamScore")
            status = determine_football_status(dt_utc, h_score, a_score, now_utc)
            score_str = f"{h_score} - {a_score}" if (h_score is not None and a_score is not None) else None

            round_num = row.get("RoundNumber")
            round_label = f"第 {round_num} 轮" if round_num else ""
            highlight = (
                sub_cat == "ucl"
                or (home_zh in FOOTBALL_BIG_CLUBS)
                or (away_zh in FOOTBALL_BIG_CLUBS)
            )

            tags = [league_label]
            for tz in (home_zh, away_zh):
                for alias in FOOTBALL_TEAM_ALIASES.get(tz, [])[:2]:
                    if alias not in tags:
                        tags.append(alias)

            times = format_times(dt_utc)
            entry = {
                "id": f"fb-{sub_cat}-{season}-{row.get('MatchNumber', kept)}",
                "category": "football",
                "sub_category": sub_cat,
                "league": league_label,
                "round": round_label,
                "title": f"{home_zh} vs {away_zh}",
                "home": {"key": home_key, "name": home_zh, "en": home_en, "logo": resolve_football_logo(home_en)},
                "away": {"key": away_key, "name": away_zh, "en": away_en, "logo": resolve_football_logo(away_en)},
                "venue": row.get("Location") or "",
                "status": status,
                "score": score_str,
                "highlight": highlight,
                "tags": tags,
                "watch_links": football_watch_links(sub_cat, home_zh, away_zh),
                "review_links": build_review_links("football", home_zh, away_zh),
                "source": "FixtureDownload",
                **times,
            }
            if in_main_window:
                matches.append(entry)
                kept += 1
            if in_finished_window and status == "finished" and score_str is not None:
                finished_bucket.append(entry)
        log(f"  -> {league_label} 收录 {kept} 场")

    return matches


def fetch_football_data_org(
    api_key: str,
    now_utc: datetime,
    team_catalog: dict[str, dict[str, Any]],
    finished_bucket: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """可选官方免费 API: football-data.org v4（若配置 FOOTBALL_DATA_API_KEY 环境变量则启用）"""
    if not api_key:
        return []
    date_from = (now_utc - timedelta(days=10)).strftime("%Y-%m-%d")
    date_to = (now_utc + timedelta(days=28)).strftime("%Y-%m-%d")
    main_past_bound = now_utc - timedelta(days=2)
    comps = [
        ("epl", "英超", "PL"),
        ("laliga", "西甲", "PD"),
        ("seriea", "意甲", "SA"),
        ("bundesliga", "德甲", "BL1"),
        ("ligue1", "法甲", "FL1"),
        ("ucl", "欧冠", "CL"),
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
    for sub_cat, league_label, code in comps:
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
            utc_str = m.get("utcDate")
            if not utc_str:
                continue
            try:
                dt_utc = datetime.fromisoformat(utc_str.replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                continue

            home_zh = translate_football_team(home_en)
            away_zh = translate_football_team(away_en)
            home_logo = m.get("homeTeam", {}).get("crest", "") or resolve_football_logo(home_en)
            away_logo = m.get("awayTeam", {}).get("crest", "") or resolve_football_logo(away_en)
            home_key = register_team_entry(team_catalog, "football", sub_cat, league_label, home_zh, home_en, home_logo)
            away_key = register_team_entry(team_catalog, "football", sub_cat, league_label, away_zh, away_en, away_logo)

            ft = m.get("score", {}).get("fullTime", {})
            h_s, a_s = ft.get("home"), ft.get("away")
            score_str = f"{h_s} - {a_s}" if (h_s is not None and a_s is not None) else None
            status = status_map.get(m.get("status", ""), "upcoming")
            matchday = m.get("matchday")

            highlight = (
                sub_cat == "ucl"
                or (home_zh in FOOTBALL_BIG_CLUBS)
                or (away_zh in FOOTBALL_BIG_CLUBS)
            )
            tags = [league_label]
            for tz in (home_zh, away_zh):
                for alias in FOOTBALL_TEAM_ALIASES.get(tz, [])[:2]:
                    if alias not in tags:
                        tags.append(alias)

            entry = {
                "id": f"fb-fd-{m.get('id')}",
                "category": "football",
                "sub_category": sub_cat,
                "league": league_label,
                "round": f"第 {matchday} 轮" if matchday else "",
                "title": f"{home_zh} vs {away_zh}",
                "home": {"key": home_key, "name": home_zh, "en": home_en, "logo": home_logo},
                "away": {"key": away_key, "name": away_zh, "en": away_en, "logo": away_logo},
                "venue": "",
                "status": status,
                "score": score_str,
                "highlight": highlight,
                "tags": tags,
                "watch_links": football_watch_links(sub_cat, home_zh, away_zh),
                "review_links": build_review_links("football", home_zh, away_zh),
                "source": "football-data.org",
                **format_times(dt_utc),
            }
            if dt_utc >= main_past_bound:
                matches.append(entry)
            if finished_bucket is not None and status == "finished" and score_str is not None:
                finished_bucket.append(entry)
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

                p1_raw, p1_cc, p1_flag = bwf_player_names(m.get("team1"))
                p2_raw, p2_cc, p2_flag = bwf_player_names(m.get("team2"))
                p1_key, p1_disp, p1_en, p1_aliases = resolve_bwf_side(p1_raw)
                p2_key, p2_disp, p2_en, p2_aliases = resolve_bwf_side(p2_raw)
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
                    "sub_category": f"bwf_{ev_code.lower()}" if ev_code in ("MS", "WS", "MD", "WD", "XD") else "bwf_match",
                    "league": tmt_name,
                    "round": f"{ev_zh} · {rnd}".strip(" ·"),
                    "title": f"{p1_disp} vs {p2_disp}",
                    "home": {"key": p1_key, "name": p1_disp, "en": p1_en, "country": p1_cc, "logo": p1_flag},
                    "away": {"key": p2_key, "name": p2_disp, "en": p2_en, "country": p2_cc, "logo": p2_flag},
                    "venue": f"{t.get('city') or ''} {court}".strip(),
                    "status": status,
                    "score": score_str,
                    "highlight": bool(has_chn or is_tv_court),
                    "tags": tags,
                    "note": cat,
                    "watch_links": bwf_watch_links(tmt_name, tmt_url),
                    "review_links": build_review_links("badminton", p1_disp, p2_disp),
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


def _strip_html_tags(raw: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw or "")).strip()


def fetch_bwf_top50_players(
    team_catalog: dict[str, dict[str, Any]],
    prev_cache: dict[str, Any],
) -> None:
    """抓取 BWF 官方五个单项（男单/女单/男双/女双/混双）世界排名前 50 选手/组合，录入关注目录。"""
    bwf_headers = {
        "Origin": "https://bwfworldtour.bwfbadminton.com",
        "Referer": "https://bwfworldtour.bwfbadminton.com/",
    }
    disciplines = [
        ("MS", "bwf_ms", "羽·男单", 6, "false"),
        ("WS", "bwf_ws", "羽·女单", 7, "false"),
        ("MD", "bwf_md", "羽·男双", 8, "true"),
        ("WD", "bwf_wd", "羽·女双", 9, "true"),
        ("XD", "bwf_xd", "羽·混双", 10, "true"),
    ]
    base_draw = int(time.time()) % 800000
    fetched_total = 0

    for idx, (ev_code, sub_cat, league_label, cat_id, dbl) in enumerate(disciplines):
        url = (
            "https://extranet-lv.bwfbadminton.com/api/vue-rankingtable"
            f"?rankId=2&catId={cat_id}&publicationId=0&doubles={dbl}"
            f"&searchKey=&pageKey=50&page=1&drawCount={base_draw + idx + 1}"
        )
        try:
            log(f"抓取 BWF {league_label} 世界前 50 选手目录")
            data = http_get_json(url, bwf_headers)
            time.sleep(REQUEST_DELAY_SEC)
        except Exception as exc:
            log(f"BWF {league_label} 排名获取失败: {exc}")
            continue

        rows = (data.get("results") or {}).get("data") or []
        for r in rows[:50]:
            p1 = r.get("player1_model") or {}
            p2 = r.get("player2_model") or {}
            n1 = _strip_html_tags(p1.get("name_display_bold"))
            n2 = _strip_html_tags(p2.get("name_display_bold"))
            if not n1:
                continue
            raw_name = f"{n1} / {n2}" if n2 else n1
            key, disp_name, en_name, aliases = resolve_bwf_side(raw_name)
            if not key:
                continue

            rank_num = r.get("rank")
            try:
                rank_int = int(rank_num) if rank_num is not None else 999
            except (TypeError, ValueError):
                rank_int = 999

            c1_en = ((r.get("p1_country_model") or {}).get("name") or "").strip()
            country_zh = BWF_COUNTRY_ZH.get(c1_en, c1_en)
            avatar_url = ((p1.get("avatar") or {}).get("url_cloudinary") or "").strip()
            if country_zh and country_zh not in aliases:
                aliases.append(country_zh)

            existing = team_catalog.get(key)
            if existing is None:
                team_catalog[key] = {
                    "key": key,
                    "category": "badminton",
                    "sub_category": sub_cat,
                    "league": league_label,
                    "leagues": [league_label],
                    "rank": rank_int,
                    "country": country_zh,
                    "name": disp_name,
                    "en": en_name,
                    "aliases": aliases,
                    "logo": avatar_url,
                }
            else:
                if league_label not in existing.get("leagues", []):
                    existing.setdefault("leagues", []).append(league_label)
                if rank_int < existing.get("rank", 999):
                    existing["rank"] = rank_int
                if not existing.get("logo") and avatar_url:
                    existing["logo"] = avatar_url
                merged_al = list(dict.fromkeys((existing.get("aliases") or []) + aliases))
                existing["aliases"] = merged_al
            fetched_total += 1

    if fetched_total == 0:
        for t in prev_cache.get("teams", []):
            if isinstance(t, dict) and t.get("key") and t.get("category") == "badminton":
                team_catalog.setdefault(t["key"], t)
        log("BWF 排名接口暂不可用，沿用上次缓存的羽毛球选手目录")
    else:
        log(f"  -> BWF 五个单项世界前 50 共收录 {fetched_total} 名/对选手")

    # 补充因伤病/保护排名暂时跌出前 50 的知名羽球明星
    disc_meta = {
        "MS": ("bwf_ms", "羽·男单"),
        "WS": ("bwf_ws", "羽·女单"),
        "MD": ("bwf_md", "羽·男双"),
        "WD": ("bwf_wd", "羽·女双"),
        "XD": ("bwf_xd", "羽·混双"),
    }
    for ev_code, raw_name, country_en, avatar_url, _ in BWF_STAR_FALLBACKS:
        key, disp_name, en_name, aliases = resolve_bwf_side(raw_name)
        if not key or key in team_catalog:
            continue
        sub_cat, league_label = disc_meta[ev_code]
        country_zh = BWF_COUNTRY_ZH.get(country_en, country_en)
        if country_zh and country_zh not in aliases:
            aliases.append(country_zh)
        team_catalog[key] = {
            "key": key,
            "category": "badminton",
            "sub_category": sub_cat,
            "league": league_label,
            "leagues": [league_label],
            "rank": 99,
            "country": country_zh,
            "name": disp_name,
            "en": en_name,
            "aliases": aliases,
            "logo": avatar_url,
        }


# CS2 战队名称归一化（兼容 BO3.gg 与 PandaScore 不同命名）
CS2_TEAM_CANONICAL_MAP: dict[str, str] = {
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
    "fnatic": "fnatic",
}

# CS2 热门战队中文简称与绰号别名（支持中英文搜索）
CS2_TEAM_ALIASES: dict[str, list[str]] = {
    "cs2:tyloo": ["天禄", "CNCS"],
    "cs2:lynn vision": ["LVG", "天命", "CNCS"],
    "cs2:rare atom": ["RA", "原子", "CNCS"],
    "cs2:steel helmet": ["钢盔", "CNCS"],
    "cs2:wings up": ["WUP", "CNCS"],
    "cs2:bc.game": ["BCG", "BC.Game Esports"],
    "cs2:faze": ["FaZe Clan", "银河战舰", "费兹"],
    "cs2:vitality": ["小蜜蜂", "蜜蜂", "Team Vitality", "VIT"],
    "cs2:spirit": ["绿龙", "Team Spirit", "TS"],
    "cs2:natus vincere": ["NAVI", "天生赢家"],
    "cs2:g2": ["G2 Esports", "鸡二", "武士"],
    "cs2:mouz": ["老鼠", "mousesports"],
    "cs2:falcons": ["猎鹰", "Team Falcons"],
    "cs2:furia": ["黑豹", "巴西黑豹"],
    "cs2:the mongolz": ["蒙古队", "蒙古", "MongolZ"],
    "cs2:aurora": ["极光", "Aurora Gaming"],
    "cs2:liquid": ["液体", "Team Liquid", "TL"],
    "cs2:astralis": ["A队", "星队"],
    "cs2:virtus.pro": ["VP", "熊队", "白熊"],
    "cs2:heroic": ["英雄"],
    "cs2:eternal fire": ["EF", "永恒之火"],
    "cs2:ninjas in pyjamas": ["NIP", "睡衣忍者"],
    "cs2:fnatic": ["FNC", "宇宙队"],
    "cs2:big": ["德国战车"],
    "cs2:complexity": ["COL"],
    "cs2:3dmax": ["法国队"],
    "cs2:pain": ["paiN Gaming", "痛苦"],
    "cs2:mibr": ["巴西制造"],
    "cs2:gamerlegion": ["GL"],
    "cs2:imperial": ["帝国"],
    "cs2:flyquest": ["FQ", "澳洲队"],
    "cs2:cloud9": ["C9"],
    "cs2:ence": ["芬兰队"],
    "cs2:betboom": ["BB"],
    "cs2:parivision": ["PV"],
    "cs2:100 thieves": ["100T"],
    "cs2:chinggis warriors": ["成吉思汗", "CW"],
    "cs2:jijiehao": ["集结号"],
}

# 内置热门 CS2 职业战队目录（确保休赛期/无比赛日也可在关注列表搜索并关注）
CS2_FEATURED_TEAMS: list[tuple[str, str]] = [
    # 中国与重点关注战队
    ("TYLOO", "https://files.bo3.gg/uploads/team/757/image/17873415da0f03df35299283b43408d7.png"),
    ("Lynn Vision", "https://files.bo3.gg/uploads/team/476/image/webp-dc07b6696fe9fa7c009eea7649fe1985.webp"),
    ("Rare Atom", "https://files.bo3.gg/uploads/team/2506/image/0953fcf0cbcdfb2817eb106fdf5f14ae.png"),
    ("FaZe", "https://files.bo3.gg/uploads/team/791/image/webp-cdbadd061dbbc67c745592dcac6c71eb.webp"),
    ("BC.Game", "https://files.bo3.gg/uploads/team/10844/image/webp-af00945fca6e79b15d240acc1d1e3148.webp"),
    ("Steel Helmet", "https://files.bo3.gg/uploads/team/1286/image/9646d46cc91c194003cfa724ef54096f.png"),
    ("Wings Up", "https://files.bo3.gg/uploads/team/1078/image/093d3891950cd970a715d6a6f3f36ebd.png"),
    # 世界一线与高人气战队
    ("Vitality", "https://files.bo3.gg/uploads/team/667/image/webp-292c1f6c6dcfca35c7a52da7e02cef0a.webp"),
    ("Spirit", "https://files.bo3.gg/uploads/team/654/image/webp-41b22d18a871d982f8ff87652bbb0fe6.webp"),
    ("Natus Vincere", "https://files.bo3.gg/uploads/team/787/image/webp-ea9885f81f1572c7a6c9fb6cbf747c99.webp"),
    ("MOUZ", "https://files.bo3.gg/uploads/team/765/image/bcbdcf50fb2c79b6ab45b0014300b9e0.png"),
    ("G2", "https://files.bo3.gg/uploads/team/793/image/webp-8f844f6a25c797dfe74b411d147983ff.webp"),
    ("Falcons", "https://files.bo3.gg/uploads/team/2713/image/webp-86fd5a0653183a19cf750d195963ea10.webp"),
    ("FURIA", "https://files.bo3.gg/uploads/team/648/image/webp-e1c203706e78b4167ad6fd6f70eb55bb.webp"),
    ("The MongolZ", "https://files.bo3.gg/uploads/team/736/image/webp-499cad826b4cd83ce22f8bd2b13261d6.webp"),
    ("Aurora", "https://files.bo3.gg/uploads/team/3598/image/webp-49b8df76b0d121cc89c760c1ec16ebea.webp"),
    ("Liquid", "https://files.bo3.gg/uploads/team/790/image/webp-01cca8d35079cb4b21bc25268ac75bae.webp"),
    ("Astralis", "https://files.bo3.gg/uploads/team/794/image/webp-3c221c1ccd05db6a010e09d9f9f0e367.webp"),
    ("Virtus.pro", "https://files.bo3.gg/uploads/team/720/image/webp-7525554b927e72c3a4a5bea3ced72310.webp"),
    ("HEROIC", "https://files.bo3.gg/uploads/team/759/image/webp-1bfbd1b3d4fd35e75a874b7d032a0353.webp"),
    ("Eternal Fire", "https://files.bo3.gg/uploads/team/1527/image/webp-528d013ccb8d81fc2f4725b95ee04516.webp"),
    ("Ninjas in Pyjamas", "https://files.bo3.gg/uploads/team/785/image/webp-d03dcb2f765afe8ad74a619984e5adcd.webp"),
    ("fnatic", "https://files.bo3.gg/uploads/team/786/image/ad89f7dc89e3fa6517672637f67cefb5.png"),
    ("BIG", "https://files.bo3.gg/uploads/team/756/image/webp-4ced024b49ca43268e30797f61272016.webp"),
    ("3DMAX", "https://files.bo3.gg/uploads/team/696/image/webp-4a4503319e0f5ad215490147afddaf50.webp"),
    ("Complexity", "https://files.bo3.gg/uploads/team/703/image/webp-96356cf569fa8ecb0d9f097786dc8791.webp"),
    ("GamerLegion", "https://files.bo3.gg/uploads/team/594/image/webp-bcc947826ef96f444af02ed0ee79c537.webp"),
    ("paiN", "https://files.bo3.gg/uploads/team/637/image/bbca8149e4329579128f8ace16cc729c.png"),
    ("MIBR", "https://files.bo3.gg/uploads/team/755/image/webp-09b2efa76c36256f1084539ae6638f45.webp"),
    ("Imperial", "https://files.bo3.gg/uploads/team/1430/image/webp-c1f2d155d75d6d7f397fb61abb1ce1ad.webp"),
    ("FlyQuest", "https://files.bo3.gg/uploads/team/10398/image/webp-107b435e36c92fdda2ade7d3a01046ae.webp"),
    ("BetBoom", "https://files.bo3.gg/uploads/team/7498/image/webp-0ea46f32f16140a97fa47ed839e5bb69.webp"),
    ("PARIVISION", "https://files.bo3.gg/uploads/team/8171/image/webp-735594256ca5670882480debe25ffb69.webp"),
    ("100 Thieves", "https://files.bo3.gg/uploads/team/464/image/webp-bd818cfc7eab50ef00569e5874b817fe.webp"),
    ("Legacy", "https://files.bo3.gg/uploads/team/8118/image/webp-e4a3b023443f1f3ba4ef588164e73111.webp"),
    ("B8", "https://files.bo3.gg/uploads/team/1539/image/webp-7f1f7b4413ceab164269700c71c0a186.webp"),
    ("Passion UA", "https://files.bo3.gg/uploads/team/7631/image/webp-be111847f9997eaebf26599d77aa1fa6.webp"),
    ("M80", "https://files.bo3.gg/uploads/team/7430/image/webp-962834dcfa8bef22f2c4cbdbf777bfbf.webp"),
    ("Wildcard", "https://files.bo3.gg/uploads/team/6062/image/webp-e27c53242a4d463cf7dc9f32fc597462.webp"),
    ("SAW", "https://files.bo3.gg/uploads/team/312/image/f106fa20c91423d0391f87d277ee3e8d.webp"),
    ("NRG", "https://files.bo3.gg/uploads/team/751/image/webp-87de7c373cc69c650e0011c626ba0709.webp"),
    ("Cloud9", "https://files.bo3.gg/uploads/team/780/image/webp-a869f0111780e4bbda13645ffc52c42e.webp"),
    ("ENCE", "https://files.bo3.gg/uploads/team/754/image/webp-87072c1ac8a305cbfcf0e84cd5a18497.webp"),
    ("OG", "https://files.bo3.gg/uploads/team/395/image/webp-405e26e649db929a08679aa77a8ad21a.webp"),
    ("Monte", "https://files.bo3.gg/uploads/team/3581/image/webp-b166e2cbbc071eafb274a57d53b55353.webp"),
    ("9z", "https://files.bo3.gg/uploads/team/324/image/webp-0c639374c5bbd039126737081088a5fc.webp"),
    ("Nemiga", "https://files.bo3.gg/uploads/team/655/image/webp-998a59d1bbae3fd5e32b1e46a3f6204e.webp"),
    ("Chinggis Warriors", "https://files.bo3.gg/uploads/team/9974/image/webp-13470ab4ee340469f4a8784168a5e295.webp"),
    ("JiJieHao", "https://files.bo3.gg/uploads/team/3869/image/webp-812abeff13fafa120347d9d5de3770dd.webp"),
]

CS2_FEATURED_ORDER: dict[str, int] = {
    canonical_team_key("cs2", name): idx for idx, (name, _) in enumerate(CS2_FEATURED_TEAMS)
}

# CS2 特别关注战队（即使是 B/C 级及以下赛事也保留并高亮显示）
CS2_WATCHED_TEAM_PATTERNS = [
    re.compile(r"tyloo", re.IGNORECASE),
    re.compile(r"lynn\s*vision", re.IGNORECASE),
    re.compile(r"\blvg\b", re.IGNORECASE),
    re.compile(r"rare\s*atom", re.IGNORECASE),
    re.compile(r"\bra\b", re.IGNORECASE),
    re.compile(r"steel\s*helmet", re.IGNORECASE),
    re.compile(r"wings\s*up", re.IGNORECASE),
    re.compile(r"\bfaze\b|faze\s*clan", re.IGNORECASE),
    re.compile(r"bc\.?\s*game|\bbcg\b", re.IGNORECASE),
    re.compile(r"vitality", re.IGNORECASE),
    re.compile(r"\bspirit\b|team\s*spirit", re.IGNORECASE),
    re.compile(r"natus\s*vincere|\bnavi\b", re.IGNORECASE),
    re.compile(r"\bg2\b|g2\s*esports", re.IGNORECASE),
    re.compile(r"\bmouz\b|mousesports", re.IGNORECASE),
    re.compile(r"\bfalcons\b", re.IGNORECASE),
    re.compile(r"\bfuria\b", re.IGNORECASE),
    re.compile(r"mongolz", re.IGNORECASE),
    re.compile(r"\baurora\b", re.IGNORECASE),
    re.compile(r"\bliquid\b", re.IGNORECASE),
    re.compile(r"astralis", re.IGNORECASE),
    re.compile(r"virtus\.?\s*pro", re.IGNORECASE),
    re.compile(r"\bheroic\b", re.IGNORECASE),
    re.compile(r"eternal\s*fire", re.IGNORECASE),
    re.compile(r"ninjas\s*in\s*pyjamas|\bnip\b", re.IGNORECASE),
    re.compile(r"\bfnatic\b", re.IGNORECASE),
    re.compile(r"complexity", re.IGNORECASE),
    re.compile(r"3dmax", re.IGNORECASE),
    re.compile(r"gamerlegion", re.IGNORECASE),
    re.compile(r"\bmibr\b|\bpain\b|imperial|flyquest|betboom|parivision|100\s*thieves|cloud9", re.IGNORECASE),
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


def fetch_cs2_top_teams_bo3(team_catalog: dict[str, dict[str, Any]]) -> None:
    """补充收录 BO3.gg 世界排名前 50 及内置热门 CS2 战队到关注目录中。"""
    # 1. 先注册内置热门 CS2 战队（带已验证队徽）
    for name, logo in CS2_FEATURED_TEAMS:
        register_team_entry(
            team_catalog,
            category="cs2",
            sub_category="cs2",
            league_label="CS2",
            name_zh=name,
            name_en=name,
            logo=logo,
        )

    # 2. 动态拉取 BO3.gg 实时世界前 50 战队以更新队徽与新晋强队
    bo3_headers = {"Origin": "https://bo3.gg", "Referer": "https://bo3.gg/"}
    url = "https://api.bo3.gg/api/v1/teams?page[offset]=0&page[limit]=50&sort=rank&filter[teams.discipline_id][eq]=1"
    try:
        log("拉取 BO3.gg CS2 世界前 50 战队目录")
        data = http_get_json(url, bo3_headers)
        time.sleep(REQUEST_DELAY_SEC)
        for t in data.get("results", []):
            t_name = (t.get("name") or "").strip()
            if not t_name or t_name.lower() in ("tbd", "待定"):
                continue
            register_team_entry(
                team_catalog,
                category="cs2",
                sub_category="cs2",
                league_label="CS2",
                name_zh=t_name,
                name_en=t_name,
                logo=(t.get("image_url") or "").strip(),
            )
    except Exception as exc:
        log(f"BO3.gg CS2 战队目录拉取失败（沿用内置热门战队列表）: {exc}")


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
            "home": {"key": canonical_team_key("cs2", t1_name), "name": t1_name, "en": t1_name, "logo": t1.get("image_url") or ""},
            "away": {"key": canonical_team_key("cs2", t2_name), "name": t2_name, "en": t2_name, "logo": t2.get("image_url") or ""},
            "venue": "线上/线下赛",
            "status": status,
            "score": score_str,
            "highlight": bool(tier in ("S", "A") or watched),
            "tier": tier or "C",
            "tags": tags,
            "watch_links": watch_links,
            "review_links": build_review_links("cs2", t1_name, t2_name, item.get("slug")),
            "source": "BO3.gg",
            **format_times(dt_utc),
        })

    log(f"  -> BO3.gg CS2 过滤后收录 {len(matches)} 场")
    return matches


def fetch_cs2_finished_bo3(now_utc: datetime) -> list[dict[str, Any]]:
    """抓取近期已完赛的 S/A 级或关注战队 CS2 赛果，用于「已完赛」赛果列表。"""
    bo3_headers = {"Origin": "https://bo3.gg", "Referer": "https://bo3.gg/"}
    url = (
        "https://api.bo3.gg/api/v1/matches"
        "?page[offset]=0&page[limit]=25"
        "&sort=-start_date"
        "&filter[matches.status][eq]=finished"
        "&filter[matches.discipline_id][eq]=1"
        "&filter[matches.tier][in]=s,a"
        "&with=teams,tournament"
    )
    try:
        log("抓取 CS2 近期已完赛赛果: BO3.gg")
        data = http_get_json(url, bo3_headers)
        time.sleep(REQUEST_DELAY_SEC)
    except Exception as exc:
        log(f"BO3.gg CS2 已完赛获取失败: {exc}")
        return []

    cutoff = now_utc - timedelta(days=14)
    results: list[dict[str, Any]] = []
    for item in data.get("results", []):
        start_raw = item.get("start_date")
        if not start_raw:
            continue
        try:
            dt_utc = datetime.fromisoformat(start_raw.replace("Z", "+00:00")).astimezone(UTC)
        except ValueError:
            continue
        if dt_utc < cutoff or dt_utc > now_utc:
            continue

        t1 = item.get("team1") or {}
        t2 = item.get("team2") or {}
        tmt = item.get("tournament") or {}
        t1_name = (t1.get("name") or "").strip()
        t2_name = (t2.get("name") or "").strip()
        s1 = item.get("team1_score")
        s2 = item.get("team2_score")
        if not t1_name or not t2_name or s1 is None or s2 is None:
            continue

        tmt_name = (tmt.get("name") or "CS2 Tournament").strip()
        tier = (item.get("tier") or "").upper()
        if not should_keep_cs2_match(tier, t1_name, t2_name):
            continue

        bo_type = item.get("bo_type")
        bo_label = f"BO{bo_type}" if bo_type else "CS2"
        results.append({
            "id": f"cs2-bo3-{item.get('id')}",
            "category": "cs2",
            "sub_category": f"tier_{tier.lower()}" if tier else "cs2_match",
            "league": tmt_name,
            "round": f"{bo_label}" + (f" · {tier}级" if tier else ""),
            "title": f"{t1_name} vs {t2_name}",
            "home": {"key": canonical_team_key("cs2", t1_name), "name": t1_name, "en": t1_name, "logo": t1.get("image_url") or ""},
            "away": {"key": canonical_team_key("cs2", t2_name), "name": t2_name, "en": t2_name, "logo": t2.get("image_url") or ""},
            "venue": "线上/线下赛",
            "status": "finished",
            "score": f"{s1} - {s2}",
            "highlight": True,
            "tier": tier or "A",
            "tags": [bo_label] + ([f"{tier}级赛事"] if tier else []),
            "watch_links": [],
            "review_links": build_review_links("cs2", t1_name, t2_name, item.get("slug")),
            "source": "BO3.gg",
            **format_times(dt_utc),
        })
    log(f"  -> BO3.gg CS2 已完赛收录 {len(results)} 场")
    return results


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
                "home": {"key": canonical_team_key("cs2", t1_name), "name": t1_name, "en": t1_name, "logo": t1.get("image_url") or ""},
                "away": {"key": canonical_team_key("cs2", t2_name), "name": t2_name, "en": t2_name, "logo": t2.get("image_url") or ""},
                "venue": "线上/线下赛",
                "status": status,
                "score": score_str,
                "highlight": bool(tier in ("S", "A") or watched),
                "tier": tier or "B",
                "tags": [bo_label] + ([f"{tier}级赛事"] if tier else []) + (["关注战队"] if watched else []),
                "watch_links": watch_links,
                "review_links": build_review_links("cs2", t1_name, t2_name),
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
        ("calendar-football.ics", "观赛时间表 · 足球（五大联赛 / 欧冠）", [m for m in all_matches if m.get("category") == "football"]),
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
    team_catalog: dict[str, dict[str, Any]] = {}
    finished_bucket: list[dict[str, Any]] = []

    # 1. 足球（五大联赛 + 欧冠）
    football_matches = fetch_football_data_org(fd_key, now_utc, team_catalog, finished_bucket) if fd_key else []
    if not football_matches:
        football_matches = fetch_football_fixturedownload(now_utc, team_catalog, finished_bucket)
    if not football_matches:
        # 容错降级：保留上次有效缓存，防止上游临时波动导致页面变空
        football_matches = [m for m in prev_matches if m.get("category") == "football"]
        if football_matches:
            log("足球源暂不可用，沿用上次缓存")
        for t in prev_cache.get("teams", []):
            if isinstance(t, dict) and t.get("key") and t.get("category") == "football":
                team_catalog.setdefault(t["key"], t)

    # 2. 羽毛球
    badminton_matches = fetch_badminton_bwf(now_utc)
    if not badminton_matches:
        badminton_matches = [m for m in prev_matches if m.get("category") == "badminton"]
        if badminton_matches:
            log("羽毛球源暂不可用，沿用上次缓存")
    for bm in badminton_matches:
        if bm.get("status") == "finished" and bm.get("score") and not bm.get("is_tournament_preview"):
            finished_bucket.append(bm)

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

    finished_bucket.extend(fetch_cs2_finished_bo3(now_utc))

    # 补充 CS2 热门及世界前 50 战队目录（确保休赛期也能搜索与关注）
    fetch_cs2_top_teams_bo3(team_catalog)

    # 补充 BWF 羽毛球五个单项（男单/女单/男双/女双/混双）世界前 50 选手目录
    fetch_bwf_top50_players(team_catalog, prev_cache)

    for cm in cs2_matches:
        for side in ("home", "away"):
            t = cm.get(side) or {}
            t_name = (t.get("name") or "").strip()
            if t_name and t_name.lower() not in ("tbd", "待定"):
                register_team_entry(
                    team_catalog,
                    category="cs2",
                    sub_category="cs2",
                    league_label="CS2",
                    name_zh=t_name,
                    name_en=t.get("en") or t_name,
                    logo=t.get("logo") or "",
                )

    all_matches = deduplicate_matches(football_matches + badminton_matches + cs2_matches)

    # 严格按中国北京时间（UTC 时间戳升序）排序
    all_matches.sort(key=lambda m: (m.get("start_time_utc", "9999"), m.get("category", ""), m.get("title", "")))

    # 整理近期已完赛赛果（倒序排列，保留最新 40 场供前端「已完赛」面板展示最近 10 场）
    finished_matches = deduplicate_matches(
        [m for m in finished_bucket if m.get("status") == "finished" and m.get("score") and not m.get("is_tournament_preview")]
    )
    if not finished_matches:
        finished_matches = prev_cache.get("finished_matches", [])
    finished_matches.sort(key=lambda m: (m.get("start_time_utc", ""), m.get("category", ""), m.get("title", "")), reverse=True)
    finished_matches = finished_matches[:40]

    league_sort_order = {
        "epl": 0,
        "laliga": 1,
        "seriea": 2,
        "bundesliga": 3,
        "ligue1": 4,
        "ucl": 5,
        "cs2": 6,
        "bwf_ms": 7,
        "bwf_ws": 8,
        "bwf_md": 9,
        "bwf_wd": 10,
        "bwf_xd": 11,
    }
    teams_list = sorted(
        team_catalog.values(),
        key=lambda t: (
            league_sort_order.get(t.get("sub_category", ""), 99),
            t.get("rank", 999)
            if t.get("category") == "badminton"
            else (
                CS2_FEATURED_ORDER.get(t.get("key", ""), 999)
                if t.get("category") == "cs2"
                else (0 if t.get("name") in FOOTBALL_BIG_CLUBS else 1)
            ),
            t.get("en", "").lower(),
        ),
    )

    counts = {
        "total": len(all_matches),
        "football": sum(1 for m in all_matches if m.get("category") == "football"),
        "badminton": sum(1 for m in all_matches if m.get("category") == "badminton"),
        "cs2": sum(1 for m in all_matches if m.get("category") == "cs2"),
        "live": sum(1 for m in all_matches if m.get("status") == "live"),
        "teams": len(teams_list),
        "finished": len(finished_matches),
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
        "teams": teams_list,
        "finished_matches": finished_matches,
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
