import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend import run_nova


class LauncherTest(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_saved_credentials_and_shell_precedence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(
                "OS_AUTH_URL=http://example.test/identity/v3\n"
                "OS_APPLICATION_CREDENTIAL_ID=stored\n"
                "OS_APPLICATION_CREDENTIAL_SECRET='test${literal}'\n"
                "IGNORED_KEY=ignored\n", encoding="utf-8-sig"
            )
            os.environ["OS_APPLICATION_CREDENTIAL_ID"] = "shell"
            with patch.object(run_nova, "ENV_FILE", path), patch.object(
                run_nova.uvicorn, "run"
            ) as start, patch("builtins.input") as prompt, patch.object(
                run_nova, "getpass"
            ) as secret:
                run_nova.main()
                start.assert_called_once()
                prompt.assert_not_called()
                secret.assert_not_called()
                self.assertEqual(os.environ["OS_APPLICATION_CREDENTIAL_ID"], "shell")
                self.assertEqual(os.environ["OS_APPLICATION_CREDENTIAL_SECRET"], "test${literal}")
                self.assertNotIn("IGNORED_KEY", os.environ)
