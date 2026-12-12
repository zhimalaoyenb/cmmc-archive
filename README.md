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
versions/<时间戳>/index.html   每次更新的完整源码（单文件，可直接游玩）
versions.json                 版本清单（主站编年史读取它）
scripts/snapshot.py           抓取脚本
.github/workflows/snapshot.yml  定时任务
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
