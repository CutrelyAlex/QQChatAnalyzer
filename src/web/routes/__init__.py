"""注册页面、业务接口和统一的错误响应。"""

from flask import jsonify, render_template, request

from src.repositories.conversation_repository import FileTooLarge
from . import ai, analysis_cache, annual_reports, conversations, export, system, topics


def register_routes(app):
    app.register_blueprint(conversations.bp)
    app.register_blueprint(topics.bp)
    app.register_blueprint(ai.bp)
    app.register_blueprint(analysis_cache.bp)
    app.register_blueprint(export.bp)
    app.register_blueprint(annual_reports.bp)
    app.add_url_rule("/api/system/info", view_func=system.system_info)

    @app.before_request
    def require_same_origin():
        origin = request.headers.get("Origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin != request.host_url.rstrip("/"):
            return jsonify(success=False, error="请从当前服务页面操作"), 403

    @app.errorhandler(413)
    def too_large(error):
        message = "导出图片过大，请降低倍率" if request.endpoint == "export.network_png" else "导入文件超过大小限制"
        return jsonify(success=False, error=message), 413

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(success=False, error=str(error)), 413 if isinstance(error, FileTooLarge) else 400

    @app.errorhandler(FileNotFoundError)
    def missing(error):
        return jsonify(success=False, error="文件或分析缓存不存在"), 404

    @app.errorhandler(LookupError)
    def unknown_member(error):
        return jsonify(success=False, error=str(error)), 404

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def http_error(error):
        return jsonify(success=False, error=error.name), error.code
