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
versions/<时间戳>/index.html    原始完整单文件（47.8MB，与官方源码逐字一致，直接游玩）
versions.json                   版本清单（主站编年史读取它）
scripts/snapshot.py             抓取脚本（抓取后直接保存原始单文件）
scripts/build_play.py           拆分 / 还原工具（备用，当前未启用）
.github/workflows/snapshot.yml  定时任务
```

## 为什么用原始单文件

每个版本就是官方源码的完整拷贝，加载动画、进度显示与官方在线版**完全一致**，不改写任何代码。
（早前卡 0% 的根因是 WorkBuddy 沙箱休眠时抓不到内容，并非加载器设计问题；沙箱正常时原版加载流畅。）

版本文件的 sha256 记录在 `versions.json` 中，可随时校验完整性。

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
