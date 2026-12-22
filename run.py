#!/usr/bin/env python3
"""Start CyberGuardX and open it in the browser."""
import argparse
import sys
import threading
import webbrowser
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("CyberGuardX needs Python 3.10 or newer.")

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CyberGuardX on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        import uvicorn
    except ImportError:
        sys.exit("Dependencies are missing. Run: python -m pip install -r backend/requirements.txt")
    url = f"http://127.0.0.1:{args.port}"
    print(f"CyberGuardX is starting at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        timer = threading.Timer(1.5, webbrowser.open, [url])
        timer.daemon = True
        timer.start()
    # Loopback only: the app has no user accounts and must not be exposed to a network.
    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
