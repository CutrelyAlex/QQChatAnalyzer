"""Persistent annual-report jobs, live task history and unified export."""

from collections import Counter
from datetime import datetime
from io import BytesIO

from flask import Blueprint, jsonify, render_template, request, send_file

from src.repositories.conversation_repository import get_conversation
from src.services.annual_report_tasks import create_task, get_task, list_tasks


bp = Blueprint("annual_reports", __name__, url_prefix="/api/report-tasks")


@bp.get("")
def tasks():
    return jsonify(success=True, tasks=list_tasks())


@bp.post("")
def start_task():
    try:
        data = request.get_json(silent=True)
        task_id = create_task(data)
    except RuntimeError as exc:
        return jsonify(success=False, error=str(exc)), 503
    return jsonify(success=True, task_id=task_id), 202


@bp.get("/members")
def task_members():
    filename = request.args.get("filename")
    chat = get_conversation(filename)
    counts = Counter(m.sender_participant_id for m in chat.messages if not m.is_system)
    users = sorted(({"id": p.participant_id, "name": p.display_name,
                     "messages": counts.get(p.participant_id, 0)} for p in chat.participants),
                   key=lambda item: (-item["messages"], item["name"].casefold()))
    return jsonify(success=True, users=users)


@bp.get("/<task_id>")
def task_detail(task_id):
    task = get_task(task_id, request.args.get("after", 0))
    if task is None:
        return jsonify(success=False, error="年度回顾任务不存在"), 404
    return jsonify(success=True, **task)


@bp.get("/<task_id>/preview")
def preview_task(task_id):
    task = get_task(task_id)
    if task is None:
        return jsonify(success=False, error="年度回顾任务不存在"), 404
    if task["status"] != "complete" or not task.get("report"):
        return jsonify(success=False, error="报告尚未完成"), 409
    return render_template("exports/annual_report.html", **task["report"])


@bp.get("/<task_id>/export")
def export_task(task_id):
    task = get_task(task_id)
    if task is None:
        return jsonify(success=False, error="年度回顾任务不存在"), 404
    if task["status"] != "complete" or not task.get("report"):
        return jsonify(success=False, error="报告尚未完成"), 409
    now = datetime.now()
    html = render_template("exports/annual_report.html", **task["report"])
    name = task["group_name"].replace("/", "_").replace("\\", "_")
    return send_file(BytesIO(html.encode("utf-8")), mimetype="text/html", as_attachment=True,
                     download_name=f"{name}_年度回顾_{now:%Y%m%d_%H%M%S}.html")
