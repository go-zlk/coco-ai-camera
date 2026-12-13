#!/usr/bin/env python3
"""Serve the LAN control panel and supervise the existing C++ applications."""
import argparse
import getpass
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "/": ("control/index.html", "text/html; charset=utf-8"),
    "/control.css": ("control/control.css", "text/css; charset=utf-8"),
    "/control.js": ("control/control.js", "text/javascript; charset=utf-8"),
}
DASHBOARD_ROUTES = {
    "/", "/app.js", "/state-view.js", "/styles.css",
    "/health", "/v1/context/current", "/v1/timeline", "/v1/events", "/v1/pet/thumbnail",
}


class Service:
    def __init__(self, name, binary, files, port, arguments, data_dir):
        self.binary = binary
        self.files = files
        self.port = port
        self.arguments = [str(binary), *arguments, "--port", str(port)]
        self.log_path = data_dir / f"control-{name}.log"
        self.process = None
        self.stopping = False
        self.lock = threading.Lock()

    def missing(self):
        return [str(path) for path in self.files if not path.is_file()] + (
            [] if self.binary.is_file() and os.access(self.binary, os.X_OK)
            else [str(self.binary)]
        )

    def running(self):
        return self.process is not None and self.process.poll() is None

    def request(self, path):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            connection.close()

    def health(self):
        try:
            status, _, body = self.request("/health")
            if status == 200:
                result = json.loads(body)
                if isinstance(result, dict) and result.get("mode") in ("live", "replay"):
                    return result.get("health", "starting")
        except (OSError, ValueError, http.client.HTTPException):
            pass
        return None

    def snapshot(self):
        health = self.health()
        with self.lock:
            running = self.running()
            code = self.process.returncode if self.process else None
            if self.stopping:
                state = "stopping"
            elif running:
                state = "running" if health else "starting"
            elif health:
                state = "external"
            elif code:
                state = "failed"
            else:
                state = "stopped"
            return {"state": state, "health": health, "missing": self.missing(),
                    "exit_code": code, "log": str(self.log_path)}

    def start(self):
        with self.lock:
            if self.stopping:
                return "服务正在停止。"
            if self.running():
                return None
            if self.health():
                return "服务已经由其他方式启动，请从原启动方式管理。"
            if self.missing():
                return "缺少运行文件，请先按页面提示准备。"
            try:
                with self.log_path.open("ab") as log:
                    self.process = subprocess.Popen(
                        self.arguments, cwd=ROOT, stdin=subprocess.DEVNULL,
                        stdout=log, stderr=subprocess.STDOUT,
                    )
            except OSError:
                return "启动失败，请检查程序和日志目录权限。"
        return None

    def stop(self):
        with self.lock:
            if self.stopping or not self.running():
                return
            process = self.process
            self.stopping = True
        try:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        finally:
            with self.lock:
                self.process = None
                self.stopping = False


def handler_for(services, password):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, data):
            self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def authorized(self):
            supplied = self.headers.get("X-Control-Key", "").encode("utf-8")
            return hmac.compare_digest(supplied, password) and self.headers.get(
                "Sec-Fetch-Site") in (None, "same-origin")

        def proxy(self, service, target):
            try:
                status, content_type, body = service.request(target)
            except (OSError, http.client.HTTPException):
                self.send_json(503, {"error": "实时服务未就绪。"})
            else:
                self.reply(status, body, content_type or "application/octet-stream")

        def do_GET(self):
            if self.path == "/control/live/preview":
                if not self.authorized():
                    self.send_json(403, {"error": "控制口令不正确。"})
                    return
                self.proxy(services["live"], "/v1/camera/preview")
                return
            if self.path in ASSETS:
                file, content_type = ASSETS[self.path]
                self.reply(200, (ROOT / "web" / file).read_bytes(), content_type)
                return
            if self.path == "/control/status":
                self.send_json(200, {name: service.snapshot() for name, service in services.items()})
                return
            view = re.fullmatch(r"/view/(live|replay)(/.*)?", self.path)
            if view:
                name, target = view.groups()
                if target is None:
                    self.send_response(302)
                    self.send_header("Location", f"/view/{name}/")
                    self.end_headers()
                    return
                if target.split("?", 1)[0] in DASHBOARD_ROUTES:
                    self.proxy(services[name], target)
                    return
            self.send_json(404, {"error": "页面不存在。"})

        def do_POST(self):
            match = re.fullmatch(r"/control/(live|replay)/(start|stop)", self.path)
            if not match:
                self.send_json(404, {"error": "操作不存在。"})
                return
            # A cross-origin form cannot supply this header; CORS is not enabled.
            if not self.authorized():
                self.send_json(403, {"error": "控制口令不正确。"})
                return
            name, action = match.groups()
            service = services[name]
            if action == "start":
                error = service.start()
                if error:
                    self.send_json(409, {"error": error})
                    return
            else:
                service.stop()
            self.send_json(200, service.snapshot())

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", default=8092, type=int)
    parser.add_argument("--model", type=Path, default=ROOT / "yolov8n_raw.engine")
    parser.add_argument("--backend", choices=("tensorrt", "onnx"), default="tensorrt")
    parser.add_argument("--source", default="csi")
    parser.add_argument("--gallery", type=Path)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--live-binary", type=Path, default=ROOT / "build/coco-context")
    parser.add_argument("--replay-binary", type=Path, default=None)
    parser.add_argument("--live-port", type=int, default=8090)
    parser.add_argument("--replay-port", type=int, default=8091)
    args = parser.parse_args()
    ports = {args.port, args.live_port, args.replay_port}
    if len(ports) != 3 or any(not 1 <= port <= 65535 for port in ports):
        parser.error("三个端口必须不同，且都在 1 到 65535 之间。")

    password = os.environ.get("COCO_CONTROL_KEY") or getpass.getpass("设置控制口令（至少 8 字符）：")
    if len(password) < 8 or not password.isascii() or not password.isprintable():
        parser.error("口令至少 8 字符，且只使用可打印 ASCII 字符。")
    # Keep the control key out of the detector's process environment.
    os.environ.pop("COCO_CONTROL_KEY", None)
    data_dir = args.data_dir.resolve()
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    replay_binary = args.replay_binary
    if replay_binary is None:
        replay_binary = ROOT / "build/coco-poc"
        if not replay_binary.is_file():
            replay_binary = ROOT / "build/local/coco-poc"

    model = args.model.resolve()
    gallery = args.gallery.resolve() if args.gallery else None
    common = ["--web-root", str(ROOT / "web")]
    live = ["--source", args.source, "--backend", args.backend, "--model", str(model),
            "--db", str(data_dir / "context.db")]
    if gallery:
        live += ["--pet-gallery", str(gallery)]
    fixture = ROOT / "tests/fixtures/pet_poc.csv"
    services = {
        "live": Service("live", args.live_binary.resolve(), [model] + ([gallery] if gallery else []),
                        args.live_port, [*live, *common], data_dir),
        "replay": Service("replay", replay_binary.resolve(), [fixture], args.replay_port,
                          ["--input", str(fixture), "--db", str(data_dir / "poc_replay.db"),
                           *common], data_dir),
    }
    with ThreadingHTTPServer((args.bind, args.port), handler_for(services, password.encode())) as server:
        print(f"控制台已启动：HTTP {args.bind}:{args.port}", flush=True)

        def stop_on_signal(_signum, _frame):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, stop_on_signal)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            for service in services.values():
                service.stop()


if __name__ == "__main__":
    main()
