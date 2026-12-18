"""首页与资源依赖图应能完全从本地服务加载。"""
import re
import shutil
import subprocess
from urllib.parse import urljoin

import pytest


def assets(client):
    html = client.get("/").get_data(as_text=True)
    assert 'type="module"' in html and 'id="upload"' in html
    assert "theme-toggle" not in html and "style-pro-readable" not in html
    assert not re.search(r'(?:href|src)="https?://', html)
    pending = set(re.findall(r'(?:href|src)="(/static/[^"]+)"', html))
    seen = {}
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        assert path.startswith("/static/")
        with client.get(path) as response:
            assert response.status_code == 200, path
            if path.endswith(".js"):
                assert response.mimetype in ("application/javascript", "text/javascript")
            text = response.get_data(as_text=True)
        seen[path] = text
        if path.startswith("/static/js/"):
            imports = re.findall(r"""^import .*?from ['"](.+?)['"]""", text, re.M)
            imports += re.findall(r"""import\(['"](.+?)['"]\)""", text)
            imports += re.findall(r'src="(/static/[^"]+)"', text)
        elif path.endswith(".css"):
            imports = re.findall(r"""url\(['"]?([^'")]+)""", text)
        else:
            continue
        pending.update(urljoin(path, name) for name in imports)
    return seen


def test_home_static_assets(client):
    loaded = assets(client)
    assert {
        "/static/vendor/chart.umd.js", "/static/vendor/vis-network.min.js",
        "/static/img/mark.svg", "/static/img/library.svg", "/static/css/analysis.css", "/static/css/topics.css",
        "/static/js/app.js", "/static/js/graph.js", "/static/js/reports.js", "/static/js/topics.js",
    } <= loaded.keys()
    reports = loaded["/static/js/reports.js"]
    assert "report-tasks" in reports and "temperature" not in reports and "top_p" not in reports


def test_module_syntax(client):
    node = shutil.which("node")
    if not node:
        pytest.skip("此项需要 Node.js")
    for path, script in assets(client).items():
        if path.startswith("/static/js/"):
            proc = subprocess.run([node, "--input-type=module", "--check"], input=script,
                                  capture_output=True, encoding="utf-8", timeout=15)
            assert proc.returncode == 0, (path, proc.stderr)
