"""个人、群体和网络分析的统一入口。"""

from dataclasses import dataclass

from src.analysis.group import analyze_group
from src.analysis.network.core import NetworkAnalyzer
from src.analysis.personal import analyze_personal, resolve_member
from src.domain.models import Conversation
from .conversations import MessageFilter


@dataclass(frozen=True, slots=True)
class NetworkOptions:
    max_nodes: int | None = None
    max_edges: int | None = None
    limit_compute: bool = False


def personal(chat: Conversation, key: str, filters=MessageFilter()):
    member = resolve_member(chat.participants, key)
    return analyze_personal(filters.select(chat), chat.participants, member)


def group(chat: Conversation, filters=MessageFilter(), *, with_words=True):
    return analyze_group(filters.select(chat), with_words=with_words)


def network(chat: Conversation, filters=MessageFilter(), options=NetworkOptions()):
    analyzer = NetworkAnalyzer(max_nodes_for_viz=options.max_nodes, max_edges_for_viz=options.max_edges,
                               limit_compute=options.limit_compute)
    analyzer.load_messages(filters.select(chat))
    return analyzer.analyze().to_dict()
