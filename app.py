"""Local, single-operator HTTP interface. Run python app.py --open."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import webbrowser

import lens
from skills import load_skills

STATIC = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
}


class Handler(BaseHTTPRequestHandler):
    def reply(self, payload, code=200, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        hosts = {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
        return (self.headers.get("Host") in hosts and
                self.headers.get("Origin") in {None, "http://" + self.headers.get("Host", "")})

    def do_GET(self):
        if not self.allowed():
            return self.reply({"error": "Use the local app address."}, 403)
        if self.path in STATIC:
            name, mime = STATIC[self.path]
            return self.reply((lens.ROOT / "static" / name).read_bytes(), mime=mime)
        if self.path == "/api/status":
            skills = [{k: v for k, v in s.items() if k != "instructions"}
                      for s in load_skills().values()]
            return self.reply(dict(self.server.index, model="extractive",
                                   models=lens.local_models(), skills=skills))
        if self.path == "/api/history":
            with closing(lens.connect(self.server.db)) as db:
                return self.reply({"items": lens.history(db)})
        self.reply({"error": "Not found."}, 404)

    def do_POST(self):
        if not self.allowed():
            return self.reply({"error": "Use the local app address."}, 403)
        if self.headers.get_content_type() != "application/json":
            return self.reply({"error": "Expected JSON."}, 415)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                raise ValueError("Request body size is invalid.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Expected an object.")
            with closing(lens.connect(self.server.db)) as db:
                if self.path == "/api/ask":
                    result = lens.ask(db, data.get("question"), data.get("model", ""),
                                      data.get("skill", "triage"))
                elif self.path == "/api/generate":
                    result = lens.generate(db, data.get("id"))
                elif self.path == "/api/review":
                    result = lens.review(db, data.get("id"), data.get("decision"), data.get("answer"))
                else:
                    return self.reply({"error": "Not found."}, 404)
            self.reply(result)
        except ValueError as error:
            self.reply({"error": str(error)}, 400)


def make_server(port, db):
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    index = lens.initialize(db)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db = db
    server.index = index
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=lens.ROOT / ".local" / "lens.sqlite")
    parser.add_argument("--open", action="store_true", help="Open your default browser")
    args = parser.parse_args()
    with make_server(args.port, args.db) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print("Runbook Lens:", url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
