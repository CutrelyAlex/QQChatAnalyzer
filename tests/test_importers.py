"""使用合成数据验证 QQ 导出格式，不把真实聊天写入仓库。"""

import json
from pathlib import Path

import pytest

from src.domain.elements import ElementType
from src.importers import read_chat


def sample(mid, uid, elements, **fields):
    return {
        "id": mid, "seq": "1", "timestamp": 1700000000000,
        "type": "text", "sender": {"uid": uid, "uin": uid[1:], "name": uid,
                                   "nickname": "昵称", "groupCard": "群名片"},
        "content": {"text": "展示文本", "elements": elements},
        "system": False, "recalled": False, **fields,
    }


def load(tmp_path, rows):
    path = tmp_path / "sample.json"
    path.write_text(json.dumps({"messages": rows, "chatInfo": {"name": "测试群", "type": "group"}}),
                    encoding="utf-8")
    return read_chat(path)


def test_new_export_with_forward_reference_and_mentions(tmp_path):
    first = sample("a", "u1", [
        {"type": "reply", "data": {"referencedMessageId": "b", "content": "引用"}},
        {"type": "at", "data": {"uid": "u2"}},
        {"type": "text", "data": {"text": "发言内容"}},
        {"type": "image", "data": {}}, {"type": "image", "data": {}},
    ], type="reply")
    first["content"]["mentions"] = [{"uid": "u2"}]
    chat = load(tmp_path, [first, sample("b", "u2", [], recalled=True),
                           sample("c", "u0", [{"type": "system", "data": {}}], system=True)])
    m = chat.messages[0]
    assert chat.title == "测试群"
    assert len(chat.participants) == 2
    assert chat.participants[0].member_names == ["群名片"]
    assert chat.participants[0].nick_name == "昵称"
    assert m.message_id == "a" and m.message_seq == "1"
    assert m.reply_sender == "u2" and m.mentions == ("u2",)
    assert m.text == "发言内容" and m.content_text == "展示文本"
    assert m.element_counts[ElementType.PIC] == 2
    assert chat.messages[1].is_recalled and chat.messages[2].is_system
    assert chat.warnings == ["缺少文本元素，使用展示文本（1）"]


def test_unknown_elements_and_external_replies_are_reported(tmp_path):
    chat = load(tmp_path, [sample("a", "u1", [
        {"type": "reply", "data": {"referencedMessageId": "outside", "senderUin": "2"}},
        {"type": "unknown", "data": {}},
    ], type="reply"), sample("b", "u2", [{"type": "audio", "data": {}}])])
    assert chat.messages[0].reply_sender == "u2"
    assert len(chat.warnings) == 2
    assert not chat.messages[1].text


@pytest.mark.parametrize("rows", [
    [{"timestamp": 1700000000000, "sender": {}, "content": {"text": "旧记录"}}],
    [sample("a", "u1", [], timestamp="bad")],
    [sample("a", "u1", []), sample("a", "u2", [])],
])
def test_invalid_rows_are_not_silently_imported(tmp_path, rows):
    with pytest.raises(ValueError, match="messages"):
        load(tmp_path, rows)
