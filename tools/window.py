"""Open the studio window. Run through studio.bat."""
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import window
from studio.media import need_ffmpeg


def show(address):
    """Open the studio in a window of its own, without tabs or an address bar. Edge comes with Windows, and Chrome can do it too."""
    places = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for inside in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        program = next((p for p in (Path(place) / inside for place in places if place) if p.exists()), None) or shutil.which(Path(inside.replace("\\", "/")).name)
        if program:
            try:
                subprocess.Popen([str(program), f"--app={address}", "--window-size=1320,860"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                pass
    webbrowser.open(address)


if __name__ == "__main__":
    need_ffmpeg()
    server, address = window.serve()
    print(f"Explainer Studio is open at {address}\nKeep this black window open while you work. Close it to stop the studio.")
    show(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.jobs.stop()
