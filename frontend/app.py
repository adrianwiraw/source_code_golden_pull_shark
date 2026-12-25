import os

import httpx
from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)
API_URL = os.environ.get("BOT_API_URL", "http://127.0.0.1:8000").rstrip("/")

API_ROUTES = {
    "status": "GET",
    "runs": "GET",
    "run": "POST",
    "pause": "POST",
    "resume": "POST",
}


@app.get("/")
def dashboard():
    return render_template("dashboard.html")


@app.route("/api/<action>", methods=["GET", "POST"])
def proxy_api(action: str):
    allowed_method = API_ROUTES.get(action)
    if allowed_method is None:
        return jsonify(error="not_found"), 404
    if request.method != allowed_method:
        return jsonify(error="method_not_allowed"), 405

    headers = {}
    authorization = request.headers.get("Authorization")
    if authorization:
        headers["Authorization"] = authorization
    params = request.args if action == "run" else None

    try:
        upstream = httpx.request(
            request.method,
            f"{API_URL}/{action}",
            headers=headers,
            params=params,
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        app.logger.warning("Bot API request failed: %s", exc)
        return jsonify(error="bot_api_unavailable"), 502

    return Response(
        upstream.content,
        status=upstream.status_code,
        content_type=upstream.headers.get("content-type", "application/json"),
    )
