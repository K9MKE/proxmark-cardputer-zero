"""Cardputer-hosted phone web app.

A small stdlib HTTP server (no extra apt deps) that exposes the SAME pm3
backend the native GUI uses, plus a responsive mobile UI styled after the
Chameleon GO app. Turn it on in Settings; open the shown URL on a phone that
is on the Cardputer's WiFi/hotspot.

Everything is serialized through the one shared PM3Client (its lock), so the
phone and the on-device GUI never talk to the Proxmark at the same time.
"""
from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .. import config
from ..pm3 import commands as C
from ..pm3 import parsers as P
from ..pm3.models import TECHS, Tag

STATIC = Path(__file__).parent / "static"

# Commands that legitimately take a while on the CM0 — give them room.
_SLOW = 180.0


def lan_ip() -> str:
    """Best-effort primary LAN/hotspot IP of this device."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.0.1", 1))
        return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        s.close()


def _tech_label(tech: str) -> str:
    t = TECHS.get(tech)
    return t.label if t else (tech or "Unknown")


class _Handler(BaseHTTPRequestHandler):
    server_version = "pm5app/1.0"

    # -- plumbing ----------------------------------------------------------
    def log_message(self, *a):  # quiet; the app has its own log
        pass

    @property
    def svc(self):
        return self.server.services  # type: ignore[attr-defined]

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            return json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return {}

    # -- static ------------------------------------------------------------
    _MIME = {".html": "text/html", ".css": "text/css",
             ".js": "application/javascript", ".svg": "image/svg+xml",
             ".ico": "image/x-icon"}

    def _serve_static(self, path: str):
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        f = (STATIC / name).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            self._send(404, "not found", "text/plain")
            return
        ctype = self._MIME.get(f.suffix, "application/octet-stream")
        self._send(200, f.read_bytes(), ctype)

    # -- routing -----------------------------------------------------------
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self._api_get(path)
        self._serve_static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            return self._send(404, "not found", "text/plain")
        try:
            self._api_post(path, self._body())
        except Exception as e:  # noqa: BLE001 — never 500 the phone silently
            config.log(f"WEB error {path}: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    # -- GET API -----------------------------------------------------------
    def _api_get(self, path):
        if path == "/api/status":
            # Only run a real `hw status` round-trip when explicitly asked
            # (?full=1, used by the Device tab on load). The periodic poller
            # uses the light form so it doesn't hammer the slow BLE link.
            full = "full=1" in (urlparse(self.path).query or "")
            return self._status(full=full)
        if path == "/api/features":
            return self._json(C.FEATURE_MAP)
        if path == "/api/library":
            return self._json({"tags": [self._tag_view(t) for t in self.svc.db.tags]})
        if path == "/api/library/export":
            payload = {"version": 1, "tags": [t.to_dict() for t in self.svc.db.tags]}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Disposition",
                             'attachment; filename="pm5-library.json"')
            self.end_headers()
            self.wfile.write(json.dumps(payload, indent=2).encode())
            return
        self._json({"ok": False, "error": "unknown endpoint"}, 404)

    def _status(self, full: bool = False):
        c = self.svc.client
        info = {}
        if full and c.connected:
            r = c.run("hw status", timeout=20)
            info = {"ok": r.ok, "raw": P.strip_ansi(r.raw)[-1500:]}
        self._json({
            "version": getattr(self.svc, "version", "?"),
            "connected": c.connected,
            "backend": c.backend_name,
            "label": getattr(c.spec, "label", "—"),
            "library_count": len(self.svc.db),
            "web_port": self.svc.settings["web_port"],
            "battery": getattr(c, "last_battery", {}) or {},
            "device": info,
        })

    # -- POST API ----------------------------------------------------------
    def _api_post(self, path, body):
        c = self.svc.client

        if path == "/api/connect":
            return self._json(self._result(c.connect()))

        if path == "/api/read":
            return self._read(body.get("band", "both"))

        if path == "/api/clone":
            return self._clone(body)

        if path == "/api/emulate":
            tag = self.svc.db.get(body.get("id", ""))
            if not tag:
                return self._json({"ok": False, "error": "no such saved card"}, 404)
            cmd = C.emulate_command(tag)
            if not cmd:
                return self._json({"ok": False, "error": "this type can't be emulated"})
            return self._json(self._result(c.run(cmd, timeout=_SLOW)))

        if path == "/api/library/save":
            return self._save(body)
        if path == "/api/library/delete":
            ok = self.svc.db.remove(body.get("id", ""))
            return self._json({"ok": ok})
        if path == "/api/library/rename":
            t = self.svc.db.get(body.get("id", ""))
            if not t:
                return self._json({"ok": False, "error": "no such card"}, 404)
            t.name = body.get("name", t.name)[:40]
            self.svc.db.update(t)
            return self._json({"ok": True})
        if path == "/api/library/favorite":
            self.svc.db.toggle_favorite(body.get("id", ""))
            return self._json({"ok": True})
        if path == "/api/library/import":
            tags = body.get("tags", [])
            added = 0
            for d in tags:
                try:
                    self.svc.db.add(Tag.from_dict(d))
                    added += 1
                except Exception:  # noqa: BLE001
                    pass
            return self._json({"ok": True, "added": added})

        # --- Write / magic-card tools ---
        if path == "/api/setuid":
            cmd = C.set_uid_command(body.get("uid", ""), body.get("kind", "classic"),
                                    body.get("sak", ""), body.get("atqa", ""))
            if not cmd:
                return self._json({"ok": False, "error": "need a UID"})
            return self._json(self._result(c.run(cmd, timeout=_SLOW)))
        if path == "/api/magic-check":
            return self._json(self._result(c.run(C.magic_check_command(), timeout=30)))
        if path == "/api/gen4":
            return self._json(self._result(c.run(C.gen4_config_command(), timeout=30)))
        if path == "/api/uscuid":
            return self._json(self._result(c.run(C.uscuid_config_command(), timeout=30)))
        if path == "/api/ndef-read":
            return self._json(self._result(c.run(C.ndef_read_command(), timeout=30)))
        if path == "/api/ndef-write":
            cmd = C.ndef_write_url_command(body.get("url", ""))
            if not cmd:
                return self._json({"ok": False, "error": "need a URL"})
            return self._json(self._result(c.run(cmd, timeout=_SLOW)))

        # --- Tools / key recovery ---
        if path == "/api/autopwn":
            r = c.run(C.autopwn_command(body.get("size", "1k")), timeout=_SLOW)
            out = self._result(r)
            out["keys"] = P.parse_mf_keys(r.raw)
            return self._json(out)
        if path == "/api/mfkey32":
            return self._json(self._result(c.run(C.mfkey32_command(), timeout=_SLOW)))
        if path == "/api/hardnested":
            return self._json(self._result(c.run(C.hardnested_command(), timeout=_SLOW)))
        if path == "/api/keydict":
            return self._json(self._result(c.run(
                C.key_dictionary_command(body.get("size", "1k")), timeout=_SLOW)))
        if path == "/api/lf-toolbox":
            cmd = C.lf_toolbox_command(body.get("action", "scan"))
            if not cmd:
                return self._json({"ok": False, "error": "unknown LF action"})
            return self._json(self._result(c.run(cmd, timeout=_SLOW)))
        if path == "/api/trace":
            return self._json(self._result(c.run("trace list -t 14a", timeout=30)))

        # --- raw console ---
        if path == "/api/console":
            cmd = (body.get("cmd") or "").strip()
            if not cmd:
                return self._json({"ok": False, "error": "empty command"})
            return self._json(self._result(c.run(cmd, timeout=_SLOW)))

        self._json({"ok": False, "error": "unknown endpoint"}, 404)

    # -- actions -----------------------------------------------------------
    def _read(self, band):
        c = self.svc.client
        band = band.lower()
        found = {}
        raws = []
        order = {"hf": ["hf"], "lf": ["lf"]}.get(band, ["hf", "lf"])
        for b in order:
            cmd = C.HF_SEARCH if b == "hf" else C.LF_SEARCH
            r = c.run(cmd, timeout=_SLOW)
            raws.append(P.strip_ansi(r.raw))
            parsed = (P.parse_hf_search if b == "hf" else P.parse_lf_search)(r.raw)
            if parsed.get("tech") or parsed.get("uid"):
                found = parsed
                found["band"] = b.upper()
                break
        tech = found.get("tech", "")
        view = None
        if found:
            self.server.last_read = found  # type: ignore[attr-defined]
            fields = {k: v for k, v in found.items()
                      if k not in ("tech", "uid", "band")}
            view = {"tech": tech, "label": _tech_label(tech),
                    "uid": found.get("uid", ""), "band": found.get("band", ""),
                    "fields": fields,
                    "cloneable": bool(TECHS.get(tech) and TECHS[tech].cloneable)}
        self._json({"ok": bool(found), "tag": view, "raw": "\n".join(raws)[-4000:]})

    def _save(self, body):
        last = getattr(self.server, "last_read", None)  # type: ignore[attr-defined]
        src = body.get("tag") or last
        if not src:
            return self._json({"ok": False, "error": "nothing read yet"})
        tech = src.get("tech") or "14a"
        name = (body.get("name") or f"{_tech_label(tech)} {src.get('uid','')}").strip()[:40]
        data = src.get("fields") or {k: v for k, v in src.items()
                                     if k not in ("tech", "uid", "band", "label")}
        tag = Tag(name=name, tech=tech, uid=src.get("uid", ""), data=data)
        self.svc.db.add(tag)
        self._json({"ok": True, "tag": self._tag_view(tag)})

    def _clone(self, body):
        tag = self.svc.db.get(body.get("id", ""))
        if not tag:
            return self._json({"ok": False, "error": "no such saved card"}, 404)
        cmd = C.clone_command(tag)
        if not cmd:
            return self._json({"ok": False,
                               "error": f"{tag.tech_label} can't be cloned "
                                        "(no dump, or not a cloneable type)"})
        self._json(self._result(self.svc.client.run(cmd, timeout=_SLOW)))

    # -- shaping -----------------------------------------------------------
    def _tag_view(self, t: Tag):
        return {"id": t.id, "name": t.name, "tech": t.tech,
                "label": t.tech_label, "band": t.band.value, "uid": t.uid,
                "favorite": t.favorite, "created": t.created,
                "keys": len(t.data.get("keys", []) or []),
                "cloneable": bool(TECHS.get(t.tech) and TECHS[t.tech].cloneable)}

    def _result(self, r):
        return {"ok": r.ok, "error": r.error,
                "raw": P.strip_ansi(r.raw)[-4000:], "cmd": r.command,
                "duration": round(r.duration, 1)}


class WebServer:
    def __init__(self, services, port: int = 8080):
        self.services = services
        self.port = port
        self._httpd = None
        self._thread = None

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def start(self) -> bool:
        if self._httpd:
            return True
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", self.port), _Handler)
        except OSError as e:
            config.log(f"WEB start-fail :{self.port}: {e}")
            return False
        httpd.services = self.services       # shared backend
        httpd.last_read = None
        httpd.daemon_threads = True
        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever,
                                        name="pm5web", daemon=True)
        self._thread.start()
        config.log(f"WEB started {self.url()}")
        return True

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
            config.log("WEB stopped")

    def url(self) -> str:
        return f"http://{lan_ip()}:{self.port}"
