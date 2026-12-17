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
    LIVEGIFT = 12
    STRUCTLONGMSG = 13
    MARKDOWN = 14
    GIPHY = 15
    MULTIFORWARD = 16
    INLINEKEYBOARD = 17
    INTEXTGIFT = 18
    CALENDAR = 19
    YOLOGAMERESULT = 20
    AVRECORD = 21
    FEED = 22
    TOFURECORD = 23
    ACEBUBBLE = 24
    ACTIVITY = 25
    TOFU = 26
    FACEBUBBLE = 27
    SHARELOCATION = 28
    TASKTOPMSG = 29
    RECOMMENDEDMSG = 43
    ACTIONBAR = 44


ELEMENTS = {
    "text": ElementType.TEXT, "image": ElementType.PIC, "file": ElementType.FILE,
    "audio": ElementType.PTT, "video": ElementType.VIDEO, "face": ElementType.FACE,
    "reply": ElementType.REPLY, "system": ElementType.GREYTIP, "wallet": ElementType.WALLET,
    "json": ElementType.ARK, "market_face": ElementType.MFACE, "markdown": ElementType.MARKDOWN,
    "forward": ElementType.MULTIFORWARD, "inline_keyboard": ElementType.INLINEKEYBOARD,
    "giphy": ElementType.GIPHY, "live_gift": ElementType.LIVEGIFT,
    "struct_long_msg": ElementType.STRUCTLONGMSG, "intext_gift": ElementType.INTEXTGIFT,
    "calendar": ElementType.CALENDAR, "yolo_game_result": ElementType.YOLOGAMERESULT,
    "av_record": ElementType.AVRECORD, "feed": ElementType.FEED,
    "tofu_record": ElementType.TOFURECORD, "ace_bubble": ElementType.ACEBUBBLE,
    "activity": ElementType.ACTIVITY, "tofu": ElementType.TOFU,
    "face_bubble": ElementType.FACEBUBBLE, "share_location": ElementType.SHARELOCATION,
    "task_top_msg": ElementType.TASKTOPMSG, "recommended_msg": ElementType.RECOMMENDEDMSG,
    "action_bar": ElementType.ACTIONBAR,
}


def element_fields(counts):
    """个人和群体视图共用相同的统计字段及元素编号。"""
    return {f"element_{kind.name.lower()}_count": counts.get(kind, 0)
            for kind in ElementType if kind != ElementType.UNKNOWN}
