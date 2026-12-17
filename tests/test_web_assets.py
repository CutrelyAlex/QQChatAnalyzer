"""检查首页引用的本地资源和各脚本共享的全局作用域。"""
import json
import re
import shutil
import subprocess

import pytest


def test_home_static_assets(client):
    html = client.get("/").get_data(as_text=True)
    assets = re.findall(r'(?:href|src)="(/static/[^"]+)"', html)
    assert {"/static/vendor/chart.umd.js", "/static/vendor/vis-network.min.js"} <= set(assets)
    failed = []
    for url in assets:
        with client.get(url) as response:
            if response.status_code != 200:
                failed.append((url, response.status_code))
    assert not failed, failed


def test_page_script_declarations(client):
    """同一全局作用域内按模板顺序加载自有脚本。未模拟点击或绘图。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("此项需要 Node.js")
    html = client.get("/").get_data(as_text=True)
    paths = re.findall(r'src="(/static/js/[^"]+\.js)"', html)
    assert paths
    scripts = {}
    for path in paths:
        with client.get(path) as response:
            assert response.status_code == 200
            scripts[path] = response.get_data(as_text=True)
    check = """
    const vm = require('node:vm');
    const files = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
    const ctx = vm.createContext({
      document: {readyState:'loading', addEventListener(){}, getElementById(){return null},
                 querySelectorAll(){return []}},
      localStorage: {getItem(){return null}}, addEventListener(){}, console
    });
    ctx.window = ctx;
    for (const [filename, code] of Object.entries(files)) {
      new vm.Script(code, {filename}).runInContext(ctx);
    }
    """
    proc = subprocess.run([node, "-e", check], input=json.dumps(scripts), text=True,
                          capture_output=True, encoding="utf-8", timeout=15)
    assert proc.returncode == 0, proc.stderr
