"""Run Codi: ``python -m codi`` starts the local web UI and voice services."""

from __future__ import annotations

import argparse
import os
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="codi", description="Codi — local voice AI assistant")
    parser.add_argument("--host", default=os.environ.get("CODI_HOST", "127.0.0.1"), help="Bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("CODI_PORT", "8765")), help="Port (default 8765)")
    parser.add_argument("--reload", action="store_true", help="Auto-reload for development")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow a non-loopback bind address (not recommended). Also set CODI_ALLOWED_HOSTS.",
    )
    args = parser.parse_args(argv)

    bind_host = str(args.host).strip()
    allow_remote = args.allow_remote or os.environ.get("CODI_ALLOW_REMOTE") == "1"
    if bind_host.lower() not in ("127.0.0.1", "localhost", "::1") and not allow_remote:
        print(
            f"Refusing to bind to {bind_host}. Codi listens on 127.0.0.1 by default so other "
            "machines and websites cannot reach it. Use --allow-remote only behind a trusted proxy.",
            file=sys.stderr,
        )
        return 2

    try:
        import uvicorn
    except ImportError:
        print("Codi needs its web dependencies. Install them with:\n  pip install -r requirements.txt", file=sys.stderr)
        return 1

    print(f"Codi is starting on http://{args.host}:{args.port}")
    uvicorn.run("codi.server:app", host=args.host, port=args.port, reload=args.reload, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
