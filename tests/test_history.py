"""隔离数据库、测试钱包和模拟报告，不调用真实分析工具。"""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient

from auditor import accounts
from auditor.api import AuditResponse, app


def sample():
    return AuditResponse(
        contract="Empty.sol", status="completed",
        notes=[], tools_run=["slither"], tools_skipped=[], llm_used=False, rag_used=False,
        files=[dict(path="Empty.sol", status="completed", solc="0.8.19")],
        findings=[dict(title="编译器提示", vulnerability_type="solc-version",
                       severity="informational", confidence="high", description="说明",
                       location_ref="Empty.sol:1", sources=["slither"])],
        report_markdown="# 示例报告",
    )


class WalletHistory(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(accounts, "ACCOUNT_DIR", self.directory))
        self.client = self.enterContext(TestClient(app))
        self.wallet = Account.create()
        self.owner = self.login(self.wallet)
        self.other = self.login(Account.create())

    def login(self, account):
        address = account.address
        challenge = self.client.post("/auth/nonce", json={"address": address}).json()
        message = challenge["message"]
        signed = account.sign_message(encode_defunct(text=message))
        response = self.client.post("/auth/verify", json={
            "address": address, "message": message, "signature": signed.signature.hex()
        })
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    def audit(self, keep=True):
        with patch("auditor.api._run_audit", return_value=sample()):
            result = self.client.post("/audit", headers=self.owner, data={
                "source": "contract PrivateInput {}", "save_history": str(keep).lower(),
            })
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_relogin_decision_and_wallet_isolation(self):
        self.assertEqual(self.client.get("/history").status_code, 401)
        report = self.audit()
        report_id = report["history_id"]
        url = "/history/" + report_id
        self.assertEqual(self.client.get("/history", headers=self.other).json()["items"], [])
        update = {"index": 0, "state": "fixed"}
        self.assertEqual(self.client.patch(url, headers=self.other, json=update).status_code, 404)
        self.assertEqual(self.client.delete(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.patch(url, headers=self.owner, json=update).status_code, 200)
        self.assertEqual(self.client.patch(url, headers=self.owner,
                         json={"index": 0, "state": "invalid"}).status_code, 422)
        # 模拟服务重启后的令牌变更，使用同一钱包重新签名。
        with patch("auditor.api._AUTH_SECRET", "temporary-test-secret"):
            self.assertEqual(self.client.get("/history", headers=self.owner).status_code, 401)
            fresh = self.login(self.wallet)
            response = self.client.get("/history", headers=fresh)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            record, = response.json()["items"]
            self.assertEqual(record["id"], report_id)
            self.assertEqual(record["decisions"], {"0": "fixed"})
            self.assertEqual(record["report_markdown"], "# 示例报告")
            self.assertNotIn("PrivateInput", response.text)
            self.assertNotIn("findings", record["findings"][0])
            self.assertEqual(self.client.delete(url, headers=fresh).status_code, 204)
            self.assertEqual(self.client.get("/history", headers=fresh).json()["items"], [])

    def test_manual_import_duplicate_and_pages(self):
        report = self.audit(keep=False)
        self.assertIsNone(report["history_id"])
        self.assertEqual(self.client.get("/history", headers=self.owner).json()["items"], [])
        report.update(id=str(uuid4()), time=1700000000000, decisions={"0":"confirmed"},
                      wallet="ignored", source="PrivateInput")
        for _ in range(2):
            result = self.client.post("/history", headers=self.owner, json=report)
            self.assertEqual(result.status_code, 200, result.text)
        second = self.audit()
        first_page = self.client.get("/history?limit=1", headers=self.owner).json()
        self.assertEqual(first_page["items"][0]["id"], second["history_id"])
        last = self.client.get("/history", headers=self.owner, params={"before": first_page["next"]}).json()
        self.assertEqual(len(last["items"]), 1)
        self.assertNotIn("source", last["items"][0])
        self.assertNotIn("wallet", last["items"][0])
        self.assertEqual(last["items"][0]["decisions"], {"0":"confirmed"})

    def test_project_and_repair_timeline(self):
        report = self.audit()
        path = "/history/" + report["history_id"]
        project = {"project":"教学项目", "version":"v2"}
        self.assertEqual(self.client.patch(path+"/project", headers=self.other, json=project).status_code, 404)
        self.assertEqual(self.client.patch(path+"/project", headers=self.owner, json=project).status_code, 200)
        for state in ("confirmed", "repairing", "verifying", "fixed"):
            res = self.client.patch(path, headers=self.owner, json={"index":0, "state":state})
            self.assertEqual(res.status_code, 200, res.text)
        change = {"index":0, "state":"fixed", "note":"已核对版本"}
        self.assertEqual(self.client.patch(path, headers=self.other, json=change).status_code, 404)
        self.assertEqual(self.client.patch(path, headers=self.owner, json=change).status_code, 200)
        change["note"] = "a" * 501
        self.assertEqual(self.client.patch(path, headers=self.owner, json=change).status_code, 422)
        record, = self.client.get("/history", headers=self.login(self.wallet)).json()["items"]
        self.assertEqual((record["project"], record["version"]), ("教学项目","v2"))
        self.assertEqual(record["decisions"], {"0":"fixed"})
        self.assertEqual([e["previous"] for e in record["activity"]],
                         ["pending","confirmed","repairing","verifying","fixed"])
        self.assertEqual(record["activity"][-1]["note"], "已核对版本")
        self.assertEqual(self.client.get("/history", headers=self.other).json()["items"], [])

    def test_storage_failure_keeps_report(self):
        with patch("auditor.api.history.save", side_effect=sqlite3.OperationalError("disk full")):
            report = self.audit()
        self.assertIsNone(report["history_id"])
        self.assertTrue(report["history_error"])
        self.assertEqual(report["report_markdown"], "# 示例报告")
