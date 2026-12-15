"""Web server of the first run wizard."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import core
import plan

HERE = os.path.dirname(os.path.abspath(__file__))
state = {"status": "idle", "step": 0, "error": ""}
lock = threading.Lock()
finished = threading.Event()


def set_step(number):
    state["step"] = number
    if number < len(core.STEPS):
        core.log("== " + core.STEPS[number])


def install(settings):
    try:
        core.initialize(settings, set_step)
        state["status"] = "done"
        finished.set()
    except Exception as error:  # shown on the page; the user can retry
        core.log("ERROR: %s" % error)
        state.update(status="error", error=str(error))


def start(settings):
    state.update(status="running", step=0, error="")
    threading.Thread(target=install, args=(settings,), daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, content_type="application/json"):
        if not isinstance(body, (bytes, str)):
            body = json.dumps(body)
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/web", "/web/login", "/odoo"):
            with open(os.path.join(HERE, "wizard.html"), "rb") as f:
                self.reply(200, f.read(), "text/html")
        elif path == "/web/health":
            self.reply(200, {"status": "setup"})
        elif path == "/api/detect":
            detected = plan.detect()
            memory = plan.suggest_memory(detected["ram_mb"])
            self.reply(200, {
                "detected": detected,
                "memory_mb": memory,
                "backup_keep_days": plan.suggest_backup_days(detected["disk_free_gb"]),
                "languages": core.LANGUAGES,
                "packs": core.PACKS,
                "steps": core.STEPS,
            })
        elif path == "/api/status":
            self.reply(200, dict(state, log=list(core.LOG)[-15:]))
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        # requiring JSON blocks cross-site form submissions
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(415, {"error": "JSON expected"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 65536:
                raise ValueError("Request too large.")
            data = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/plan":
                detected = plan.detect()
                memory = int(data["memory_mb"])
                result = plan.compute(memory, detected["cpus"])
                result["warnings"] = plan.warnings(detected, memory)
                return self.reply(200, result)
            if self.path == "/api/launch":
                with lock:
                    if state["status"] in ("running", "done"):
                        return self.reply(409, {"error": "The installation is already running."})
                    settings, password = core.validate(data)
                    previous = core.load_settings()
                    if previous and previous["db_name"] != settings["db_name"]:
                        core.log("Note: a previous database named %s still exists" % previous["db_name"])
                    core.save_new(settings, password)
                    start(settings)
                return self.reply(200, {"master_password": settings["master_password"]})
            self.reply(404, {"error": "not found"})
        except (ValueError, KeyError, TypeError) as error:
            self.reply(400, {"error": str(error)})


def run(resume=None):
    """Block until the installation finishes."""
    server = ThreadingHTTPServer(("0.0.0.0", 8069), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    core.log("Setup wizard ready: open http://localhost:8069")
    if resume and os.path.exists(core.PENDING):
        start(resume)
    finished.wait()
    time.sleep(4)  # give the page time to read the final state
    server.shutdown()
    server.server_close()
