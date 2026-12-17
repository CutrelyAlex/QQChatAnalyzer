"""QQ 聊天记录分析系统入口。"""

import logging
from pathlib import Path

from flask import Flask
from flask_cors import CORS

from src.config import Config
from src.web.routes import register_routes


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app, resources={r"/api/*": {"origins": "*", "methods": ["GET", "POST", "DELETE", "OPTIONS"]}})
    register_routes(app)
    return app


app = create_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    Path("exports").mkdir(exist_ok=True)
    Config.print_config_status()
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False)
