"""会话列表、查询、预览与例句。只为当前页创建展示记录。"""

from dataclasses import dataclass
from datetime import datetime
from itertools import islice

from src.domain.models import Conversation, Message
from src.repositories.conversation_repository import (
    ALLOWED_SUFFIXES, TEXTS_DIR, get_conversation, safe_chat_path,
)


@dataclass(frozen=True, slots=True)
class MessageFilter:
    include_system: bool = True
    include_recalled: bool = True
    date: str = ""
    member: str = ""
    keyword: str = ""

    def select(self, chat: Conversation):
        if self == MessageFilter():
            return chat.messages
        return (m for m in chat.messages
                if (self.include_system or not m.is_system)
                and (self.include_recalled or not m.is_recalled)
                and (not self.member or self.member == m.sender_participant_id)
                and (not self.keyword or self.keyword in (m.content_text or m.text).casefold())
                and (not self.date or m.parsed_time.date().isoformat().startswith(self.date)))


def list_files():
    TEXTS_DIR.mkdir(exist_ok=True)
    result = []
    for path in TEXTS_DIR.iterdir():
        if path.suffix.lower() not in ALLOWED_SUFFIXES or not path.is_file() or path.is_symlink():
            continue
        stat = path.stat()
        result.append({"name": path.name, "size": stat.st_size, "ext": path.suffix.lower(),
                       "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()})
    return sorted(result, key=lambda item: item["modified"], reverse=True)


def load_file(filename: str) -> dict:
    chat = get_conversation(filename)
    path = safe_chat_path(filename)
    return {
        "title": chat.title, "filename": filename, "ext": path.suffix.lower(), "message": f"文件 {filename} 已加载",
        "size_mb": round(path.stat().st_size / 1024**2, 2), "warnings": chat.warnings,
        "message_count": len(chat.messages), "member_count": len(chat.participants),
    }


def member_list(chat: Conversation):
    members = []
    for p in chat.participants:
        known = set(p.display_name_history)
        aliases = (*p.member_names, p.nick_name)
        members.append({
            "id": p.participant_id, "qq": p.uin, "uid": p.uid, "name": p.display_name,
            "names": p.display_name_history,
            "aliases": list(dict.fromkeys(name for name in aliases if name and name not in known)),
        })
    return sorted(members, key=lambda item: (item["name"], item["qq"], item["id"]))


def _record(m: Message, text: str):
    return {"timestamp": m.time, "sender": m.sender_name, "qq": m.sender_participant_id, "content": text}


def preview(chat: Conversation, selection: MessageFilter, page: int, page_size: int):
    if page < 1 or not 1 <= page_size <= 1000:
        raise ValueError("页码必须为正整数，每页可显示 1 至 1000 条消息")
    start = (page - 1) * page_size
    selected = selection.select(chat)
    if selected is chat.messages:
        total = len(chat.messages)
        rows = chat.messages[start:start + page_size]
    else:
        total, rows = 0, []
        for m in selected:
            if start <= total < start + page_size:
                rows.append(m)
            total += 1
    return {
        "records": [_record(m, m.content_text or m.text) for m in rows],
        "total": total, "page": page, "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


def preview_filters(chat: Conversation):
    return {
        "dates": sorted({m.parsed_time.date().isoformat() for m in chat.messages}),
        "qqs": [{"qq": p.participant_id, "sender": p.display_name}
                for p in sorted(chat.participants, key=lambda p: p.participant_id)],
    }


def examples(chat: Conversation, word: str, *, member="", offset=0, limit=4):
    if not word:
        raise ValueError("缺少热词")
    limit = max(1, min(limit, 50))
    offset = max(0, offset)
    rows = MessageFilter(False, False, member=member).select(chat)
    hits = (m for m in rows if word in m.text)
    page = list(islice(hits, offset, offset + limit + 1))
    items = [_record(m, m.text) for m in page[:limit]]
    return {"word": word, "examples": items, "next_offset": offset + len(items),
            "limit": limit, "offset": offset, "has_more": len(page) > limit}
