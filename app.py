"""QQ 聊天记录分析系统入口。"""

import logging
import socket
from pathlib import Path

from flask import Flask

from src.config import Config
from src.web.routes import register_routes


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    register_routes(app)
    return app


app = create_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    Path("exports").mkdir(exist_ok=True)
    Config.print_config_status()
    port = Config.PORT
    if port:
        address = socket.getaddrinfo(Config.HOST, port, type=socket.SOCK_STREAM)[0]
        family, socket_type, protocol, _, bind_address = address
        try:
            with socket.socket(family, socket_type, protocol) as probe:
                probe.bind(bind_address)
        except OSError:
            address = socket.getaddrinfo(Config.HOST, 0, type=socket.SOCK_STREAM)[0]
            family, socket_type, protocol, _, bind_address = address
            with socket.socket(family, socket_type, protocol) as probe:
                probe.bind(bind_address)
                port = probe.getsockname()[1]
            logging.warning(
                "Flask 端口 %s 无法使用，改用备用端口 %s。",
                Config.PORT,
                port,
            )

    app.run(host=Config.HOST, port=port, debug=Config.DEBUG, use_reloader=False)
