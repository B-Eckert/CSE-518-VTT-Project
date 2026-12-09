"""Start a private tabletop, setting up the project environment when necessary."""
from pathlib import Path
import os
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent

def main():
    if sys.version_info < (3, 11):
        raise SystemExit("518 VTT Prototype needs Python 3.11 or newer.")
    os.chdir(ROOT)
    try:
        from PIL import __version__
    except ImportError:
        __version__ = None
    python = Path(sys.executable)
    if __version__ != "13.0.0":
        env = ROOT / ".venv"
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.is_file():
            print("Preparing the local Python environment…", flush=True)
            venv.EnvBuilder(with_pip=True).create(env)
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.lock")], check=True)
    command = [str(python), str(ROOT / "server.py"), *sys.argv[1:]]
    if "--open" not in command:
        command.append("--open")
    raise SystemExit(subprocess.call(command))

if __name__ == "__main__":
    main()
