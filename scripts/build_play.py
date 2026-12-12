#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把单文件 HTML 拆分为「骨架 + 外置数据块」，解决加载慢、进度条卡 0% 的问题。

原理：
- 原始单文件里，红色加载界面 #boot 在 31KB 处，但更新进度条的脚本在 8.9MB 处，
  导致下载前期进度条一直停在 0%，看起来像卡死。
- 拆分后：骨架含 #boot 与加载器（前移到 ~32KB，秒加载），数据块外置为 assets/*.js，
  52 个块并行加载，进度条按 <script src=> 数量计算，显示真实进度。

安全规则（关键）：
- 含 document.currentScript.textContent 的块【必须内联】——外置后该值为空字符串，
  会破坏 __SRCS（供 worldgen Worker 使用）。
- 小块(<=32KB)与加载器内联，保持骨架自包含、执行顺序不变。
- 全部 script 均为无 type 的普通脚本，无 module/async/defer，外置后执行顺序不变。

无损还原：骨架 + assets 与原始单文件内容完全一致，restore.py 可逐字还原。
"""

import json
import re
import sys
from pathlib import Path

SCRIPT_RE = re.compile(r"<script([^>]*)>(.*?)</script>", re.S)
SRC_TAG_RE = re.compile(r'<script src="(assets/chunk-\d+\.js)"></script>')
INLINE_THRESHOLD = 32768  # 32KB 以下保持内联
SELF_READ = "document.currentScript.textContent"


def split_html(raw, out_dir):
    """raw: bytes 原始HTML; out_dir: Path 版本目录。返回统计信息。"""
    text = raw.decode("utf-8")
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    chunks = []
    counter = {"n": 0}

    def repl(m):
        attrs, body = m.group(1), m.group(2)
        if "src=" in attrs:  # 已有外部脚本，保持原样
            return m.group(0)
        must_inline = (
            len(body) <= INLINE_THRESHOLD
            or SELF_READ in body
            or "the loading bar" in body
            or "querySelector('#bootbar" in body
            or not body.strip()
        )
        if must_inline:
            return m.group(0)
        idx = counter["n"]
        name = f"chunk-{idx:03d}.js"
        (assets / name).write_text(body, encoding="utf-8")
        chunks.append({"n": idx, "file": f"assets/{name}", "attrs": attrs, "size": len(body)})
        counter["n"] += 1
        return f'<script src="assets/{name}"></script>'

    new_text = SCRIPT_RE.sub(repl, text)
    (out_dir / "index.html").write_text(new_text, encoding="utf-8")
    (out_dir / "assets" / "chunks.json").write_text(
        json.dumps(
            {
                "version": 1,
                "note": "按文件内容顺序外置；还原时按 n 升序把每个 <script src=assets/chunk-NNN.js> 换回 <script attrs>body</script>",
                "chunks": chunks,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    loader_pos = new_text.find("the loading bar")
    boot_pos = new_text.find('id="boot"')
    return {
        "chunks": counter["n"],
        "skeleton_mb": round(len(new_text.encode("utf-8")) / 1024 / 1024, 2),
        "external_mb": round(sum(c["size"] for c in chunks) / 1024 / 1024, 2),
        "boot_pos_kb": round(boot_pos / 1024, 1),
        "loader_pos_kb": round(loader_pos / 1024, 1),
    }


def restore_html(version_dir):
    """从骨架 + assets 逐字还原原始单文件 HTML，返回 bytes。"""
    vdir = Path(version_dir)
    skeleton = (vdir / "index.html").read_text(encoding="utf-8")
    meta = json.loads((vdir / "assets" / "chunks.json").read_text(encoding="utf-8"))
    by_file = {c["file"]: c for c in meta["chunks"]}

    def repl(m):
        rel = m.group(1)
        c = by_file.get(rel)
        if c is None:
            return m.group(0)
        body = (vdir / rel).read_text(encoding="utf-8")
        return f"<script{c['attrs']}>{body}</script>"

    return SRC_TAG_RE.sub(repl, skeleton).encode("utf-8")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "split"
    if cmd == "split":
        src = Path(sys.argv[2])
        out_dir = Path(sys.argv[3])
        out_dir.mkdir(parents=True, exist_ok=True)
        print(json.dumps(split_html(src.read_bytes(), out_dir), ensure_ascii=False, indent=2))
    elif cmd == "restore":
        version_dir = Path(sys.argv[2])
        out_file = Path(sys.argv[3])
        data = restore_html(version_dir)
        out_file.write_bytes(data)
        print(f"已还原到 {out_file} ({len(data)/1024/1024:.2f} MB)")
    else:
        print("用法: build_play.py split <原始html> <输出目录> | restore <版本目录> <输出html>")
        sys.exit(2)


if __name__ == "__main__":
    main()
