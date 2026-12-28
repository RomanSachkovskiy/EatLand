"""Pass a synthetic loopback fixture to a trusted integration test command."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import subprocess
import sys
import threading

SIZES = (100, 1000, 5000, 10000, 50000)


def run(size, command):
    if size not in SIZES or not command:
        raise ValueError("Expected a supported size and test command")
    payload = json.dumps([dict(id=i, name=f"sample-{i}") for i in range(size)]).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/fixtures":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://localhost:{server.server_port}/fixtures"
            return subprocess.call(command, env=dict(os.environ, EATLAND_FIXTURE=url, EATLAND_ROWS=str(size)))
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    if "EATLAND_SIGNING_BUNDLE_V1" in os.environ or "MOON_SIGNING_BUNDLE_V1" in os.environ:
        sys.exit("Signing binding prohibited")
    sys.exit(run(int(sys.argv[1]), sys.argv[2:]))
