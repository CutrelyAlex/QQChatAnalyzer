"""HTTP 参数转换和响应。"""

from flask import Blueprint, jsonify, request

from src.config import Config
from src.repositories.conversation_repository import get_conversation, import_chat
from src.services import analysis, conversations
from src.services.comparison import compare
from src.services.conversations import MessageFilter

bp = Blueprint("conversations", __name__, url_prefix="/api")


def _boolean(key, default=True):
    value = request.args.get(key, "").strip().lower()
    if value in ("true", "yes", "1", "on"):
        return True
    if value in ("false", "no", "0", "off"):
        return False
    return default


def _filter():
    kind = request.args.get("filter_type", "all")
    value = request.args.get("filter_value", "")
    return MessageFilter(_boolean("include_system"), _boolean("include_recalled"),
                         date=request.args.get("date", value if kind == "date" else ""),
                         member=request.args.get("member", value if kind == "qq" else ""),
                         keyword=request.args.get("keyword", "").strip().casefold())


def _options(limit=False):
    return analysis.NetworkOptions(request.args.get("max_nodes", type=int),
                                   request.args.get("max_edges", type=int),
                                   _boolean("limit_compute", limit))


@bp.get("/files")
def files():
    rows = conversations.list_files()
    return jsonify(success=True, files=rows, count=len(rows), max_size_mb=Config.MAX_FILE_SIZE_MB)


@bp.post("/files/import")
def upload():
    # 预留表单边界的空间，真正的文件大小在写入时逐块校验。
    request.max_content_length = Config.MAX_FILE_SIZE_MB * 1024**2 + 64 * 1024
    item = request.files.get("file")
    if item is None or not item.filename:
        raise ValueError("请先选择一个聊天文件")
    try:
        import_chat(item.filename, item.stream)
    except FileExistsError:
        return jsonify(success=False, error="文件库中已有同名文件，请直接打开或重命名后导入"), 409
    return jsonify(success=True, filename=item.filename), 201


@bp.post("/load")
def load():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("请提供文件名")
    return jsonify(success=True, **conversations.load_file(data.get("filename")))


@bp.get("/personal/list/<filename>")
def members(filename):
    users = conversations.member_list(get_conversation(filename))
    return jsonify(success=True, users=users, count=len(users))


@bp.get("/preview/<filename>")
def preview(filename):
    rows = conversations.preview(get_conversation(filename), _filter(),
                                 int(request.args.get("page", 1)), int(request.args.get("page_size", 50)))
    return jsonify(success=True, **rows)


@bp.get("/preview/<filename>/stats")
def preview_stats(filename):
    return jsonify(success=True, **conversations.preview_filters(get_conversation(filename)))


@bp.get("/personal/<qq>")
def personal(qq):
    chat = get_conversation(request.args.get("file"))
    return jsonify(success=True, data=analysis.personal(chat, qq, _filter()), warnings=chat.warnings)


@bp.get("/group")
def group():
    chat = get_conversation(request.args.get("file"))
    return jsonify(success=True, data=analysis.group(chat, _filter()), warnings=chat.warnings)


@bp.get("/network")
def network():
    chat = get_conversation(request.args.get("file"))
    return jsonify(success=True, data=analysis.network(chat, _filter(), _options()), warnings=chat.warnings)


@bp.get("/compare")
def compare_files():
    options = _options(limit=True) if _boolean("include_network") else None
    return jsonify(success=True, **compare(request.args.get("left"), request.args.get("right"), _filter(), options))


@bp.get("/chat-examples")
def examples():
    rows = conversations.examples(
        get_conversation(request.args.get("file")), request.args.get("word", "").strip(),
        member=request.args.get("qq", ""), limit=request.args.get("limit", 4, type=int),
        offset=request.args.get("offset", 0, type=int),
    )
    return jsonify(success=True, **rows)
