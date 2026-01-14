from __future__ import annotations

import csv
import json
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"


class CsvRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/files":
            self._handle_list_files()
            return
        if parsed.path == "/api/file":
            self._handle_get_file(parse_qs(parsed.query))
            return
        if parsed.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/file":
            self._handle_save_file(parse_qs(parsed.query))
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def _handle_list_files(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        files = sorted([path.name for path in DATA_DIR.glob("*.csv")])
        self._send_json({"files": files})

    def _handle_get_file(self, query: dict[str, list[str]]):
        name = self._safe_name(query.get("name", [""])[0])
        if not name:
            self.send_error(HTTPStatus.BAD_REQUEST, "Missing name")
            return
        file_path = DATA_DIR / name
        if not file_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        with file_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            rows = list(reader)
        headers = rows[0] if rows else []
        data_rows = rows[1:] if len(rows) > 1 else []
        self._send_json({"name": name, "headers": headers, "rows": data_rows})

    def _handle_save_file(self, query: dict[str, list[str]]):
        name = self._safe_name(query.get("name", [""])[0])
        if not name:
            self.send_error(HTTPStatus.BAD_REQUEST, "Missing name")
            return
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self.send_error(HTTPStatus.BAD_REQUEST, "Missing body")
            return
        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid JSON")
            return
        headers = payload.get("headers", [])
        rows = payload.get("rows", [])
        if not isinstance(headers, list) or not isinstance(rows, list):
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid data")
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        file_path = DATA_DIR / name
        with file_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
        self._send_json({"status": "saved", "name": name})

    def _send_json(self, payload: dict):
        response = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def _safe_name(self, name: str) -> str:
        if not name:
            return ""
        name = os.path.basename(name)
        if not name.endswith(".csv"):
            return ""
        return name


def run(host: str = "0.0.0.0", port: int = 8000) -> None:
    with TCPServer((host, port), CsvRequestHandler) as server:
        print(f"Serving CSV editor on http://{host}:{port}")
        server.serve_forever()


if __name__ == "__main__":
    run()
