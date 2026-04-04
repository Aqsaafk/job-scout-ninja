"""
Minimal HTTP health-check server for Render (and similar platforms).

Render's free tier kills any web service that doesn't bind to $PORT within
90 seconds. This module starts a tiny stdlib HTTP server in a daemon thread
so Render sees a live web service.

UptimeRobot then pings GET /health every 5 minutes, preventing the free
tier from sleeping due to inactivity.

No extra dependencies — uses only Python stdlib.
"""

import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, *args):
        # Suppress per-request access logs to keep stdout clean
        pass


def start_health_server() -> None:
    """
    Start the health-check server in a background daemon thread.
    Call this before starting the Telegram bot's event loop.
    Binds to $PORT (Render injects this) or 8080 locally.
    """
    port   = int(os.getenv("PORT", "8080"))
    server = HTTPServer(("0.0.0.0", port), _HealthHandler)

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    print(f"[health] Server listening on port {port} → use https://<your-app>.onrender.com/health for UptimeRobot")
