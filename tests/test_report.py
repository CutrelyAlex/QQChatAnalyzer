"""验证离线报告只展示所选分析的热词和可公开显示的例句。"""

import pytest

from . import read_json


WORDS = ["松林", "海棠", "竹园", "初名", "乙一", "甲二", "示例", "<script>"]


@pytest.fixture()
def report(client):
    stats = read_json(client.get("/api/group?file=demo.json"))["data"]
    stats["hot_words"] = [{"word": word, "count": 2} for word in WORDS]
    result = read_json(client.post("/api/analysis/save", json={
        "filename": "demo.json", "type": "group", "data": {"group_stats": stats},
    }))
    return {"template": "group_year_summary", "cache_id": result["cache_id"], "words": WORDS}


def test_offline_report(client, report):
    response = client.post("/api/export/html", json=report)
    assert response.status_code == 200 and response.mimetype == "text/html"
    assert response.headers["Content-Disposition"].startswith("attachment")
    html = response.get_data(as_text=True)
    assert "demo.json" in html and "活跃日均消息" in html
    assert "松林甲一" in html and "竹园丙一" in html
    assert "海棠乙二" not in html and "竹园丙二" not in html
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "u_11111" not in html


@pytest.mark.parametrize("words", [WORDS[:7], WORDS[:7] + ["松林"], WORDS[:7] + ["未选入词库"]])
def test_reject_invalid_words(client, report, words):
    response = client.post("/api/export/html", json={**report, "words": words})
    assert response.status_code == 400
    assert response.get_json()["error"]
