"""Open the studio window in the browser. Run through studio.bat."""
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import window
from studio.media import need_ffmpeg

if __name__ == "__main__":
    need_ffmpeg()
    server, address = window.serve()
    print(f"Explainer Studio is open at {address}\nKeep this black window open while you work. Close it to stop the studio.")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.jobs.stop()
