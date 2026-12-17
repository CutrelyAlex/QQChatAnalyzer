"""分析缓存 HTTP 入口。"""

from flask import Blueprint, jsonify, request

from src.repositories.analysis_cache import delete_cache, list_caches, load_cache, save_cache

bp = Blueprint("analysis_cache", __name__)


@bp.get("/api/analysis/cache/list")
def list_analysis_cache():
    return jsonify(success=True, cache_list=list_caches())


@bp.post("/api/analysis/save")
def save_analysis():
    data = request.get_json()
    if not isinstance(data, dict) or not data.get("filename"):
        return jsonify(success=False, error="未指定文件名"), 400
    try:
        cache_id, _ = save_cache(data)
    except (TypeError, ValueError) as exc:
        return jsonify(success=False, error=f"分析结果无法序列化：{exc}"), 400
    return jsonify(success=True, cache_id=cache_id, message=f"分析数据已保存，ID：{cache_id}")


@bp.get("/api/analysis/load/<cache_id>")
def load_analysis(cache_id):
    try:
        content = load_cache(cache_id)
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    if content is None:
        return jsonify(success=False, error="缓存不存在或版本不受支持"), 404
    return jsonify(success=True, type=content.get("type"), filename=content.get("filename"),
                    data=content.get("data"), qq=content.get("qq"), nickname=content.get("nickname"))


@bp.delete("/api/analysis/delete/<cache_id>")
def delete_analysis(cache_id):
    try:
        deleted = delete_cache(cache_id)
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    if not deleted:
        return jsonify(success=False, error="缓存不存在"), 404
    return jsonify(success=True, message="缓存已删除")
