"""Create a shared environment for the socket server and UI."""

import os
from pathlib import Path
import subprocess
import venv


ROOT = Path(__file__).resolve().parent


def main():
    env = ROOT / "env"
    if env.exists():
        print(f"Environment already exists: {env}")
        return

    venv.create(env, with_pip=True)
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    command = [str(python), "-m", "pip", "install", "-r",
               str(ROOT / "ui" / "requirements.txt")]
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError:
        print("Installation failed. Retry with:")
        print(subprocess.list2cmdline(command))
        raise


if __name__ == "__main__":
    main()
