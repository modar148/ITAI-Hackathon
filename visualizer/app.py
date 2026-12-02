"""Serve the local React dashboard and its small benchmark API."""

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from urllib.parse import unquote, urlsplit

from visualizer.runs import FIXTURES, catalog, lookup, simulate_request

DIST = Path(__file__).with_name("dist")


class DashboardHandler(BaseHTTPRequestHandler):
    def send_data(self, status: int, data: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def json_response(self, value: dict, status: int = HTTPStatus.OK) -> None:
        self.send_data(status, json.dumps(value, allow_nan=False).encode(), "application/json")

    def do_GET(self) -> None:
        path = unquote(urlsplit(self.path).path)
        if path == "/api/catalog":
            self.json_response({"cases": [{"id": row["id"], "difficulty": row["difficulty"]}
                                         for row in catalog().values()], "fixtures": FIXTURES})
        elif path.startswith("/api/cases/"):
            try:
                self.json_response(lookup(path.removeprefix("/api/cases/")))
            except ValueError as exc:
                self.json_response({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        else:
            asset = (DIST / (path.lstrip("/") or "index.html")).resolve()
            if asset.is_relative_to(DIST.resolve()) and asset.is_file():
                self.send_data(HTTPStatus.OK, asset.read_bytes(),
                               guess_type(asset.name)[0] or "application/octet-stream")
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if self.path != "/api/run":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.headers.get_content_type() != "application/json":
            self.json_response({"error": "Expected JSON."}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1_000_000:
                raise ValueError("Invalid request size.")
            result = simulate_request(json.loads(self.rfile.read(length)))
        except NotImplementedError as exc:
            self.json_response({"error": f"Integrated solver unavailable ({exc}).",
                                "code": "solver_unavailable"}, HTTPStatus.SERVICE_UNAVAILABLE)
        except (ValueError, KeyError, TypeError) as exc:
            self.json_response({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        else:
            self.json_response(result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8515)
    args = parser.parse_args()
    if not (DIST / "index.html").is_file():
        parser.exit(1, "Build the dashboard first: npm --prefix visualizer ci && "
                       "npm --prefix visualizer run build\n")
    with ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler) as server:
        print(f"Fleet replay: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
