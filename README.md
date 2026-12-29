# 观赛时间表 · Live Match Hub

一个极简、免费、零后端服务器依赖的多项目比赛直播赛程聚合网页（支持手机浏览器「添加到主屏幕」作为 PWA 使用），主界面严格按 **中国北京时间（UTC+8）** 顺序展示。

🌐 **在线访问（GitHub Pages）**：`https://daochouwangu.github.io/live-match-hub/`

## 功能特点

1. **足球赛程**
   - 覆盖 **足球五大联赛（英超、西甲、意甲、德甲、法甲）** 以及 **欧冠** 的全部赛程。
   - 支持按联赛二级细分过滤：`英超`、`西甲`、`意甲`、`德甲`、`法甲`、`欧冠`。
   - 内置全量五大联赛与欧冠球队中文译名、常见绰号别名（如 巴萨、皇马、枪手、国米、拜仁、大巴黎）、俱乐部队徽与直达观看平台入口（咪咕视频、爱奇艺体育、央视频）。
   - 支持 **按球队搜索与添加关注**：可通过搜索框即时匹配球队、点击「＋ 搜索并关注球队」弹窗按联赛浏览或搜索关注，或在赛程卡片中直接点击任意队名一键关注/只看该队赛程；关注后的球队所有联赛与欧冠赛程自动汇入「⭐ 关注」标签。
2. **羽毛球赛程**
   - 对接 **BWF 世界羽联** 官方公开赛程接口。
   - 重点巡回赛（Super 1000 / 750 / 500 / 300 / 总决赛 / 亚锦赛 / 亚团赛 / 世锦赛等）开赛当日自动拉取各球场具体对阵与北京时间；休赛期自动展示近期重点锦标赛预告，并附带 BWF TV 官方直播、优酷体育、央视频入口。
3. **CS2 赛程**
   - 拉取正在进行与即将开始的 CS2 职业赛事，自动保留 **S/A 级大赛** 以及 **CNCS 战队（TYLOO、Lynn Vision/LVG、Rare Atom/RA、Steel Helmet、Wings Up）与 FaZe、BC.Game、Vitality、Spirit、NAVI、G2、MOUZ、Falcons、FURIA、The MongolZ、Liquid、Astralis、Virtus.pro 等 30+ 支热门职业战队** 参加的任意级别比赛；内置 **70 支** 世界前 50 及热门 CS2 战队目录（含队徽与中英文绰号别名），可在「⭐ 搜索并关注球队 → CS2」中随时搜索添加关注。
4. **北京时间统一时间线 & 实用小工具**
   - 顶部实时北京时间时钟，所有比赛按北京时间日期分组与升序排列，显示开赛倒计时与「直播中」状态。
   - 支持按类别、时间范围（即将/今天/近3天/近7天/全部）、仅看焦点赛、中英文关键词过滤。
   - 支持本地收藏关注（`⭐ 关注`）以及单场比赛一键导出 `.ics` 日历提醒（提前 15 分钟提醒）。
   - 支持深色 / 浅色主题切换。

## 技术栈（极简零构建）

- **数据采集**：纯 Python 3 标准库（`scripts/fetch_matches.py`，无需 `pip install` 任何第三方包）
- **前端界面**：纯原生 HTML + CSS + JavaScript（无需 Node/Webpack 构建）
- **定时更新与托管**：GitHub Actions 每小时定时抓取更新 `data/matches.json`，并自动部署到 GitHub Pages

## 数据源与防封策略

项目坚持 **免费稳定公开 JSON 接口优先**，不暴力抓取受反爬保护页面：
- **足球**：默认使用免 Key 的 `FixtureDownload` 公开 JSON 赛程；若配置了免费 `FOOTBALL_DATA_API_KEY` 则自动优先使用官方 `football-data.org v4`。
- **羽毛球**：使用 BWF 官方公开赛程 JSON 接口，脚本内置请求间隔（`0.45s`）与低频定时策略（每小时仅执行一次），且当上游偶发波动时自动保留上次有效缓存。
- **CS2**：默认使用免 Key 的 `BO3.gg` 公开接口；若配置了免费 `PANDASCORE_API_TOKEN` 则自动融合 PandaScore 官方免费接口的 `streams_list`。

## 本地运行

```bash
# 1. 拉取最新赛程数据（纯 Python 3 标准库，无需安装依赖）
python3 scripts/fetch_matches.py

# 2. 启动本地静态服务预览页面
python3 -m http.server 8080
```

然后在浏览器打开 `http://localhost:8080`。

## 可选：配置免费官方 API Key（增强实时性）

默认情况下**无需任何注册即可直接运行**。如果你希望进一步提升 CS2 官方直播流覆盖率或足球实时比分精度，可以免费注册以下官方接口，并在 GitHub 仓库的 **Settings → Secrets and variables → Actions → New repository secret** 中添加：

| Secret 名称 | 获取方式（均提供免费套餐） | 作用 |
| --- | --- | --- |
| `PANDASCORE_API_TOKEN` | 注册 [PandaScore](https://www.pandascore.co/) 免费账号（1,000 次/小时） | 优先拉取 CS2 官方赛程与多语言 `streams_list` 直播链接 |
| `FOOTBALL_DATA_API_KEY` | 注册 [football-data.org](https://www.football-data.org/) 免费账号（10 次/分钟） | 优先拉取英超、欧冠、西甲实时比分与最新赛程变更 |
