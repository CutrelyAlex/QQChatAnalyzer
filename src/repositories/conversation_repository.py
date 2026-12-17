"""边界受控的会话源文件仓储和最近使用内存缓存。"""

from collections import OrderedDict
import os
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import Lock

from src.config import Config
from src.domain.models import Conversation
from src.importers import read_chat


TEXTS_DIR = Path("texts")
ALLOWED_SUFFIXES = {".txt", ".json"}
_CACHE_BUDGET = 256 * 1024 * 1024
_CACHE: OrderedDict[Path, tuple[tuple[int, int, int, str], Conversation, int]] = OrderedDict()
_CACHE_BYTES = 0
_CACHE_LOCK = Lock()
_FILE_LOCKS = tuple(Lock() for _ in range(16))


def safe_chat_path(filename: str) -> Path:
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("未指定文件名")
    if "\x00" in filename or ":" in filename or PureWindowsPath(filename).is_absolute():
        raise ValueError("文件名无效")
    root = TEXTS_DIR.resolve()
    path = (TEXTS_DIR / filename).resolve()
    if path.parent != root or path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("非法路径或不支持的文件类型")
    return path


class FileTooLarge(ValueError):
    pass


def source_version(path: Path) -> tuple[int, int, int, str]:
    stat = path.stat()
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if stat.st_size > Config.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise FileTooLarge(f"文件超过 {Config.MAX_FILE_SIZE_MB} MB")
    mode = Config.JSON_TIMESTAMP_MODE if path.suffix.lower() == ".json" else ""
    return stat.st_mtime_ns, stat.st_size, stat.st_ino, mode


def _cache_weight(source_size: int, message_count: int) -> int:
    # 缓存按文件和消息条数估算，预算只约束常驻会话，不含运行中的分析任务。
    return max(source_size * 3 // 2, message_count * 768, 4096)


def get_conversation(filename: str) -> Conversation:
    global _CACHE_BYTES
    path = safe_chat_path(filename)
    with _FILE_LOCKS[hash(path) % len(_FILE_LOCKS)]:
        version = source_version(path)
        with _CACHE_LOCK:
            entry = _CACHE.pop(path, None)
            if entry and entry[0] == version:
                _CACHE[path] = entry
                return entry[1]
            if entry:
                _CACHE_BYTES -= entry[2]
        conversation = read_chat(path, use_utc=version[3] == "wysiwyg")
        if version != source_version(path):
            raise ValueError("读取期间文件已变化，请重新加载")
        _remember(path, version, conversation)
        return conversation


def _remember(path, version, conversation):
    global _CACHE_BYTES
    weight = _cache_weight(version[1], conversation.message_count_raw)
    if weight <= _CACHE_BUDGET:
        with _CACHE_LOCK:
            previous = _CACHE.pop(path, None)
            if previous:
                _CACHE_BYTES -= previous[2]
            while _CACHE and _CACHE_BYTES + weight > _CACHE_BUDGET:
                _, removed = _CACHE.popitem(last=False)
                _CACHE_BYTES -= removed[2]
            _CACHE[path] = (version, conversation, weight)
            _CACHE_BYTES += weight


def import_chat(filename, stream) -> None:
    """在独立目录校验原始文件，原子发布文件，绝不覆盖已有文件。"""
    if (not filename or PureWindowsPath(filename).name != filename
            or any(c in filename for c in '<>:"/\\|?*') or any(ord(c) < 32 for c in filename)
            or filename.partition(".")[0].upper() in {"CON", "PRN", "AUX", "NUL",
                *(f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10))}):
        raise ValueError("请提供有效的文件名")
    TEXTS_DIR.mkdir(exist_ok=True)
    path = safe_chat_path(filename)
    if path.exists() or (TEXTS_DIR / filename).is_symlink():
        raise FileExistsError
    with TemporaryDirectory(dir=TEXTS_DIR) as tmp:
        candidate = Path(tmp) / filename
        with candidate.open("xb") as output:
            size = 0
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > Config.MAX_FILE_SIZE_MB * 1024**2:
                    raise FileTooLarge(f"文件超过 {Config.MAX_FILE_SIZE_MB} MB")
                output.write(chunk)
        try:
            chat = read_chat(candidate, use_utc=Config.JSON_TIMESTAMP_MODE == "wysiwyg")
        except UnicodeError:
            raise ValueError("请使用 UTF-8 编码的聊天文件") from None
        if not chat.messages:
            raise ValueError("未发现聊天消息，请检查导出格式")
        with _FILE_LOCKS[hash(path) % len(_FILE_LOCKS)]:
            if os.name == "nt":
                # Windows rename 拒绝覆盖，兼容不支持硬链接的文件系统。
                candidate.rename(path)
            else:
                path.hardlink_to(candidate)
            _remember(path, source_version(path), chat)


def clear_cache() -> None:
    global _CACHE_BYTES
    with _CACHE_LOCK:
        _CACHE.clear()
        _CACHE_BYTES = 0


def cache_info() -> dict:
    with _CACHE_LOCK:
        return {"files": len(_CACHE), "estimated_bytes": _CACHE_BYTES, "budget_bytes": _CACHE_BUDGET}
