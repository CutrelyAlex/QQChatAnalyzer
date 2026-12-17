"""下载群体 HTML 报告和关系网络 PNG。"""

from datetime import datetime
from io import BytesIO

from flask import Blueprint, render_template, request, send_file

from src.services.report import group_report

bp = Blueprint("export", __name__)


@bp.get("/report-preview")
def report_preview():
    """提供独立的年度报告样稿，供确认视觉结构。"""
    from src.services.report_preview import sample_report

    return render_template("exports/annual_report.html", **sample_report())


@bp.post("/api/export/html")
def export_report():
    payload = request.get_json()
    if not isinstance(payload, dict) or payload.get("template") != "group_year_summary":
        raise ValueError("请选择群体年度报告模板")
    report = group_report(payload.get("cache_id"), payload.get("words"))
    now = datetime.now()
    html = render_template("exports/group_year_summary.html", **report,
                           generated_at=now.strftime("%Y-%m-%d %H:%M"))
    return send_file(BytesIO(html.encode("utf-8")), mimetype="text/html", as_attachment=True,
                     download_name=f"群聊年度总结_{now:%Y%m%d_%H%M%S}.html")


@bp.post("/api/export/network/png")
def network_png():
    """按行接收等尺寸 PNG 分块，直接返回图片，避免遗留半成品。"""
    from PIL import Image

    request.max_content_length = 48 * 1024**2
    scale = request.form.get("scale", type=int)
    tiles = request.files.getlist("tile")
    if scale not in (2, 3, 4) or len(tiles) != scale**2:
        raise ValueError("请提供对应倍率的全部图片分块")
    canvas = None
    try:
        for index, tile in enumerate(tiles):
            with Image.open(tile.stream, formats=["PNG"]) as image:
                w, h = image.size
                if w * h * scale**2 > 32_000_000 or max(w, h) * scale > 16384:
                    raise ValueError("图片过大，请缩小窗口或降低导出倍率")
                if canvas is None:
                    canvas = Image.new("RGB", (w * scale, h * scale), "white")
                elif canvas.size != (w * scale, h * scale):
                    raise ValueError("图片分块尺寸不一致")
                row, col = divmod(index, scale)
                with image.convert("RGBA") as rgba:
                    canvas.paste(rgba, (col * w, row * h), rgba)
        output = BytesIO()
        canvas.save(output, format="PNG")
        output.seek(0)
        return send_file(output, mimetype="image/png", download_name="network.png", as_attachment=True)
    except (OSError, Image.DecompressionBombError):
        raise ValueError("图片分块无法读取")
    finally:
        if canvas is not None:
            canvas.close()
