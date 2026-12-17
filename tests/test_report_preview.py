"""年度报告样稿包含主要卡片与浏览交互。"""


def test_group_year_cards_preview(client):
    response = client.get("/report-preview")
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    html = response.get_data(as_text=True)
    for text in (
        "周末摸鱼研究所", "群聊档案", "年度 MVP", "性格画像", "互动榜",
        "人际关系与网络", "小圈子观察", "热词云 Top 15", "24 小时活跃节奏",
        "年度大事记", "热词兴衰", "查看纯数据版", "打印 / 另存 PDF",
        "touchend", "ArrowRight", "@keyframes enter", "prefers-reduced-motion",
    ):
        assert text in html
    assert 'src="https://' not in html and 'href="https://' not in html


def test_persistent_offline_annual_report_task(client):
    import time

    response = client.post("/api/report-tasks", json={
        "filename": "demo.json", "group_name": "测试群", "with_ai": False,
        "modules": {"trends": True, "events": False},
    })
    assert response.status_code == 202
    task_id = response.json["task_id"]
    result = None
    for _ in range(100):
        result = client.get(f"/api/report-tasks/{task_id}").json
        if result["status"] in {"complete", "failed"}:
            break
        time.sleep(.05)
    assert result["status"] == "complete", result
    assert result["report"]["filename"] == "测试群"
    assert result["report"]["has_ai"] is False
    assert result["events"]
    preview = client.get(f"/api/report-tasks/{task_id}/preview")
    assert preview.status_code == 200
    assert "测试群" in preview.get_data(as_text=True)
    exported = client.get(f"/api/report-tasks/{task_id}/export")
    assert exported.status_code == 200
    assert exported.mimetype == "text/html"
