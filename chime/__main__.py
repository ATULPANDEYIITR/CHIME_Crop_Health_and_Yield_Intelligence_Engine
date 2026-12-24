"""Run CHIME locally; use Waitress for container/production deployments."""
from __future__ import annotations

import os
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

from chime.app import application


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    host = os.environ.get("CHIME_HOST", "127.0.0.1")
    port = int(os.environ.get("CHIME_PORT", "8080"))
    print(f"CHIME is available at http://{host}:{port}")
    try:
        from waitress import serve
    except ImportError:
        print("Waitress is not installed; using the threaded development server.")
        print("Install requirements.txt to use Waitress.")
        with make_server(host, port, application, server_class=ThreadedWSGIServer) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nCHIME server stopped.")
    else:
        print("Serving with Waitress (8 worker threads).")
        serve(application, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
