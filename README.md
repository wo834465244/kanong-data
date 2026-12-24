# kanong-data

卡农论坛（https://www.51kanong.com ，Discuz! X3.4）帖子列表 + 帖子明细抓取 / 增量同步工具。
纯 Python 标准库，无第三方依赖（Python ≥ 3.9）。

> 来源站没有 JSON 接口，帖子列表是服务端渲染的 HTML，因此这里做的是 HTML 解析。

## 功能

- 抓版块帖子列表（多版块：`fid=282` 羊毛专区 + `fid=169` 羊毛交流，各前 5 页，每页 20 条）
- 每条帖子带版块标签 `board`（羊毛专区 / 羊毛交流），API / 页面 / 搜索都能按它筛
- 抓帖子明细：首帖正文（纯文本 + 原始 HTML + 图片链接）、本页所有回复楼层
- 落库 SQLite（`data/kanong.db`）：`threads` / `posts` / `sync_log`
- 增量同步：按 `tid` 去重，列表字段（回复数/浏览数/最后回复）随抓随更；
  新帖自动补拉详情；回复数变多的帖子自动重拉详情
- 常驻循环：每 60 秒同步一次（`run_loop.py`）

## 快速开始

```bat
cd C:\Users\czll\kanong-data

:: 单进程：API + 每分钟同步循环 + 新帖自动推 git（推荐）
python -m kanong_data run
:: 或双击 scripts\run_all.bat（带看门狗，挂了自动重启）

:: 同步一次（默认配置：fids=[282,169]，pages=1-5）
python -m kanong_data sync

:: 自定义
python -m kanong_data sync --fids 282,169 --pages 1-5 --max-detail 120

:: 循环同步（每 60 秒一次，日志追加到 data\sync.log）
python -m kanong_data loop --interval 60 --log data\sync.log

:: 看本地数据
python -m kanong_data list --limit 20
python -m kanong_data show 13259584
python -m kanong_data stats
```

双击脚本：

- `scripts\run_all.bat` —— **单进程常驻**：API(8000) + 同步循环 + 推送（推荐，带看门狗）
- `scripts\sync_once.bat` —— 同步一次
- `scripts\run_loop.bat` —— 只跑循环（不含 API，调试用）
- `scripts\api_server.bat` —— 只跑 API（调试用）

## 读取接口（本地 JSON HTTP）

```bat
python -m kanong_data serve --port 8000      :: 或双击 scripts\api_server.bat
```

浏览器打开 **http://127.0.0.1:8000/** 就是可视化页面（`web/index.html`，单文件，无外部依赖）：
顶部统计 + 搜索（标题/正文）+ 排序 + “回复 ≥”筛选 + 分页，点任意一行右侧滑出详情
（正文、图片、全部楼层、原文链接）。每 60 秒自动刷新，可取消勾选。

| 接口 | 说明 |
|---|---|
| `GET /` 或 `/ui` | 可视化页面 (HTML) |
| `GET /health` | `{"ok":true}` |
| `GET /stats?fid=282` | 总帖数 / 有正文数 / 楼层数 / 最近一次同步 |
| `GET /threads?fid=282&limit=20&offset=0` | 帖子列表分页；`total` 为总数 |
| 　参数 | `q=` 关键词(标题+正文)、`since=2026-12-24`、`min_replies=5`、`order=tid_desc\|tid_asc\|replies_desc\|views_desc\|last_reply_desc\|new_desc`、`with_detail=1` |
| `GET /threads/<tid>` | 单帖详情：含 `content_text` / `content_html` / `images` |
| `GET /threads/<tid>/posts` | 该帖所有楼层（`pid, author, posted_at, content_text, is_first`） |
| `GET /latest?fid=282&limit=20` | 最新发布 |
| `GET /search?q=关键词&limit=20` | 标题 + 正文搜索 |

只读；所有响应 `application/json; charset=utf-8`，带 `Access-Control-Allow-Origin: *`。
默认只监听 `127.0.0.1`。

```bat
curl http://127.0.0.1:8000/threads/13259584
curl "http://127.0.0.1:8000/latest?limit=5"
curl "http://127.0.0.1:8000/search?q=支付宝"
```

### Python 里直接用

```python
from kanong_data.reader import Reader
r = Reader()                      # 默认读 config.json 里的 db
r.stats()                         # {'threads': 100, 'with_detail': 100, ...}
r.threads(limit=20)               # 列表
r.thread(13259584)                # 单帖详情（content_text / content_html / images）
r.posts(13259584)                 # 楼层
r.search("支付宝", limit=10)       # 标题+正文搜索
r.latest(limit=10)                # 最新
```

## 配置 `config.json`

| 字段 | 默认 | 说明 |
|---|---|---|
| `db` | `data/kanong.db` | SQLite 路径（相对项目根） |
| `fids` | `[282, 169]` | 版块 ID 列表：282 羊毛专区、169 羊毛交流 |
| `fid` | `282` | 兼容旧配置；`sync --fid 282` 可临时只抓一个版块 |
| `pages` | `5` | 抓取前几页（数字或列表） |
| `orderby` | `null` | 可选 `lastpost` / `heats` / `replies` / `views` / `dateline` |
| `interval` | `60` | 循环间隔秒数 |
| `sleep` | `0.4` | 请求最小间隔（礼貌限速） |
| `full_sweep_every` | `10` | 循环模式下每 N 轮做一次 1~5 页全扫，其余轮只扫第 1 页（新帖都在这） |
| `push_on_new` | `true` | 本轮发现新帖 (`new>0`) 时，checkpoint 后 commit + push 数据库到 git |
| `max_detail_per_sync` | `40` | 单轮最多补拉多少条详情 |
| `detail_pages` | `1` | 详情取第几页（预留） |

## 抓取地址

| 用途 | 地址 |
|---|---|
| 列表 | `https://www.51kanong.com/yh-{fid}-{page}.htm` |
| 列表(排序) | `forum.php?mod=forumdisplay&fid={fid}&filter=&orderby={orderby}&page={page}` |
| 帖子 | `https://www.51kanong.com/xyk-{tid}-{page}.htm` |

## 解析依据

- 列表：`<tbody id="normalthread_{tid}">` 块内取标题 `a.s.xst`、作者 `s-uid-{uid}.htm`、
  发帖时间 `span.xi1`、浏览 `span.view`、回复 `span.reply`、最后回复人/时间
- 详情：`<div id="post_{pid}">` 楼层块，正文 `#postmessage_{pid}`，作者 `span.mln`，
  时间 `#authorposton{pid}`；自动剔除 `div.mag_viewthread`、`div.suggestlog` 等站点噪声

## 数据表

- `threads`：tid 主键；title / author / author_uid / post_time / replies / views /
  last_reply_user / last_reply_time / content_text / content_html / images / post_count /
  first_seen_at / last_seen_at / detail_fetched_at / detail_replies_seen
- `posts`：pid 主键；tid / author / author_uid / posted_at / content_text / is_first
- `sync_log`：每轮同步记录

## 注意事项

- 站点未开放 JSON API：`/api/` 403，`plugin.php?id=magmobileapi` 不可用，`inajax=1` 只返回 XML 包裹的 HTML 片段
- 默认 1.0s 间隔、3 次重试，命中 429 时按 Retry-After / 8s 起退避；请勿并发拉取数千页
- 列表页只有标题/作者/时间/回复/浏览，正文需另请求详情页；部分帖子可能需登录（本工具未带 cookie）
- `data/kanong.db` 随仓库提交（提交前做一次 `wal_checkpoint`，保证是完整单文件；`-wal/-shm`、日志、pid 不入仓）

## 目录

```
kanong-data/
├─ kanong_data/
│  ├─ http.py      请求（重试 + 限速）
│  ├─ parse.py     列表 / 详情解析
│  ├─ db.py        SQLite 存储
│  ├─ sync.py      同步逻辑（一次 / 循环）
│  ├─ runner.py    单进程模式：API 线程 + 同步循环主线程
│  ├─ gitpush.py   有新帖时自动 commit + push 数据库
│  ├─ api.py       本地只读 JSON HTTP 接口
│  └─ cli.py       命令行入口
├─ run_all.py      单进程常驻入口（API + 循环 + 推送，写 pid/state）
├─ run_loop.py     仅循环入口（写 pid/state）
├─ scripts/
│  ├─ sync_once.bat
│  ├─ run_loop.bat
│  ├─ api_server.bat
│  └─ refetch_all.py  清空详情以便重抓
├─ config.json
└─ data/           运行时数据（gitignore）
```
