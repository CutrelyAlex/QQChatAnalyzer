"""带版本号的 JSON 分析缓存，不执行反序列化代码。"""

import json
import re
from datetime import datetime
from pathlib import Path
from secrets import token_hex


CACHE_DIR = Path("exports/.analysis_cache")
CACHE_VERSION = 1
_CACHE_ID = re.compile(r"^[a-f0-9]{24}$")
_CACHE_TYPES = {"personal", "group", "network"}


def _valid_filename(filename):
    return (isinstance(filename, str) and bool(filename.strip())
            and Path(filename).name == filename
            and Path(filename).suffix.lower() in {".json", ".txt"})


def _path(cache_id):
    if not isinstance(cache_id, str) or not _CACHE_ID.fullmatch(cache_id):
        raise ValueError("分析缓存标识无效")
    return CACHE_DIR / f"{cache_id}.json"


def save_cache(data):
    if not isinstance(data, dict):
        raise ValueError("分析缓存必须为对象")
    kind = data.get("type", "personal")
    filename = data.get("filename")
    payload = data.get("data", {})
    if not isinstance(kind, str) or kind not in _CACHE_TYPES:
        raise ValueError("分析缓存类型无效")
    if not _valid_filename(filename):
        raise ValueError("分析缓存文件名无效")
    if not isinstance(payload, dict):
        raise ValueError("分析结果必须为对象")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_id = token_hex(12)
    content = {
        "schema_version": CACHE_VERSION, "type": kind,
        "filename": filename, "created_at": datetime.now().isoformat(),
        "data": payload, "qq": data.get("qq"), "nickname": data.get("nickname"),
    }
    encoded = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    target, temporary = _path(cache_id), _path(cache_id).with_suffix(".tmp")
    temporary.write_text(encoded, encoding="utf-8")
    temporary.replace(target)
    return cache_id, content


def load_cache(cache_id):
    path = _path(cache_id)
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if (not isinstance(content, dict) or content.get("schema_version") != CACHE_VERSION
            or not isinstance(content.get("type"), str) or content.get("type") not in _CACHE_TYPES
            or not isinstance(content.get("data"), dict)
            or not _valid_filename(content.get("filename"))):
        return None
    return content


def list_caches():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for path in CACHE_DIR.glob("*.json"):
        try:
            content = load_cache(path.stem)
        except ValueError:
            continue
        if not content:
            continue
        kind, filename = content.get("type", "unknown"), content.get("filename") or "unknown"
        if kind == "personal":
            label = f"{filename} - {content.get('qq') or '?'} ({content.get('nickname') or '未知'})"
        elif kind == "group":
            label = f"{filename} (群体+网络分析)"
        else:
            label = f"{filename} ({kind}分析)"
        entries.append({
            "id": path.stem, "type": kind, "filename": filename, "display_name": label,
            "qq": content.get("qq"), "nickname": content.get("nickname"),
            "created_at": content.get("created_at", ""), "file_size": path.stat().st_size,
        })
    return sorted(entries, key=lambda item: item["created_at"], reverse=True)


def delete_cache(cache_id):
    path = _path(cache_id)
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True
