import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "quick_install", ROOT / "quick_install.py"
)
quick_install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quick_install)


class QuickInstallTests(unittest.TestCase):
    def test_creates_environment_and_installs_requirements(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(quick_install, "ROOT", root),
                patch.object(quick_install.venv, "create") as create,
                patch.object(quick_install.subprocess, "run") as run,
            ):
                quick_install.main()

            env = root / "env"
            python = env / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            create.assert_called_once_with(env, with_pip=True)
            run.assert_called_once_with(
                [str(python), "-m", "pip", "install", "-r",
                 str(root / "ui" / "requirements.txt")],
                check=True,
            )

    def test_existing_environment_is_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "env").mkdir()
            with (
                patch.object(quick_install, "ROOT", root),
                patch.object(quick_install.venv, "create") as create,
                patch.object(quick_install.subprocess, "run") as run,
            ):
                quick_install.main()

            create.assert_not_called()
            run.assert_not_called()

    def test_install_failure_is_not_silenced(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(quick_install, "ROOT", Path(directory)),
                patch.object(quick_install.venv, "create"),
                patch.object(
                    quick_install.subprocess, "run",
                    side_effect=subprocess.CalledProcessError(1, "pip"),
                ),
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    quick_install.main()
