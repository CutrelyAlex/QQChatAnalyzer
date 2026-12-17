"""按文件类型选择唯一导入器。"""

from pathlib import Path

from src.domain.models import Conversation
from .json_chat import read_json
from .txt_chat import read_txt


def read_chat(path: Path, *, use_utc: bool = False) -> Conversation:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return read_json(path, use_utc=use_utc)
    if suffix == ".txt":
        return read_txt(path)
    raise ValueError(f"不支持的文件类型: {suffix}")
