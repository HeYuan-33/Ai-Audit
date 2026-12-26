"""错误展示回归测试。使用模拟诊断，不依赖编译器和模型服务。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from auditor.api import _run_audit, _storage_status
from auditor.pipeline import AuditReport
from auditor.engine import ScanResult
from auditor.pipeline import _failure_note


class FailureNotes(unittest.TestCase):
    def test_import_diagnostic_omits_paths_and_source(self):
        error = ('Error: Source "C:/private/lib/Missing.sol" not found\n'
                 ' --> Empty.sol:4:1:\n4 | import "private details";')
        self.assertEqual(_failure_note(error, "Empty.sol"),
                         "第 4 行，第 1 列 · 编译器未能读取导入文件 Missing.sol。")
        self.assertNotIn("第 4 行", _failure_note(error, "Another.sol"))

    def test_unknown_error_never_echoes_raw_text(self):
        self.assertIn("尚未确定", _failure_note("private details", "Empty.sol"))
        self.assertNotIn("private", _failure_note("private details", "Empty.sol"))

    @patch("auditor.api.shutil.which", return_value="available")
    @patch("auditor.api.ensure_installed", return_value=True)
    @patch("auditor.pipeline.AuditEngine.default")
    def test_every_failure_is_reported(self, engine, _installed, _tool):
        engine.return_value.scan.return_value = ScanResult(
            "Empty.sol", findings=[], errors={"slither": "Error: Expected identifier"}
        )
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i in range(4):
                path = Path(tmp) / f"Empty{i}.sol"
                path.write_text("contract Empty {}", encoding="utf-8")
                paths.append((path.name, path))
            with self.assertRaises(HTTPException) as caught:
                _run_audit("empty.zip", paths, False)
            self.assertEqual(caught.exception.status_code, 422)
            self.assertIn("0/4", caught.exception.detail)
            self.assertIn("Empty3.sol", caught.exception.detail)
            self.assertEqual(caught.exception.detail.count("语法"), 4)
            self.assertEqual(len(caught.exception.files), 4)
            self.assertIn("语法", caught.exception.files[0]["reason"])

    @patch("auditor.api.shutil.disk_usage")
    def test_storage_levels(self, usage):
        for free, expected in [(0, "full"), (2048, "low"), (512 * 1024 * 1024, "ok")]:
            usage.return_value.free = free
            self.assertEqual(_storage_status(Path.home), expected)
        usage.side_effect = OSError()
        self.assertEqual(_storage_status(Path.home), "unknown")

    @patch("auditor.api.audit")
    @patch("auditor.api.ensure_installed", side_effect=[True, False])
    def test_partial_report(self, _installed, audit):
        audit.return_value = AuditReport("Empty.sol", [], tools_run=["slither"])
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name in ("Empty.sol", "Other.sol"):
                path = Path(tmp) / name
                path.write_text("contract Empty {}", encoding="utf-8")
                paths.append((name, path))
            result = _run_audit("empty.zip", paths, False)
            self.assertEqual(result.status, "partial")
            self.assertEqual(result.files[1]["reason"], "编译器准备失败。")
            self.assertIn("50.0%", result.report_markdown)
            self.assertIn("无法给出整体结论", result.report_markdown)
