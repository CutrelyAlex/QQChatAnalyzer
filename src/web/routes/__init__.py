"""注册页面、业务接口和统一的错误响应。"""

from flask import jsonify, render_template

from src.repositories.conversation_repository import FileTooLarge
from . import ai, analysis_cache, conversations, export, system


def register_routes(app):
    app.register_blueprint(conversations.bp)
    app.register_blueprint(ai.bp)
    app.register_blueprint(analysis_cache.bp)
    app.register_blueprint(export.bp)
    app.add_url_rule("/api/system/info", view_func=system.system_info)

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
