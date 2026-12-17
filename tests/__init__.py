"""QQ 聊天记录分析回归测试。"""


def read_json(response):
    assert response.status_code == 200, response.get_data(as_text=True)[:250]
    body = response.get_json()
    assert body["success"]
    return body
