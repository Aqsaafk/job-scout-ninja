"""
Minimal HTTP health-check server for Render (and similar platforms).

Render's free tier kills any web service that doesn't bind to $PORT within
90 seconds. This module starts a tiny HTTP server in a background daemon
thread so Render sees a live web service.

UptimeRobot pings GET /health every 5 minutes to prevent the free tier
from sleeping due to inactivity.

Uses ThreadingHTTPServer so each ping is handled in its own thread —
the health endpoint stays responsive even when the asyncio event loop is
busy with a Mistral API call or MongoDB query.

No extra dependencies — uses only Python stdlib.
"""

import os
import threading
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingMixIn, TCPServer


class _ThreadingHTTPServer(ThreadingMixIn, TCPServer):
    """HTTP server that handles each request in a separate thread."""
    allow_reuse_address = True
    daemon_threads = True


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, *args):
        pass


def start_health_server() -> None:
    """
    Start the health-check server in a background daemon thread.
    Call this before starting the Telegram bot's event loop.
    Binds to $PORT (Render injects this) or 8080 locally.
    """
    port   = int(os.getenv("PORT", "8080"))
    server = _ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    print(f"[health] Server listening on port {port}")
