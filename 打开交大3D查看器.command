#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ -f "SJTU_Minhang_Campus_3D_Viewer.html" ]; then
  exec open "SJTU_Minhang_Campus_3D_Viewer.html"
fi
cd 3D_Viewer
python3 - <<'PYTHON'
import http.server, webbrowser
with http.server.ThreadingHTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler) as server:
    url = f"http://127.0.0.1:{server.server_port}/"
    print(url, " · 按 Ctrl+C 停止服务")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
PYTHON
