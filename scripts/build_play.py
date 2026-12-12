#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 47.8MB 单文件 HTML 包装成「极小下载器 + 完整原文件」，解决慢速网络下进度条卡 0% 的问题。

【为什么这样设计】
原始单文件里，红色加载界面在 31KB 处，但更新进度条的代码在 8.9MB 处，
慢速网络下骨架下载要几十秒，期间进度条一直 0%，看起来像卡死。

曾尝试拆分成骨架+外置块（骨架仍有 18MB，因为含 document.currentScript.textContent
的脚本必须内联），慢速网络下前 45 秒依然 0%，未根治。

【最终方案】
- index.html：约 2KB 的下载器，用 fetch + ReadableStream **流式读取** game.html，
  按已接收字节/Content-Length 显示真实下载进度 0→100%。
- game.html：原始完整单文件（47.8MB），与源码逐字一致。
- 下载完成后 document.write 注入 game.html，其脚本（含 currentScript.textContent）正常同步执行。
  （已实测：注入后 __SRCS 正确拿到源码，游戏加载器正常接管。）

【为何不用拆分】
document.currentScript.textContent 依赖脚本自身文本，拆分外置会拿到空串、破坏 Worker；
内联则骨架仍 18MB。下载器方案无此矛盾，且源码 100% 原样保留。

用法：
  build_play.py wrap <原始html> <版本目录>   生成 index.html + game.html + build.json
  build_play.py verify <版本目录> <原始html> 校验 game.html 与原始 hash 一致
"""

import hashlib
import json
import sys
from pathlib import Path

DOWNLOADER_HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CMMC 加载中</title>
<style>
  html,body{margin:0;height:100%;overflow:hidden}
  #boot{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
    color:#fff;font:16px "Microsoft YaHei",sans-serif;background:#ef323d;z-index:99999}
  #boot b{font-size:22px;letter-spacing:2px;margin-bottom:22px}
  #track{width:min(78vw,420px);height:10px;background:#ffffff33;border-radius:6px;overflow:hidden}
  #bar{height:100%;width:0;background:#fff;transition:width .15s}
  #txt{margin-top:14px;font-size:14px}
  #tip{margin-top:8px;font-size:12px;opacity:.85}
</style>
</head>
<body>
<div id="boot">
  <b>CMMC</b>
  <div id="track"><div id="bar"></div></div>
  <div id="txt">正在连接…</div>
  <div id="tip">首次加载约 14MB，请稍候</div>
</div>
<script>
(function(){
  var bar=document.getElementById('bar'),txt=document.getElementById('txt'),tip=document.getElementById('tip');
  var FILE='game.html';
  function set(p,label){
    bar.style.width=(p*100).toFixed(1)+'%';
    txt.textContent=label||('正在下载游戏数据… '+Math.round(p*100)+'%');
  }
  function fail(msg){
    txt.textContent='加载失败：'+msg;
    tip.textContent='请检查网络后刷新页面重试';
  }
  if(!window.fetch || !new Response('').body){ fail('浏览器不支持流式下载'); return; }
  set(0,'正在连接…');
  fetch(FILE,{cache:'force-cache'}).then(function(resp){
    if(!resp.ok) throw new Error('HTTP '+resp.status);
    var total=+resp.headers.get('Content-Length')||0;
    var reader=resp.body.getReader();
    var chunks=[],received=0;
    function pump(){
      return reader.read().then(function(res){
        if(res.done){
          set(1,'下载完成，正在启动游戏…');
          return new Blob(chunks,{type:'text/html'}).text();
        }
        chunks.push(res.value); received+=res.value.length;
        set(Math.min((total? received/total : received/(14*1024*1024)),0.99));
        return pump();
      });
    }
    return pump().then(function(html){
      document.open(); document.write(html); document.close();
    });
  }).catch(function(e){ fail(e.message||String(e)); });
})();
</script>
</body>
</html>
'''


def build(raw, vdir):
    vdir = Path(vdir)
    vdir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    (vdir / "index.html").write_text(DOWNLOADER_HTML, encoding="utf-8")
    (vdir / "game.html").write_bytes(raw)
    meta = {
        "version": 1,
        "mode": "downloader",
        "game": "game.html",
        "sha256": digest,
        "size": len(raw),
        "note": "index.html 为流式下载器(几KB)，game.html 为原始单文件；下载完 document.write 注入执行。",
    }
    (vdir / "build.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "mode": "downloader",
        "loader_kb": round(len(DOWNLOADER_HTML.encode("utf-8")) / 1024, 1),
        "game_mb": round(len(raw) / 1024 / 1024, 2),
        "sha256": digest[:16],
    }


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        src, vdir = Path(sys.argv[2]), Path(sys.argv[3])
        print(json.dumps(build(src.read_bytes(), vdir), ensure_ascii=False, indent=2))
    elif cmd == "check":
        vdir, src = Path(sys.argv[2]), Path(sys.argv[3])
        a = hashlib.sha256((vdir / "game.html").read_bytes()).hexdigest()
        b = hashlib.sha256(src.read_bytes()).hexdigest()
        print("一致" if a == b else "不一致")
    else:
        print("用法: build_play.py build <原始html> <版本目录> | check <版本目录> <原始html>")
        sys.exit(2)


if __name__ == "__main__":
    main()
