"""Create a shared environment for the socket server and UI."""

import os
from pathlib import Path
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parent


def environment_python():
    name = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return ROOT / "env" / name


def main():
    env = ROOT / "env"
    if env.exists():
        print(f"Environment already exists: {env}")
        return

    venv.create(env, with_pip=True)
    command = [str(environment_python()), "-m", "pip", "install", "-r",
               str(ROOT / "ui" / "requirements.txt")]
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError:
        print("Installation failed. Retry with:")
        print(subprocess.list2cmdline(command))
        raise


def run(script, *args):
    main()
    return subprocess.run(
        [str(environment_python()), str(ROOT / script), *args]
    ).returncode


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(run(*sys.argv[1:]))
    main()
