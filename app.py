#!/usr/bin/env python3
"""
Solando Email Open Tracker
Serves a 1x1 transparent pixel, logs opens, and shows a dashboard.
Deployed on Render (free or paid). Self-pings to stay awake.
"""

import json
import base64
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Flask, Response, request, jsonify

app = Flask(__name__)

UAE_TZ = timezone(timedelta(hours=4))
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
OPENS_FILE = DATA_DIR / "opens.json"
PROSPECTS_FILE = DATA_DIR / "prospects.json"

PIXEL_GIF = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)

API_KEY = os.environ.get("TRACKER_API_KEY", "solando2026")


def load_json(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
    return []


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_opens():
    return load_json(OPENS_FILE)


def save_open(entry):
    opens = load_opens()
    opens.append(entry)
    save_json(OPENS_FILE, opens)


def load_prospects():
    return load_json(PROSPECTS_FILE)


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
    return jsonify({"status": "ok", "opens_logged": len(load_opens())})


@app.route("/api/register", methods=["POST"])
def register_prospect():
    if request.headers.get("X-API-Key") != API_KEY:
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(force=True)
    prospects = load_prospects()
    prospects.append({
        "tracking_id": data["tracking_id"],
        "prospect": data["prospect"],
        "email": data.get("email", ""),
        "sent_date": data.get("sent_date", datetime.now(UAE_TZ).isoformat()),
    })
    save_json(PROSPECTS_FILE, prospects)
    return jsonify({"ok": True})


@app.route("/api/register-bulk", methods=["POST"])
def register_bulk():
    if request.headers.get("X-API-Key") != API_KEY:
        return jsonify({"error": "unauthorized"}), 401
    items = request.get_json(force=True)
    if not isinstance(items, list):
        return jsonify({"error": "expected array"}), 400
    prospects = load_prospects()
    for item in items:
        prospects.append({
            "tracking_id": item["tracking_id"],
            "prospect": item["prospect"],
            "email": item.get("email", ""),
            "sent_date": item.get("sent_date", datetime.now(UAE_TZ).isoformat()),
        })
    save_json(PROSPECTS_FILE, prospects)
    return jsonify({"ok": True, "registered": len(items)})


@app.route("/api/opens")
def api_opens():
    if request.args.get("key") != API_KEY:
        return jsonify({"error": "unauthorized"}), 401
    opens = load_opens()
    prospects = {p["tracking_id"]: p for p in load_prospects()}
    enriched = []
    for o in opens:
        tid = o["tracking_id"]
        p = prospects.get(tid, {})
        enriched.append({**o, "prospect": p.get("prospect", "Unknown"), "email": p.get("email", "")})
    return jsonify(enriched)


@app.route("/dashboard")
def dashboard():
    key = request.args.get("key", "")
    if key != API_KEY:
        return Response("<h2>Access denied</h2><p>Add ?key=YOUR_API_KEY to the URL</p>", status=401, mimetype="text/html")
    opens = load_opens()
    prospects = {p["tracking_id"]: p for p in load_prospects()}
    first_opens, all_opens = {}, {}
    for o in opens:
        tid = o["tracking_id"]
        all_opens.setdefault(tid, []).append(o)
        if o.get("first_open"): first_opens[tid] = o
    rows = []
    seen = set()
    for p in load_prospects():
        tid = p["tracking_id"]
        if tid in seen: continue
        seen.add(tid)
        ol = all_opens.get(tid, [])
        f = first_opens.get(tid)
        rows.append({"prospect": p.get("prospect", "?"), "email": p.get("email", ""), "sent": p.get("sent_date", ""), "opened": bool(f), "first": f["timestamp"] if f else None, "cnt": len(ol)})
    for tid, ol in all_opens.items():
        if tid not in seen:
            f = first_opens.get(tid)
            rows.append({"prospect": f"Unknown ({tid[:8]})", "email": "", "sent": "", "opened": bool(f), "first": f["timestamp"] if f else None, "cnt": len(ol)})
    rows.sort(key=lambda r: (not r["opened"], r.get("first") or "9999"))
    op = sum(1 for r in rows if r["opened"])
    tot = len(rows) or 1
    tr = ""
    for r in rows:
        st = "~â Opened" if r["opened"] else "~â³ Not yet"
        c = "#22c55e" if r["opened"] else "#94a3b8"
        fs = r["first"][:19].replace("T", " ") if r["first"] else "â"
        tr += f"<tr><td><strong>{r['prospect']}</strong></td><td>{r['email']}</td><td>{r['sent'][:10] if r['sent'] else 'â'}</td><td style='color:{c};font-weight:600'>{st}</td><td>{fs}</td><td>{r['cnt']}</td></tr>"
    html = f"""<!DOCTYPE html><html><head><title>Solando Email Tracker</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0f172a;color:#e2e8f0;padding:24px}}h1{{font-size:24px;color:#f8fafc}}.stats{{display:flex;gap:16px;margin:16px 0}}.stat{{background:#1e293b;padding:16px 24px;border-radius:12px}}.stat-value{{font-size:28px;font-weight:700;color:#38bdf8}}.stat-label{{font-size:13px;color:#94a3b8;margin-top:4px}}table{{width:100%;border-collapse:collapse;background:#1e293b;border-radius:12px;overflow:hidden;margin-top:16px}}th{{background:#334155;padding:12px 16px;text-align:left;font-size:13px;color:#94a3b8;text-transform:uppercase}}td{{padding:12px 16px;border-top:1px solid #334155;font-size:14px}}tr:hover{{background:#1e3a5f}}.refresh{{color:#38bdf8;text-decoration:none;font-size:14px}}</style></head><body><div class="header"><h1>Solando Email Tracker</h1><a class="refresh" href="/dashboard?key={key}">â» Refresh</a></div><div class="stats"><div class="stat"><div class="stat-value">{op}/{len(rows)}</div><div class="stat-label">Emails Opened</div></div><div class="stat"><div class="stat-value">{round(op/tot*100)}%</div><div class="stat-label">Open Rate</div></div><div class="stat"><div class="stat-value">{sum(r['cnt'] for r in rows)}</div><div class="stat-label">Total Opens</div></div></div><table><thead><tr><th>Prospect</th><th>Email</th><th>Sent</th><th>Status</th><th>First Open</th><th>Opens</th></tr></thead><tbody>{tr}</tbody></table></body></html>"""
    return Response(html, mimetype="text/html")


def keep_alive():
    url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if not url: return
    h = f"{url}/health"
    while True:
        time.sleep(600)
        try: urllib.request.urlopen(h, timeout=10)
        except Exception: pass


if os.environ.get("RENDER_EXTERNAL_URL"):
    t = threading.Thread(target=keep_alive, daemon=True)
    t.start()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5123))
    print(f"Tracking server running on http://localhost:{port}")
    print(f"Dashboard: http://localhost:{port}/dashboard?key={API_KEY}")
    app.run(host="0.0.0.0", port=port)
