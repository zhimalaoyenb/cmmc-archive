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
versions/<时间戳>/index.html          优化版骨架（含加载器，~18MB，直接游玩这个）
versions/<时间戳>/assets/chunk-*.js   外置数据块（52 个，并行加载）
versions/<时间戳>/assets/chunks.json  还原映射表
versions.json                         版本清单（主站编年史读取它）
scripts/snapshot.py                   抓取脚本（抓取后自动拆分）
scripts/build_play.py                 拆分 / 无损还原工具
.github/workflows/snapshot.yml        定时任务
```

## 加载优化（为什么拆分）

原始源码是 47.8MB 单文件：红色加载界面在 31KB 处，但更新进度条的代码在 **8.9MB** 处，
导致下载前期进度条一直停在 0%，看起来像卡死。

拆分后：
- 骨架含加载界面与进度条，加载器前移到 **~32KB**，浏览器一下就激活进度条；
- 52 个数据块并行加载，进度条按加载数量显示**真实进度**；
- 含 `document.currentScript.textContent` 的脚本保持内联（外置会让该值为空，破坏 Worker），已验证 `__SRCS` 完整。

**源码无损**：`index.html` + `assets/` 与原始单文件逐字等价。需要原始单文件时：

```bash
python3 scripts/build_play.py restore versions/<时间戳> /tmp/original.html
# 还原后 sha256 与 versions.json 中记录的 sha256 完全一致（已验证）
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
