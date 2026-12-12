#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CMMC 源码快照抓取脚本。

流程：
1. 从分享链接的 302 跳转中解析出当前沙箱地址（沙箱地址会随重新发布变化，所以每次重新解析）
2. 抓取完整 HTML 源码
3. 计算内容指纹，与最近一次快照比对，相同则跳过
4. 不同则保存为 versions/<UTC时间戳>/index.html，并更新 versions.json

沙箱休眠 / 抓取失败 -> 打印原因并以退出码 0 结束（不记录空版本，不让定时任务报错）。
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

SHARE_URL = os.environ.get(
    "SHARE_URL",
    "https://a1c43594f001fb2e0.app.workbuddy.host/?sharecode=V35FVSO5YR",
)
REPO_ROOT = Path(__file__).resolve().parent.parent
VERSIONS_DIR = REPO_ROOT / "versions"
MANIFEST = REPO_ROOT / "versions.json"

# 快照有效性校验：过小说明没抓到真正的应用
MIN_BYTES = 1_000_000
# 版本保留上限（GitHub Pages 单站点上限 1GB，单版本约 48MB）
MAX_VERSIONS = int(os.environ.get("MAX_VERSIONS", "18"))
KEEP_HISTORY_IN_GIT = True  # 超出上限的旧版本仅从工作区删除，git 历史中仍保留


def log(msg):
    print(f"[snapshot] {msg}", flush=True)


def curl(args, timeout):
    """执行 curl，返回 (returncode, stdout)。不抛异常。"""
    cmd = ["curl", "-sS", "--max-time", str(timeout)] + args
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout + 20)
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        return 124, b""


def resolve_sandbox_url():
    """从分享链接的 302 Location 里解析 rooms 参数，得到真实沙箱地址。"""
    code, out = curl(["-D", "-", "-o", "/dev/null", SHARE_URL], timeout=40)
    if code != 0:
        log(f"请求分享链接失败 (curl 退出码 {code})")
        return None
    text = out.decode("utf-8", errors="ignore")
    location = None
    for line in text.splitlines():
        if line.lower().startswith("location:"):
            location = line.split(":", 1)[1].strip()
    if not location:
        log("分享链接未返回 302 跳转（可能已下线或分享码失效）")
        return None
    # location 形如 /?rooms=https%3A%2F%2F3000-xxxx.e2b.gz1.sandbox.cloudstudio.club
    qs = parse_qs(urlparse(location).query)
    rooms = qs.get("rooms")
    if not rooms:
        log(f"跳转地址中未找到 rooms 参数: {location[:120]}")
        return None
    sandbox = unquote(rooms[0])
    log(f"解析到沙箱地址: {sandbox}")
    return sandbox


def fetch_source(sandbox_url, dest):
    """抓取完整源码到 dest，返回是否成功。"""
    code, _ = curl(["-L", "-o", str(dest), sandbox_url + "/"], timeout=180)
    if code != 0:
        log(f"抓取源码失败 (curl 退出码 {code})，沙箱可能处于休眠状态")
        return False
    size = dest.stat().st_size if dest.exists() else 0
    if size < MIN_BYTES:
        log(f"抓取内容过小 ({size} bytes)，判定为无效（沙箱休眠或返回了错误页），跳过本次")
        return False
    # 校验确实是 HTML
    with open(dest, "rb") as f:
        head = f.read(2048).decode("utf-8", errors="ignore").lower()
    if "<html" not in head and "<!doctype" not in head:
        log("抓取内容不是 HTML，跳过本次")
        return False
    log(f"抓取成功: {size / 1024 / 1024:.1f} MB")
    return True


def load_manifest():
    if MANIFEST.exists():
        try:
            return json.loads(MANIFEST.read_text(encoding="utf-8"))
        except Exception as e:
            log(f"versions.json 读取失败，将重建: {e}")
    return {"project": "CMMC", "source": SHARE_URL, "versions": []}


def save_manifest(data):
    MANIFEST.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def prune_old_versions(data):
    """超出上限时删除最旧版本的工作区文件（git 历史仍保留）。"""
    removed = []
    while len(data["versions"]) > MAX_VERSIONS:
        oldest = data["versions"].pop()  # 列表按新到旧排序，末尾最旧
        vid = oldest["id"]
        vdir = VERSIONS_DIR / vid
        if vdir.exists():
            import shutil
            shutil.rmtree(vdir)
        removed.append(vid)
        log(f"超出保留上限 {MAX_VERSIONS}，已移除最旧版本工作区文件: {vid}（git 历史仍可恢复）")
    if removed:
        data["pruned"] = removed
    return removed


def main():
    now = datetime.now(timezone.utc)
    data = load_manifest()
    versions = data.setdefault("versions", [])

    sandbox = resolve_sandbox_url()
    if not sandbox:
        log("本次无法解析沙箱地址，跳过（不记录版本）")
        return 0

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "index.html"
        if not fetch_source(sandbox, tmp):
            log("本次抓取无效，跳过（不记录版本）")
            return 0
        raw = tmp.read_bytes()

    digest = hashlib.sha256(raw).hexdigest()
    latest_hash = versions[0]["sha256"] if versions else None
    if latest_hash == digest:
        log(f"内容与最新版本一致 ({versions[0]['id']})，无更新，跳过")
        # 即便内容没变，也刷新检测时间，便于主站显示“最后检测”
        data["last_checked_at"] = now.isoformat().replace("+00:00", "Z")
        save_manifest(data)
        return 0

    vid = now.strftime("%Y-%m-%d_%H-%M-%SZ")
    # 极端情况下同一秒触发两次，避免目录冲突
    suffix = 1
    base_vid = vid
    while (VERSIONS_DIR / vid).exists():
        suffix += 1
        vid = f"{base_vid}_{suffix}"

    vdir = VERSIONS_DIR / vid
    vdir.mkdir(parents=True, exist_ok=True)

    # 拆分优化：骨架 + assets 外置数据块，加载器前移到 ~32KB，进度条显示真实进度。
    # 原始单文件不落盘；需要时用 scripts/build_play.py restore 无损还原（hash 已验证一致）。
    try:
        import build_play
        split_info = build_play.split_html(raw, vdir)
        log(f"已拆分优化: {split_info['chunks']} 个外置块，骨架 {split_info['skeleton_mb']}MB，"
            f"加载器位置 {split_info['loader_pos_kb']}KB")
    except Exception as e:
        log(f"拆分失败，回退保存原始单文件: {e}")
        (vdir / "index.html").write_bytes(raw)
        split_info = None

    entry = {
        "id": vid,
        "timestamp": now.isoformat().replace("+00:00", "Z"),
        "sha256": digest,
        "size": len(raw),
        "path": f"versions/{vid}/index.html",
        "play_url": f"versions/{vid}/",
        "optimized": bool(split_info),
    }
    versions.insert(0, entry)
    data["updated_at"] = entry["timestamp"]
    data["last_checked_at"] = entry["timestamp"]
    data["latest"] = vid
    data["count"] = len(versions)
    prune_old_versions(data)
    data["count"] = len(versions)
    save_manifest(data)

    log(f"已保存新版本: {vid} ({len(raw) / 1024 / 1024:.1f} MB)，当前共 {len(versions)} 个版本")
    # 供 workflow 判断是否需要提交
    marker = REPO_ROOT / ".snapshot_changed"
    marker.write_text(vid, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
