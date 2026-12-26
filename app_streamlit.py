"""Streamlit 前端（快速原型，主前端为 frontend/ 的 React 应用）。

用户上传 / 粘贴 Solidity 合约 → 调用后端 FastAPI /audit → 展示审计报告。
体现「前后端分离」的真实架构：前端只管交互，审计逻辑在 API 服务里。

本地运行（需先启动 API）：
    uvicorn auditor.api:app --port 8000      # 终端 1
    streamlit run app_streamlit.py           # 终端 2
"""

from __future__ import annotations

import os

import requests
import streamlit as st

API_URL = os.environ.get("AUDITOR_API_URL", "http://localhost:8000")

st.set_page_config(page_title="AI 智能合约审计平台", page_icon="🛡️", layout="wide")

st.title("🛡️ AI 智能合约审计平台")
st.caption("确定性工具（Slither）兜底 + LLM 补充业务逻辑漏洞检测")

with st.sidebar:
    st.header("设置")
    api_url = API_URL
    st.caption(f"API 地址 {api_url}")
    token = st.text_input("钱包登录令牌", type="password", help="填写钱包验签后返回的 access_token。")
    use_llm = st.checkbox("启用 LLM 增强层（补业务逻辑漏洞）", value=False)
    st.markdown("---")
    try:
        h = requests.get(f"{api_url}/health", timeout=3).json()
        if h.get("status") == "ok":
            st.success(f"API 在线 · v{h.get('version', '?')}")
        else:
            st.warning("静态工具未就绪")
    except Exception:
        st.error("API 未连接。请先启动：\n`uvicorn auditor.api:app --port 8000`")

SAMPLE = """// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract VulnerableBank {
    mapping(address => uint256) public balances;
    function deposit() external payable { balances[msg.sender] += msg.value; }
    function withdraw() external {
        uint256 amount = balances[msg.sender];
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok);
        balances[msg.sender] = 0;
    }
}"""

col1, col2 = st.columns([1, 1])
with col1:
    uploaded = st.file_uploader("上传合约 (.sol)", type=["sol"])
with col2:
    st.write("或直接粘贴：")

source = st.text_area("合约源码", value="" if uploaded else SAMPLE, height=260)

_SEV_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵",
             "informational": "⚪", "optimization": "🟢"}

if st.button("🔍 开始审计", type="primary", disabled=not token):
    if uploaded is not None:
        files = {"file": (uploaded.name, uploaded.getvalue(), "text/plain")}
        data = {"use_llm": str(use_llm).lower()}
    elif source.strip():
        files = None
        data = {"source": source, "use_llm": str(use_llm).lower()}
    else:
        st.warning("请上传或粘贴合约源码。")
        st.stop()

    with st.spinner("审计中…（启用 LLM 会稍慢）"):
        try:
            resp = requests.post(f"{api_url}/audit", files=files, data=data,
                                 headers={"Authorization": f"Bearer {token.strip()}"}, timeout=180)
        except Exception as exc:
            st.error(f"请求失败：{exc}")
            st.stop()

    if resp.status_code != 200:
        st.error(f"API 返回 {resp.status_code}：{resp.text[:300]}")
        st.stop()

    result = resp.json()
    findings = result["findings"]

    # 概览指标
    sev_counts: dict[str, int] = {}
    for f in findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1
    cols = st.columns(4)
    cols[0].metric("发现总数", len(findings))
    cols[1].metric("🟠 高危", sev_counts.get("high", 0) + sev_counts.get("critical", 0))
    cols[2].metric("分析引擎", ", ".join(result["tools_run"]) or "—")
    cols[3].metric("LLM 参与", "是" if result["llm_used"] else "否")

    for note in result.get("notes", []):
        st.text(note)
    if not findings:
        st.info("本次分析范围内没有警告。")
    else:
        st.subheader("漏洞列表")
        rows = [
            {
                "严重度": _SEV_ICON.get(f["severity"], "") + " " + f["severity"],
                "类别": f["vulnerability_type"],
                "位置": f["location_ref"],
                "SWC": f.get("swc_id") or "-",
                "来源": ", ".join(f.get("sources", [])),
                "标题": f["title"],
            }
            for f in findings
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

    with st.expander("📄 完整 Markdown 报告", expanded=False):
        st.markdown(result["report_markdown"])
    st.download_button("下载报告 (.md)", result["report_markdown"],
                       file_name="audit_report.md")
