#!/usr/bin/env python3
"""
Solando Email Open Tracker
A tiny Flask server that serves a 1x1 transparent pixel and logs opens.
"""

import json
import base64
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Flask, Response, request

app = Flask(__name__)

UAE_TZ = timezone(timedelta(hours=4))
TRACKER_DIR = Path(__file__).parent
OPENS_FILE = TRACKER_DIR / "opens.json"

PIXEL_GIF = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)


def load_opens():
    if OPENS_FILE.exists():
        return json.loads(OPENS_FILE.read_text(encoding="utf-8"))
    return []


def save_open(data):
    opens = load_opens()
    opens.append(data)
    OPENS_FILE.write_text(json.dumps(opens, indent=2, ensure_ascii=False), encoding="utf-8")


@app.route("/t/<tracking_id>.gif")
def track(tracking_id):
    now = datetime.now(UAE_TZ)
    opens = load_opens()
    already_opened = any(o["tracking_id"] == tracking_id for o in opens)

    save_open({
        "tracking_id": tracking_id,
        "first_open": not already_opened,
        "timestamp": now.isoformat(),
        "ip": request.headers.get("X-Forwarded-For", request.remote_addr),
        "user_agent": request.headers.get("User-Agent", "")[:200],
    })

    return Response(
        PIXEL_GIF,
        mimetype="image/gif",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.route("/health")
def health():
    return {"status": "ok", "opens_logged": len(load_opens())}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5123))
    print(f"Tracking server running on http://localhost:{port}")
    print(f"Pixel URL format: http://localhost:{port}/t/TRACKING_ID.gif")
    app.run(host="0.0.0.0", port=port)
