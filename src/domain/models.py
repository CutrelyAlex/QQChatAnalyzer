"""聊天领域对象。标识统一为字符串，时间统一为毫秒和一次计算的展示时间。"""

from dataclasses import dataclass, field
from datetime import datetime

from .elements import ElementType


@dataclass(slots=True)
class Participant:
    participant_id: str
    display_name: str
    uid: str = ""
    uin: str = ""
    display_name_history: list[str] = field(default_factory=list)
    member_names: list[str] = field(default_factory=list)
    nick_name: str = ""

    def update(self, name: str, card: str = "", nickname: str = "") -> None:
        self.display_name = name
        if not self.display_name_history or self.display_name_history[-1] != name:
            self.display_name_history.append(name)
        if card and card not in self.member_names:
            self.member_names.append(card)
        if nickname:
            self.nick_name = nickname


@dataclass(frozen=True, slots=True)
class Message:
    timestamp_ms: int
    parsed_time: datetime
    sender_participant_id: str
    sender_name: str
    text: str
    content_text: str
    message_type: str
    element_counts: dict[int, int] = field(default_factory=dict)
    mentions: tuple[str, ...] = ()
    message_id: str = ""
    message_seq: str = ""
    reply_id: str = ""
    reply_sender: str = ""
    is_system: bool = False
    is_recalled: bool = False

    @property
    def is_reply(self) -> bool:
        return bool(self.reply_id) or self.message_type == "reply" or ElementType.REPLY in self.element_counts

    @property
    def time(self) -> str:
        return self.parsed_time.isoformat(sep=" ", timespec="seconds")


@dataclass(slots=True)
class Conversation:
    conversation_id: str
    type: str
    title: str
    participants: list[Participant]
    messages: list[Message]
    warnings: list[str] = field(default_factory=list)
    source_stats: dict = field(default_factory=dict)

    @property
    def message_count_raw(self) -> int:
        return len(self.messages)
