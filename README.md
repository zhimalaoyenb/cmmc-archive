# CMMC 版本归档

自动抓取 CMMC 应用的源码快照，保存每一次更新，形成可回溯的历史版本。

- **归档站点（按版本游玩）**：https://zhimalaoyenb.github.io/cmmc-archive/
- **主站（编年史时间线）**：https://zhimalaoyenb.github.io/

## 工作原理

1. GitHub Actions 每 30 分钟运行一次 `scripts/snapshot.py`
2. 脚本从分享链接的 302 跳转中解析出当前沙箱地址，抓取完整 HTML 源码
3. 计算 SHA-256 指纹，与最近一次快照比对：**相同则跳过，不同才保存**
4. 新版本保存为 `versions/<UTC时间戳>/index.html`，并更新 `versions.json`

沙箱休眠或抓取失败时，脚本会打印原因并正常退出，**不会记录空版本**。

## 目录结构

```
versions/<时间戳>/index.html    下载器页面（2.3KB，显示真实下载进度）
versions/<时间戳>/game.html     原始完整单文件（47.8MB，与源码逐字一致）
versions/<时间戳>/build.json    构建信息（含 sha256）
versions.json                   版本清单（主站编年史读取它）
scripts/snapshot.py             抓取脚本（抓取后自动生成下载器版）
scripts/build_play.py           下载器构建 / 校验工具
.github/workflows/snapshot.yml  定时任务
```

## 加载优化（为什么用下载器）

原始源码是 47.8MB 单文件：红色加载界面在 31KB 处，但更新进度条的代码在 **8.9MB** 处，
慢速网络下骨架要下载几十秒，进度条一直停在 0%，看起来像卡死。

解决方案：`index.html` 是一个 2.3KB 的下载器：

- 用 `fetch` + `ReadableStream` **流式下载** `game.html`，按 `Content-Length` 计算并显示**真实下载进度 0→100%**；
- 下载完成后用 `document.write` 注入原始页面，其脚本（含 `document.currentScript.textContent`）正常同步执行；
- 游戏自己的加载器随后接管，显示"正在准备贴图…"。

**源码无损**：`game.html` 就是原始单文件，sha256 与 `versions.json` 记录一致。校验：

```bash
python3 scripts/build_play.py check versions/<时间戳> /tmp/original.html
```

## 配置

在 workflow 的 `env` 中调整：

| 变量 | 说明 | 默认 |
|---|---|---|
| `SHARE_URL` | 分享链接（含 sharecode） | 见 workflow |
| `MAX_VERSIONS` | 工作区保留的版本数上限 | 18 |

## 注意

- 每个版本约 48MB，GitHub Pages 单站点上限 1GB。超出 `MAX_VERSIONS` 的旧版本会从工作区删除，
  但 **git 历史中仍保留**，需要时可用 `git checkout <commit> -- versions/<id>` 恢复。
- 归档仓库需保持**公开**，主站才能免密钥读取版本清单。
