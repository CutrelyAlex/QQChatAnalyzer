"""消息元素的规范分类和统计字段映射。"""

from enum import IntEnum


class ElementType(IntEnum):
    UNKNOWN = 0
    TEXT = 1
    PIC = 2
    FILE = 3
    PTT = 4
    VIDEO = 5
    FACE = 6
    REPLY = 7
    GREYTIP = 8
    WALLET = 9
    ARK = 10
    MFACE = 11
    MARKDOWN = 14
    MULTIFORWARD = 16
    INLINEKEYBOARD = 17


ELEMENTS = {
    "text": ElementType.TEXT, "image": ElementType.PIC, "file": ElementType.FILE,
    "audio": ElementType.PTT, "video": ElementType.VIDEO, "face": ElementType.FACE,
    "reply": ElementType.REPLY, "system": ElementType.GREYTIP, "wallet": ElementType.WALLET,
    "json": ElementType.ARK, "market_face": ElementType.MFACE, "markdown": ElementType.MARKDOWN,
    "forward": ElementType.MULTIFORWARD, "inline_keyboard": ElementType.INLINEKEYBOARD,
}


def element_fields(counts):
    """个人和群体视图共用相同的统计字段及元素编号。"""
    return {f"element_{kind.name.lower()}_count": counts.get(kind, 0)
            for kind in ElementType if kind != ElementType.UNKNOWN}
