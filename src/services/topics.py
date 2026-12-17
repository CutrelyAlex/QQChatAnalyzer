"""每次只缓存最近一份文件的紧凑词索引，原文仍由会话仓储管理。"""

from threading import Lock

from src.analysis.relay import relays
from src.analysis.topics import build_index, trends
from src.repositories.conversation_repository import get_conversation, safe_chat_path, source_version


_index_lock = Lock()
_cached = None
_BUDGET = 48 * 1024**2


def _source(filename):
    global _cached
    path = safe_chat_path(filename)
    with _index_lock:
        key = (path, source_version(path))
        chat = get_conversation(filename)
        if _cached is not None and _cached[0] == key:
            index = _cached[1]
        else:
            _cached = None
            index = build_index(chat)
        if key[1] != source_version(path):
            raise ValueError("统计期间文件已变化，请重新打开")
        if _cached is None and index.size_bytes() <= _BUDGET:
            _cached = (key, index)
        return chat, index


def _keyword(value):
    word = value.strip().casefold()
    if len(word) > 64:
        raise ValueError("搜索词不能超过 64 个字符")
    return word


def word_trends(filename, period, word, selected):
    term = _keyword(word)
    return trends(*_source(filename), period, term, selected)


def topic_relays(filename, minutes, word, sort, page, period, selected):
    term = _keyword(word)
    return relays(*_source(filename), minutes, term, sort, page, period, selected)
