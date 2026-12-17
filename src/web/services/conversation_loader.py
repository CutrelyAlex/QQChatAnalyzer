from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import compress
from pathlib import Path
from threading import Lock
from typing import Any

from src.chat_import import load_chat_file
from src.chat_import.loader import message_selection, select_messages
from src.chat_import.schema import Conversation
from src.config import Config


# texts 目录与允许的输入文件类型
TEXTS_DIR = Path('texts')
ALLOWED_SUFFIXES = {'.txt', '.json'}


@dataclass(frozen=True)
class _CachedConversation:
    version: tuple[int, int, int, str]
    conversation: Conversation
    messages: list[dict[str, Any]]
    warnings: list[str]


# 每个进程最多保留四个文件，最近使用的排在末尾。
_CACHE_LIMIT = 4
_CONV_CACHE: dict[Path, _CachedConversation] = {}
_CACHE_LOCK = Lock()
# 按路径分组加锁，避免同一文件被并发解析，且不在解析期间持有全局缓存锁。
_LOAD_LOCKS = tuple(Lock() for _ in range(16))


def safe_texts_file_path(filename: str) -> Path:
    """把用户输入的文件名映射到 texts/ 下，仅允许 .txt/.json。"""
    if not filename or not isinstance(filename, str):
        raise ValueError('未指定文件名')

    texts_dir = TEXTS_DIR.resolve()
    candidate = (TEXTS_DIR / filename).resolve()

    if texts_dir not in candidate.parents and candidate != texts_dir:
        raise ValueError('非法文件路径')

    if candidate.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError('不支持的文件类型')

    return candidate


def format_time_from_ts_ms(ts_ms: int, *, use_utc: bool = False) -> str:
    """把 epoch ms 转为时间字符串。

    - JSON：timestamp epoch 以 UTC 计算；展示也用 UTC（wysiwyg 模式）
    - TXT：保持旧语义（本地时间）。
    """
    parsed_time = datetime_from_ts_ms(ts_ms, use_utc=use_utc)
    return parsed_time.strftime('%Y-%m-%d %H:%M:%S') if parsed_time else ''


def datetime_from_ts_ms(ts_ms: int, *, use_utc: bool = False) -> datetime | None:
    """把 epoch 毫秒转成兼容旧时间字符串的无时区时间。"""
    try:
        if not ts_ms:
            return None
        if use_utc:
            value = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
            return value.replace(tzinfo=None, microsecond=0)
        value = datetime.fromtimestamp(ts_ms / 1000)
        return value.replace(microsecond=0)
    except (OverflowError, OSError, TypeError, ValueError):
        return None


def parse_bool_query(value: str | None, *, default: bool = False) -> bool:
    if value is None:
        return default
    s = str(value).strip().lower()
    if s in ('1', 'true', 'yes', 'on'):
        return True
    if s in ('0', 'false', 'no', 'off'):
        return False
    return default


def _load_source(filepath: Path) -> _CachedConversation:
    mode = Config.JSON_TIMESTAMP_MODE if filepath.suffix.lower() == '.json' else ''
    with _LOAD_LOCKS[hash(filepath) % len(_LOAD_LOCKS)]:
        try:
            stat = filepath.stat()
        except FileNotFoundError:
            with _CACHE_LOCK:
                _CONV_CACHE.pop(filepath, None)
            raise FileNotFoundError('文件不存在') from None

        version = (stat.st_mtime_ns, stat.st_size, stat.st_ino, mode)
        with _CACHE_LOCK:
            cached = _CONV_CACHE.pop(filepath, None)
            if cached and cached.version == version:
                _CONV_CACHE[filepath] = cached
                return cached

        result = load_chat_file(str(filepath))
        messages = _adapt_messages(result.conversation, use_utc_time=mode == 'wysiwyg')
        entry = _CachedConversation(version, result.conversation, messages, result.warnings)
        with _CACHE_LOCK:
            _CONV_CACHE[filepath] = entry
            if len(_CONV_CACHE) > _CACHE_LIMIT:
                del _CONV_CACHE[next(iter(_CONV_CACHE))]
        return entry


def load_conversation_and_messages(filename: str, *, options: dict[str, bool] | None = None):
    """返回同一范围的会话和分析字典。缓存里的消息对象只供读取。"""
    source = _load_source(safe_texts_file_path(filename))
    selection = message_selection(source.conversation, options)
    if selection is None:
        return source.conversation, source.messages, source.warnings
    conversation = select_messages(source.conversation, selection)
    return conversation, list(compress(source.messages, selection)), source.warnings


def _adapt_messages(conv: Conversation, *, use_utc_time: bool) -> list[dict[str, Any]]:
    """在完整会话上解析回复关系，同一文件各筛选条件共用转换结果。"""
    # participantId -> displayName
    pid_to_name = {p.participant_id: p.display_name for p in (conv.participants or [])}

    # message_id -> sender_participant_id，用于把 reply 引用解析到“回复了谁”
    message_id_to_sender: dict[str, str] = {}
    for m in conv.messages:
        if m.message_id and m.sender_participant_id:
            message_id_to_sender[str(m.message_id)] = str(m.sender_participant_id)

    messages = []
    for m in conv.messages:
        parsed_time = datetime_from_ts_ms(m.timestamp_ms, use_utc=use_utc_time)
        time_str = parsed_time.strftime('%Y-%m-%d %H:%M:%S') if parsed_time else ''

        qq = m.sender_participant_id or 'system'
        sender = m.sender_name or pid_to_name.get(qq, qq) or ('系统' if qq == 'system' else qq)

        mention_targets = []
        for it in (m.mentions or []):
            try:
                pid = getattr(it, 'target_participant_id', None)
                name = getattr(it, 'target_name', None)
                uin = getattr(it, 'target_uin', None)
                uid = getattr(it, 'target_uid', None)
                mention_targets.append(pid or uin or uid or name)
            except Exception:
                continue
        mention_targets = [str(x) for x in mention_targets if x]

        reply_to_mid = None
        if m.reply_to is not None:
            reply_to_mid = getattr(m.reply_to, 'target_message_id', None)
            if reply_to_mid is not None:
                reply_to_mid = str(reply_to_mid)

        reply_to_qq = message_id_to_sender.get(reply_to_mid) if reply_to_mid else None

        content_clean = m.text or ''
        content_raw = m.content_text or content_clean

        messages.append({
            'time': time_str,
            'sender': sender,
            'qq': str(qq),
            'content': content_clean,
            'content_raw': content_raw,

            # structured meta
            'timestamp_ms': int(m.timestamp_ms or 0),
            '_parsed_time': parsed_time,
            'message_id': str(m.message_id) if m.message_id is not None else None,
            'is_system': bool(m.is_system),
            'is_recalled': bool(m.is_recalled),
            'message_type': str(m.message_type or 'unknown'),
            'element_counts': dict(getattr(m, 'element_counts', None) or {}),
            'mention_count': int(len(mention_targets)),
            'mentions': mention_targets,
            'reply_to_message_id': reply_to_mid,
            'reply_to_qq': reply_to_qq,
        })

    return messages
