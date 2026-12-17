"""热词兴衰和话题接力。"""

from flask import Blueprint, jsonify, request

from src.services.topics import topic_relays, word_trends

bp = Blueprint("topics", __name__, url_prefix="/api/topics")


@bp.get("/trends")
def trends():
    query = request.args
    data = word_trends(query.get("file"), query.get("period", "week"),
                       query.get("word", ""), query.get("selected", ""))
    return jsonify(success=True, data=data)


@bp.get("/relays")
def relays():
    query = request.args
    data = topic_relays(query.get("file"), int(query.get("minutes", 10)),
                        query.get("word", ""), query.get("sort", "people"), int(query.get("page", 1)),
                        query.get("period", "week"), query.get("selected", ""))
    return jsonify(success=True, data=data)
