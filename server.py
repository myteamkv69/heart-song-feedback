#!/usr/bin/env python3
"""Heart Song feedback page server.
Serves ./site, records visits, song plays, shares and Join 3Up Pro clicks in events.jsonl,
and comments in comments.jsonl under DATA_DIR.

Environment:
  PORT            port to listen on (Render sets this)
  DATA_DIR        where tracking files are stored (use a persistent disk mount to keep data across restarts)
  STATS_PASSWORD  password for /stats and /api/stats (HTTP basic auth, user "ken"). If unset, stats are disabled.
  JOIN_URL        where the Join 3Up Pro button goes (default: teambuild2027 3Up Pro link)
  SHARE_POST_URL  optional: Ken's Facebook post URL for the share buttons (default: this page's own link)
"""
import base64, hmac, json, os, secrets, sys
from datetime import datetime
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")
DATA = os.environ.get("DATA_DIR") or os.path.join(HERE, "data")
os.makedirs(DATA, exist_ok=True)
EVENTS = os.path.join(DATA, "events.jsonl")
COMMENTS = os.path.join(DATA, "comments.jsonl")
TYPES = {"visit", "play", "share", "join_click"}
DEFAULT_JOIN = "https://3uppro.com/r.php?ref=teambuild2027"

def join_url():
    u = (os.environ.get("JOIN_URL") or "").strip()
    return u if u.startswith("https://") or u.startswith("http://") else DEFAULT_JOIN

def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def append(path, rec):
    with open(path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def read(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out

def stats():
    ev = read(EVENTS)
    cm = read(COMMENTS)
    visits = [e for e in ev if e["type"] == "visit"]
    shares = [e for e in ev if e["type"] == "share"]
    by_method = {}
    for s in shares:
        by_method[s.get("method", "?")] = by_method.get(s.get("method", "?"), 0) + 1
    wants = {}
    for c in cm:
        wants[c.get("want") or "no answer"] = wants.get(c.get("want") or "no answer", 0) + 1
    plays = {}
    for e in ev:
        if e["type"] == "play":
            plays[e.get("song", "?")] = plays.get(e.get("song", "?"), 0) + 1
    return {
        "visits": len(visits),
        "unique_visitors": len({e.get("vid") for e in visits}),
        "song_plays": len([e for e in ev if e["type"] == "play"]),
        "song_plays_by_song": plays,
        "comments": len(cm),
        "comment_answers": wants,
        "shares": len(shares),
        "shares_by_method": by_method,
        "join_3uppro_clicks": len([e for e in ev if e["type"] == "join_click"]),
        "join_url": join_url(),
    }

def esc(s):
    import html
    return html.escape(str(s))

def stats_page():
    st = stats()
    rows = "".join(f"<tr><th>{esc(k.replace('_', ' '))}</th><td>{esc(json.dumps(v) if isinstance(v, dict) else v)}</td></tr>" for k, v in st.items())
    cms = "".join(
        f"<tr><td>{esc(c.get('at',''))}</td><td>{esc(c.get('want') or '-')}</td><td>{esc(c.get('name') or '-')}</td><td>{esc(c.get('email') or '-')}</td><td>{esc(c.get('comment',''))}</td></tr>"
        for c in reversed(read(COMMENTS)))
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Heart Song feedback — tracking</title>
<style>body{{font-family:system-ui,sans-serif;background:#f6f1e7;color:#241f1a;margin:0;padding:24px}}main{{max-width:980px;margin:auto}}h1{{font-family:Georgia,serif;color:#1b2838}}table{{border-collapse:collapse;width:100%;background:#fffdf8;margin:12px 0 28px}}th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid rgba(36,31,26,.1);vertical-align:top}}th{{width:220px}}.note{{color:#5c564c}}</style></head><body><main>
<h1>Heart Song feedback page — tracking</h1><p class="note">Private. Generated {esc(now())}. <a href="/stats.csv">Download comments (CSV)</a></p>
<table>{rows}</table>
<h2>Comments</h2><table><tr><th>When</th><th>Want one?</th><th>Name</th><th>Email</th><th>Comment</th></tr>{cms or '<tr><td colspan=5>No comments yet.</td></tr>'}</table>
</main></body></html>"""

def comments_csv():
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["when", "want_one", "name", "email", "comment"])
    for c in read(COMMENTS):
        w.writerow([c.get("at", ""), c.get("want", ""), c.get("name", ""), c.get("email", ""), c.get("comment", "")])
    return buf.getvalue()

class H(SimpleHTTPRequestHandler):
    server_version = "HeartSong"
    sys_version = ""

    def __init__(self, *a, **k):
        super().__init__(*a, directory=SITE, **k)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (now(), fmt % args))

    def send_bytes(self, code, body, ctype, extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, code, obj):
        self.send_bytes(code, json.dumps(obj), "application/json")

    def stats_authorized(self):
        pw = os.environ.get("STATS_PASSWORD") or ""
        if not pw:
            return False
        h = self.headers.get("Authorization") or ""
        if not h.startswith("Basic "):
            return False
        try:
            user, _, got = base64.b64decode(h[6:]).decode("utf-8").partition(":")
        except Exception:
            return False
        return hmac.compare_digest(user, "ken") and hmac.compare_digest(got, pw)

    def deny_stats(self):
        if not os.environ.get("STATS_PASSWORD"):
            return self.send_bytes(404, "Not found", "text/plain")
        self.send_bytes(401, "Password required", "text/plain", {"WWW-Authenticate": 'Basic realm="Heart Song stats", charset="UTF-8"'})

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20000:
            return None
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return None

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/stats", "/stats/", "/api/stats", "/stats.csv"):
            if not self.stats_authorized():
                return self.deny_stats()
            if p == "/api/stats":
                return self.send_json(200, stats())
            if p == "/stats.csv":
                return self.send_bytes(200, comments_csv(), "text/csv; charset=utf-8", {"Content-Disposition": 'attachment; filename="heart-song-comments.csv"', "Cache-Control": "no-store"})
            return self.send_bytes(200, stats_page(), "text/html; charset=utf-8", {"Cache-Control": "no-store"})
        if p == "/join":
            # Count the click server-side, then send the visitor on to the 3Up Pro link.
            append(EVENTS, {"at": now(), "type": "join_click", "vid": "", "ref": (self.headers.get("Referer") or "")[:300], "href": join_url(), "via": "redirect"})
            return self.send_bytes(302, b"", "text/plain", {"Location": join_url(), "Cache-Control": "no-store"})
        if p == "/config.js":
            share = (os.environ.get("SHARE_POST_URL") or "").strip()
            js = ""
            if share.startswith("http"):
                js = "window.HS_POST_URL = " + json.dumps(share) + ";"
            return self.send_bytes(200, js, "application/javascript", {"Cache-Control": "no-store"})
        if p == "/healthz":
            return self.send_bytes(200, "ok", "text/plain")
        if p.startswith("/data") or p.startswith("/."):
            return self.send_bytes(404, "Not found", "text/plain")
        return super().do_GET()

    def do_POST(self):
        p = urlparse(self.path).path
        d = self.body_json()
        if d is None or not isinstance(d, dict):
            return self.send_json(400, {"error": "Bad request"})
        if p == "/api/event":
            t = d.get("type")
            if t not in TYPES:
                return self.send_json(400, {"error": "Unknown event"})
            if t == "join_click":
                # counted by /join on the server; ignore the browser's duplicate beacon
                return self.send_json(200, {"ok": True})
            rec = {"at": now(), "type": t, "vid": str(d.get("vid", ""))[:64], "ref": str(d.get("ref", ""))[:300]}
            for k in ("method", "song", "href"):
                if k in d:
                    rec[k] = str(d[k])[:300]
            append(EVENTS, rec)
            return self.send_json(200, {"ok": True})
        if p == "/api/comment":
            if d.get("website"):
                return self.send_json(200, {"ok": True})
            comment = str(d.get("comment", "")).strip()[:2000]
            if not comment:
                return self.send_json(400, {"error": "Please write a few words before sending."})
            want = str(d.get("want", ""))
            rec = {"at": now(), "vid": str(d.get("vid", ""))[:64], "want": want if want in ("yes", "maybe", "no") else "",
                   "name": str(d.get("name", "")).strip()[:80], "email": str(d.get("email", "")).strip()[:120], "comment": comment}
            append(COMMENTS, rec)
            return self.send_json(200, {"ok": True})
        return self.send_json(404, {"error": "Not found"})

if __name__ == "__main__":
    port = int(os.environ.get("PORT") or 10000)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
