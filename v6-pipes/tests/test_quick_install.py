import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import call, patch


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
                ) as process,
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    quick_install.run("app.py")
                self.assertEqual(process.call_count, 1)

    def test_launch_installs_first_and_forwards_arguments_and_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(quick_install, "ROOT", root),
                patch.object(quick_install.venv, "create") as create,
                patch.object(quick_install.subprocess, "run") as process,
            ):
                process.return_value.returncode = 7
                result = quick_install.run("app.py", "--port", "9092")

            python = root / "env" / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            create.assert_called_once_with(root / "env", with_pip=True)
            self.assertEqual(process.call_args_list, [
                call(
                    [str(python), "-m", "pip", "install", "-r",
                     str(root / "ui" / "requirements.txt")],
                    check=True,
                ),
                call([str(python), str(root / "app.py"), "--port", "9092"]),
            ])
            self.assertEqual(result, 7)

    def test_launch_reuses_existing_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "env").mkdir()
            with (
                patch.object(quick_install, "ROOT", root),
                patch.object(quick_install.venv, "create") as create,
                patch.object(quick_install.subprocess, "run") as process,
            ):
                process.return_value.returncode = 0
                self.assertEqual(quick_install.run("ui/app.py"), 0)

            create.assert_not_called()
            python = root / "env" / (
                "Scripts/python.exe" if os.name == "nt" else "bin/python"
            )
            process.assert_called_once_with([
                str(python), str(root / "ui" / "app.py"),
            ])

    def test_command_line_installs_then_runs_with_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy(ROOT / "quick_install.py", root)
            (root / "ui").mkdir()
            (root / "ui" / "requirements.txt").write_text("")
            (root / "app.py").write_text(
                "import sys\n"
                "print('LAUNCHED', sys.prefix, sys.argv[1:])\n"
                "raise SystemExit(7)\n"
            )
            command = [
                sys.executable, str(root / "quick_install.py"),
                "app.py", "--port", "9092",
            ]
            for attempt in range(2):
                result = subprocess.run(
                    command, cwd=directory, text=True, capture_output=True,
                )
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertIn("LAUNCHED", result.stdout)
                self.assertIn(str(root / "env"), result.stdout)
                self.assertIn("'--port', '9092'", result.stdout)
                if attempt:
                    self.assertIn("Environment already exists", result.stdout)
