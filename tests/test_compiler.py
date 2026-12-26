"""不联网，用临时文件模拟 solc-select 下载中断和文件替换。"""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auditor.evaluation import solc


class CompilerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.version = "0.8.38"
        self.binary = self.root / "solc-0.8.38" / "solc-0.8.38"
        self.binary.parent.mkdir()
        self.enterContext(patch.object(solc, "ARTIFACTS_DIR", self.root))
        self.enterContext(patch.object(solc, "_verified", {}))
        self.install = self.enterContext(patch.object(solc, "_solc_select"))
        self.install.return_value.returncode = 0
        self.run = self.enterContext(patch.object(solc.subprocess, "run"))
        self.run.return_value = subprocess.CompletedProcess([], 0, "Version: 0.8.38+commit.test")

    def test_empty_file_does_not_count_as_installed(self):
        self.binary.touch()
        self.assertFalse(solc.ensure_installed(self.version))
        self.run.assert_not_called()
        self.binary.write_bytes(b"replacement")
        self.assertTrue(solc.ensure_installed(self.version))
        self.assertTrue(solc.ensure_installed(self.version))
        self.run.assert_called_once()
        self.binary.write_bytes(b"")
        self.assertFalse(solc.ensure_installed(self.version))

    def test_successful_installer_without_binary(self):
        self.assertFalse(solc.ensure_installed(self.version))
        self.install.assert_called_once_with("install", self.version)

    def test_wrong_version_or_failed_launch(self):
        self.binary.write_bytes(b"truncated")
        self.run.return_value.stdout = "Version: 0.8.380+commit.test"
        self.assertFalse(solc.ensure_installed(self.version))
        self.run.side_effect = OSError("invalid executable")
        self.assertFalse(solc.ensure_installed(self.version))
