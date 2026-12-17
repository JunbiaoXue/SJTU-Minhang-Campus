#!/usr/bin/env python3
"""Build SJTU_Minhang_Campus_3D_Viewer.html — single-file, offline, double-clickable
viewer for the SJTU Minhang Campus diorama (方寸交大).

    python3 3D_Viewer/make_standalone.py

Bundles app.js + Three.js r170 with esbuild (IIFE), inlines styles.css and
presets.json and embeds SJTU_Minhang_Campus_Diorama.glb as base64. Output goes
to SJTU_Minhang_Campus_3D_Viewer.html.
Build machine needs python3 + esbuild; the generated HTML needs only a browser.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VIEWER_DIR = HERE
CAMPUSES_DIR = VIEWER_DIR.parent
OUT = CAMPUSES_DIR / "SJTU_Minhang_Campus_3D_Viewer.html"
QA_DIR = HERE / "qa"

MODEL = VIEWER_DIR / "models" / "SJTU_Minhang_Campus_Diorama.glb"


def find_esbuild() -> str:
    candidates = [
        CAMPUSES_DIR / "node_modules" / ".bin" / "esbuild",
        HERE / "node_modules" / ".bin" / "esbuild",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    found = shutil.which("esbuild")
    if found:
        return found
    sys.exit("esbuild not found — run npm install --no-save esbuild at the repository root.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_bundle() -> str:
    esbuild = find_esbuild()
    with tempfile.TemporaryDirectory(prefix="sdu_standalone_") as td:
        out = Path(td) / "viewer.iife.js"
        cmd = [
            esbuild,
            str(HERE / "app.js"),
            "--bundle",
            "--format=iife",
            "--target=es2020",
            "--minify",
            "--alias:three=./vendor/three/build/three.module.min.js",
            "--outfile=" + str(out),
            "--log-level=warning",
        ]
        r = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr)
            sys.exit("esbuild failed")
        if r.stderr.strip():
            sys.stderr.write(r.stderr)
        return out.read_text(encoding="utf-8")


def replace_block(html: str, start: str, end: str, replacement: str) -> str:
    pat = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pat.search(html):
        sys.exit(f"Marker block not found in index.html: {start}")
    return pat.sub(lambda m: replacement, html, count=1)


def main() -> None:
    html = (HERE / "index.html").read_text(encoding="utf-8")
    css = (HERE / "styles.css").read_text(encoding="utf-8")
    presets = json.loads((HERE / "presets.json").read_text(encoding="utf-8"))
    bundle = build_bundle()

    if not MODEL.exists():
        sys.exit(f"Missing model: {MODEL}")

    inline_cfg = {
        "presets": presets,
        "modelId": "glb-sjtu",
    }
    cfg_json = json.dumps(inline_cfg, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    chunks = [
        "<script>window.__SJTU_STANDALONE__ = " + cfg_json + ";</script>\n",
    ]
    b64 = base64.b64encode(MODEL.read_bytes()).decode("ascii")
    chunks.append(
        f'<script type="application/octet-stream" id="glb-sjtu" data-bytes="{MODEL.stat().st_size}">'
        + b64
        + "</script>\n"
    )
    chunks.append("<script>\n" + bundle.replace("</script", "<\\/script") + "\n</script>")
    inline_script = "".join(chunks)

    html = replace_block(html, "<!-- SJTU:STYLES -->", "<!-- /SJTU:STYLES -->", "<style>\n" + css + "\n</style>")
    html = replace_block(html, "<!-- SJTU:HEAD -->", "<!-- /SJTU:HEAD -->", "")
    html = replace_block(html, "<!-- SJTU:SCRIPT -->", "<!-- /SJTU:SCRIPT -->", inline_script)

    banner = (
        "<!-- 方寸交大 · A CAMPUS IN MINIATURE — SJTU Minhang Campus diorama, standalone offline viewer.\n"
        "     Built " + _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + " by make_standalone.py.\n"
        "     Three.js r170 (MIT) · GLB embedded as base64 · no external requests. -->\n"
    )
    html = html.replace("<!doctype html>", "<!doctype html>\n" + banner, 1)

    notices = [CAMPUSES_DIR / "LICENSE", HERE / "vendor/three/LICENSE", CAMPUSES_DIR / "LICENSES/ODbL-1.0-NOTICE.txt"]
    credits = "\n".join(p.read_text(encoding="utf-8") for p in notices)
    html += "\n<!--\n" + credits.replace("--", "- -") + "\n-->\n"
    OUT.write_text(html, encoding="utf-8")

    meta = {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "file": OUT.name,
        "bytes": OUT.stat().st_size,
        "sha256": sha256_file(OUT),
        "parts": {
            "bundle_bytes": len(bundle.encode("utf-8")),
            "styles_bytes": len(css.encode("utf-8")),
            "sjtu_glb_bytes": MODEL.stat().st_size,
            "sjtu_glb_sha256": sha256_file(MODEL),
            "presets_sha256": sha256_file(HERE / "presets.json"),
        },
        "app_sha256": sha256_file(HERE / "app.js"),
        "styles_sha256": sha256_file(HERE / "styles.css"),
        "index_sha256": sha256_file(HERE / "index.html"),
    }
    QA_DIR.mkdir(exist_ok=True)
    (QA_DIR / "standalone_build.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
    print(f"  {meta['bytes'] / 1e6:.2f} MB · sha256 {meta['sha256'][:16]}…")
    print(f"  bundle {meta['parts']['bundle_bytes'] / 1e3:.0f} kB · SJTU GLB {meta['parts']['sjtu_glb_bytes'] / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
