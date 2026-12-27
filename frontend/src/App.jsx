import { useEffect, useEffectEvent, useRef, useState } from "react";
import { API_URL, archiveKey, createRecord, example, pending, SAMPLE } from "./records";
import { fetchHistory, historyRequest, mergeReports, updateLegacy } from "./history";
import { Compare, History, Report, ReviewQueue } from "./Reports";
import WalletLogin from "./WalletLogin";
import { discoverWallets } from "./wallet";
import { download } from "./confirmedReport";
import { activityFor } from "./workspace";
import { Overview, Projects } from "./Overview";
import { Library, Profile, Settings } from "./Resources";
import { AuditStats } from "./AuditStats.jsx";
import Editor from "./Editor";
import Coverage from "./Coverage.jsx";
import { Icon, Modal, Tool } from "./ui";
import "./App.css";
import "./Workspace.css";

const navigation = [
  ["工作空间",["overview","scan","projects","history"]],
  ["漏洞管理",["issues","review","repairs","compare"]],
  ["智能辅助",["library","statistics"]],
  ["系统管理",["profile","settings","book"]],
];

function readPreferences() {
  let saved;
  try { saved = JSON.parse(localStorage.getItem("auditai-preferences")); } catch { /* 使用默认值 */ }
  return {home:["scan","history"].includes(saved?.home) ? saved.home : "overview",
    keep:saved?.keep !== false, deep:saved?.deep !== false};
}

const pages = {
  overview: ["数据概览","数据概览","按当前账户的报告统计，包含本次会话，教学示例不计入。"],
  projects: ["项目管理","项目管理","报告默认按合约文件名归组。设置项目和版本，集中查看同一项目的历次审计。"],
  issues: ["漏洞中心","漏洞中心","跨报告查看全部警告，按项目、风险等级、类型和复核状态筛选。"],
  repairs: ["修复跟踪","修复跟踪","跟踪已确认、修复中、待验证和已修复的条目。展开条目可添加备注和查看变更时间。"],
  library: ["漏洞知识库","漏洞知识库","查询常见规则的含义与防护建议。具体结论以报告证据和人工复核为准。"],
  statistics: ["审计统计","审计统计","按项目和报告日期查看待处理风险与修复进度，导出本次筛选的汇总表。"],
  profile: ["个人中心","个人中心","查看钱包会话和个人审计记录。"],
  settings: ["系统设置","系统设置","管理外观、启动页面和审计默认选项。"],
  scan: ["合约审计", "智能合约审计", "提交 Solidity 合约，结合静态分析与 AI 复核，生成分级审计报告。"],
  history: ["审计历史", "审计历史", "使用同一钱包登录即可恢复账户报告和复核状态。仅保存在浏览器里的旧报告可手动保存到账户。"],
  compare: ["报告对比", "报告对比", "按警告类别和文件位置匹配。行号变化也会产生差异，未出现的警告仍需核实。"],
  review: ["复核中心", "复核中心", "管理警告的人工复核状态，原始报告和模型意见将保留。"],
  book: ["使用指南", "使用指南", "从连接钱包到导出报告，了解工作台的使用方法。"],
  report: ["报告详情"],
};

const guide = [
  ["如何开始第一次审计？", "选择浏览器钱包并授权账户，核对登录消息后点击「打开钱包签名」。没有弹窗时，打开浏览器右上角的钱包扩展查看待处理请求。首次登录自动注册。也可以先打开示例报告，直接体验复核与对比。"],
  ["如何管理项目和版本？", "在项目管理中点击设置归属，输入项目名与版本。将不同文件归到相同名称下，可以选择历史版本与最新报告对比。设置前请确认文件确属同一项目。"],
  ["如何跟踪修复？", "复核后将问题标为已确认，在修复跟踪中更新为修复中、待验证或已修复。展开条目，在处理记录中添加说明。状态由人工选择，系统不会自动认定修复成功。"],
  ["如何查看项目修复进度？", "打开「审计统计」，选择项目和时间范围。默认使用每个项目下同名合约在所选期间的最新报告。可切换到全部报告，点击合约名核对明细，或导出项目汇总表。"],
  ["支持哪些输入方式？", "可以直接粘贴源码，也可以把 .sol 或 .zip 文件拖入编辑器。单文件限 1 MB，ZIP 限 21 MB，最多包含 25 个合约，解压后源码合计限 20 MB。源码请使用 UTF-8 编码。"],
  ["如何选择审计模式？", "标准审计使用本地静态分析工具。深度审计会将源码与静态警告发送到配置的模型服务。模型不可用时仍保留静态结果，实际使用情况见报告的文件覆盖明细。"],
  ["如何保存审计记录？", "默认将报告、证据片段和复核状态保存到服务端数据库。连接同一服务并用原钱包登录即可恢复。关闭自动保存后，新报告仅本次会话可见。旧版浏览器记录可在报告详情页手动保存到账户。"],
  ["对比和复核有什么区别？", "对比按类别和文件位置查看两份报告的差异。复核中心用于标记每项警告的处理状态。"],
  ["如何导出最终报告？", "将核实的漏洞标为「已确认」，再从报告详情导出 Markdown 或 JSON。只包含当前已确认的漏洞，不受页面筛选影响。其他状态的条目仍保留在原报告中。"],
];

function Guide({ go }) {
  return <section className="card guide">{guide.map(([q,a], i) =>
    <details key={q} open={i === 0}><summary>{q}</summary><p>{a}</p></details>)}
    <button className="primary" onClick={() => go("scan")}>前往合约审计 <Icon name="arrow" /></button>
  </section>;
}

const storageLabels = { ok: "正常", low: "剩余不足 256 MB", full: "空间已满", unknown: "无法读取" };
const storageNames = { temp: "临时目录所在盘", home: "用户目录所在盘" };

function Environment({ health }) {
  const [show, setShow] = useState(false);
  return <>
    <button className="link" onClick={() => setShow(true)}><Icon name="pulse" size={15}/>环境状态</button>
    {show && <Modal title="服务环境状态" close={() => setShow(false)}>
      <div className="environment">
        {["slither", "solc", "solc-select"].map(name => <div key={name}>
          <strong>{name}</strong><span>{health?.tools ? (health.tools[name] ? "已检测到" : "未检测到") : "未知"}</span>
        </div>)}
        {Object.entries(storageNames).map(([key,label]) => <div key={key}>
          <strong>{label}</strong><span>{storageLabels[health?.storage?.[key]] || "未知"}</span>
        </div>)}
        <p>这里检查服务端工具是否可见和目录所在盘的可用空间。各文件的目标编译器版本与完成状态见报告。</p>
      </div>
    </Modal>}
  </>;
}

function Configuration({ deep, setDeep, keep, setKeep, health, busy, connecting, auth, connect, submit }) {
  return <section className="card configuration">
    <header><h2><Icon name="sliders" size={20}/>审计配置</h2><Environment health={health}/></header>
    <fieldset disabled={busy}>
      <legend>审计模式</legend>
      {[false, true].map(ai => <label className={"option " + (ai ? "ai" : "standard")} key={String(ai)}>
        <span className="tile"><Icon name={ai ? "spark" : "bolt"} size={20}/></span>
        <span><strong>{ai ? "AI 深度审计" : "标准审计"}</strong>
          <small>{ai ? "静态分析 + 模型复核与知识检索" : "本地静态分析，快速检查常见问题"}</small></span>
        <input name="mode" type="radio" checked={deep === ai} onChange={() => setDeep(ai)}/>
      </label>)}
    </fieldset>
    <label className="save-pref"><span>自动保存到账户</span>
      <input type="checkbox" role="switch" checked={keep} disabled={busy} onChange={e => setKeep(e.target.checked)} />
    </label>
    <p className="privacy">{keep ? "报告与证据片段保存在服务端，同一钱包重登可查看。" : "仅本次会话可见，也可在报告页手动保存。"}</p>
    <div className="action">
      <button className="primary launch" disabled={busy || connecting || (auth && health?.status === "offline")}
        onClick={auth ? submit : connect}>
        {busy || connecting ? <i className="spinner" /> : <Icon name={auth ? "scan" : "wallet"} size={20}/>}
        {busy ? "正在审计…" : connecting ? "正在登录…" : auth ? "开始审计" : "连接钱包后开始审计"}
      </button>
      <small><Icon name="lock" size={13}/>{deep ? (health?.llm_configured === false ? "模型未配置，将仅执行静态分析" : "深度审计会将源码发送至模型服务") : "标准审计不向模型服务发送源码"}</small>
    </div>
  </section>;
}

export default function App() {
  const [preferences, setPreferences] = useState(readPreferences);
  const [page, setPage] = useState(preferences.home);
  const [baseline,setBaseline] = useState("");
  const [previous, setPrevious] = useState("scan");
  const [selected, setSelected] = useState("");
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [dark, setDark] = useState(() => {
    try { return localStorage.getItem("auditai-theme") === "dark"; }
    catch { return false; }
  });
  const [draft, setDraft] = useState({source: SAMPLE, name:"RewardVault.sol", zip:null});
  const [deep, setDeep] = useState(preferences.deep);
  const [keep, setKeep] = useState(preferences.keep);
  const [syncStatus, setSyncStatus] = useState("");
  const writing = useRef(new Set());
  const [busy, setBusy] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [auth, setAuth] = useState(null);
  const [health, setHealth] = useState(null);
  const [reports, renderReports] = useState([]);
  // 提交等待期间仍可复核或删除历史报告，合并新结果时应读取最新列表。
  const latestReports = useRef([]);
  function setReports(next) {
    latestReports.current = next;
    renderReports(next);
  }
  const [demo, setDemo] = useState(() => example());
  const [remove, setRemove] = useState(null);
  const [message, notify] = useState("");
  const [error, setError] = useState("");
  const session = useRef(0);
  const records = [...reports, demo];
  const current = records.find(r => r.id === selected);
  const visible = reports.length ? reports : [demo];
  const count = reports.reduce((n, r) => n + pending(r), 0);
  const service = { ok: "服务在线", offline: "服务离线", degraded: "工具未就绪" }[health?.status] || "连接中";

  useEffect(() => {
    if (!message) return;
    const id = setTimeout(() => notify(""), 3200);
    return () => clearTimeout(id);
  }, [message]);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    try { localStorage.setItem("auditai-theme", dark ? "dark" : "light"); }
    catch { /* 禁用本地存储时仍可切换当前页面的主题 */ }
  }, [dark]);

  function updatePreference(key, value) {
    const next = {...preferences, [key]:value};
    setPreferences(next);
    if (key === "deep") setDeep(value);
    if (key === "keep") setKeep(value);
    try { localStorage.setItem("auditai-preferences",JSON.stringify(next)); }
    catch { notify("浏览器未允许保存偏好，本次设置仅在当前页面有效。"); }
  }

  function go(next, id = "", base = "") {
    setBaseline(base);
    if (next === "report") setPrevious(page === "report" ? "scan" : page);
    setSelected(id);
    setDrawer(false);
    setPage(next);
    setError("");
    window.scrollTo(0,0);
  }
  const open = id => go("report", id);

  async function loadHistory(account) {
    const ticket = session.current;
    const atStart = latestReports.current;
    const active = () => ticket === session.current;
    setSyncStatus("loading");
    try {
      const remote = await fetchHistory(API_URL, account.token, active);
      if (!active()) return;
      setReports(mergeReports(latestReports.current, remote, atStart));
      setSyncStatus("ready");
    } catch (err) {
      if (!active()) return;
      if (err.status === 401) setAuth({address: account.address});
      setSyncStatus("failed");
    }
  }

  function login(account, previousAddress, provider) {
    setAuth({...account, provider});
    writing.current.clear();
    // 同一钱包重连时，保留当前页面的记录，避免服务暂时离线导致详情页空白。
    if (previousAddress !== account.address) {
      setReports([]);
      setRemove(null);
      try {
        const archive = JSON.parse(localStorage.getItem(archiveKey(account.address)) || "[]");
        const legacy = archive.filter(r => r?.saved && !r.demo && Array.isArray(r.findings) && r.decisions);
        setReports(legacy.map(r => ({...r, synced:false})));
      } catch { notify("本地历史暂时无法读取。"); }
    }
    loadHistory(account);
  }

  function logout() {
    session.current++;
    try { localStorage.removeItem("auditai-auth"); }
    catch { notify("无法清除浏览器的登录记录，请检查存储权限。"); }
    setAuth(null);
    setConnecting(false);
    setReports([]);
    setKeep(preferences.keep);
    setDeep(preferences.deep);
    setSyncStatus("");
    writing.current.clear();
    setRemove(null);
    setBusy(false);
    setDraft({source: SAMPLE, name:"RewardVault.sol", zip:null});
    go(preferences.home);
  }

  useEffect(() => {
    let active = true;
    const ticket = session.current;
    async function restore() {
      try {
        const stored = JSON.parse(localStorage.getItem("auditai-auth") || "null");
        if (!stored?.token) return;
        const response = await fetch(API_URL + "/auth/me", { headers: { Authorization: "Bearer " + stored.token } });
        if (!active || ticket !== session.current) return;
        if (response.status === 401) localStorage.removeItem("auditai-auth");
        if (!response.ok) return;
        const { address } = await response.json();
        if (active && ticket === session.current && address === stored.address) login(stored);
      } catch { /* 保持未登录，允许重新连接 */ }
    }
    restore();
    return () => { active = false; };
  }, []);

  const endSession = useEffectEvent(logout);
  useEffect(() => {
    if (!auth?.token) return;
    let wallet;
    let active = true;
    function changed(accounts) {
      if (active && Array.isArray(accounts) && accounts[0]?.toLowerCase() !== auth.address.toLowerCase()) endSession();
    }
    function attach(provider) {
      if (!provider || wallet) return;
      wallet = provider;
      wallet.on?.("accountsChanged", changed);
      Promise.resolve().then(()=>provider.request({method:"eth_accounts"})).then(changed).catch(()=>{});
    }
    const stop = auth.provider || !auth.walletId ? null : discoverWallets(window, entries => {
      attach(entries.find(item=>item.id === auth.walletId)?.provider);
    });
    if (auth.provider || !auth.walletId) attach(auth.provider || window.ethereum);
    const timer = auth.expires ? setTimeout(endSession, Math.max(0, auth.expires - Date.now())) : null;
    return () => {
      active = false;
      stop?.();
      clearTimeout(timer);
      wallet?.removeListener?.("accountsChanged", changed);
    };
  }, [auth]);

  useEffect(() => {
    let stopped = false;
    let timer;
    async function refresh() {
      try {
        const response = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(5000) });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!stopped) setHealth(data);
      } catch {
        if (!stopped) setHealth({ status: "offline" });
      }
      if (!stopped) timer = setTimeout(refresh, 20000);
    }
    refresh();
    return () => { stopped = true; clearTimeout(timer); };
  }, []);

  function connectWallet() {
    session.current++;
    setError("");
    setConnecting(true);
  }

  function completeLogin(account, provider) {
    setConnecting(false);
    login(account, auth?.address, provider);
    try {
      localStorage.setItem("auditai-auth", JSON.stringify(account));
      notify("钱包登录成功，可开始审计。");
    } catch { notify("已登录，浏览器无法保存登录状态。"); }
  }

  async function changeHistory(r, action, change) {
    if (writing.current.has(r.id)) return notify("上一次修改正在保存，请稍后再试。");
    if (!auth?.token) return setError("请先用原钱包重新登录。");
    if (syncStatus === "loading" && r.saved) return notify("正在恢复历史，请稍候。");
    const ticket = session.current;
    writing.current.add(r.id);
    setError("");
    try {
      let updated = r;
      if (action === "save") {
        const stored = await historyRequest(API_URL, auth.token, "POST", "", r);
        updated = {...stored, synced:true};
      } else if (action === "review" || action === "project") {
        if (r.synced) {
          const result = await historyRequest(API_URL, auth.token, "PATCH", "/" + r.id + (action === "project" ? "/project" : ""), change);
          if (change.note && !result.activity) return setError("当前服务尚不支持处理备注，请更新后端。");
          updated = {...r, ...result};
        } else {
          updated = action === "project" ? {...r,...change} : {...r, decisions:{...r.decisions, [change.index]:change.state}, activity:activityFor(r,change)};
        }
      } else if (r.synced) {
        await historyRequest(API_URL, auth.token, "DELETE", "/" + r.id);
      }
      if (ticket !== session.current) return;
      if (r.saved) {
        try {
          updateLegacy(archiveKey(auth.address), r.id, action === "review" || action === "project" ? updated : null);
        } catch {
          if (action !== "save") return setError("无法修改旧版浏览器记录，请检查本地存储权限。");
          setError("已保存到账户，但未能移除浏览器中的旧副本。");
        }
      }
      const current = latestReports.current;
      setReports(action === "delete" ? current.filter(item => item.id !== r.id)
        : current.map(item => item.id === r.id ? updated : item));
      if (action === "save") notify("报告已保存到账户。");
      if (action === "project") notify("项目与版本已更新。");
      if (action === "delete") notify("记录已删除。");
      return true;
    } catch (err) {
      if (ticket !== session.current) return;
      if (err.status === 401) {
        setAuth({address:auth.address});
        setError("登录已失效，请重新连接钱包后重试。");
      } else {
        setError(err.status === 404 ? "该记录已不存在，请重新加载历史。" : "历史记录更新未确认，请检查服务后重试。");
      }
    } finally {
      if (ticket === session.current) writing.current.delete(r.id);
    }
  }

  function decide(r, index, state, note = "") {
    if (r.demo) {
      setDemo({...r, decisions:{...r.decisions, [index]:state}, activity:activityFor(r,{index,state,note})});
      return true;
    }
    return changeHistory(r, "review", {index, state, note});
  }

  function save(r) {
    changeHistory(r, "save");
  }

  function confirmRemove() {
    changeHistory(remove, "delete");
    setRemove(null);
  }

  async function submit() {
    if (!draft.zip && !draft.source.trim()) return setError("请粘贴 Solidity 源码或上传文件。");
    if (new Blob([draft.source]).size > 1000000) return setError("单个合约不能超过 1 MB。");
    const ticket = session.current;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      if (draft.zip) form.append("file", draft.zip);
      else {
        form.append("source", draft.source);
        form.append("filename", draft.name);
      }
      form.append("use_llm", String(deep));
      form.append("save_history", String(keep));
      const resp = await fetch(API_URL + "/audit", {
        method:"POST", headers:{Authorization:"Bearer " + auth.token}, body:form,
      });
      const data = await resp.json().catch(() => null);
      if (session.current !== ticket) return;
      if (!resp.ok || !data) {
        if (resp.status === 401) {
          setAuth({ address: auth.address });
          return setError("登录已失效。请用原钱包重新连接，当前页面的报告与草稿已保留。");
        }
        if (Array.isArray(data?.files) && data.files.length) {
          return setError({ contract: draft.name, files: data.files, notes: resp.status === 503 ? [data.detail] : [] });
        }
        const detail = resp.status === 429 ? "请求过于频繁，请稍后再试。" : data?.detail;
        return setError(typeof detail === "string" ? detail : "请求失败，请检查输入和服务状态。");
      }
      const record = createRecord(data);
      setReports(mergeReports([record], latestReports.current));
      go("report", record.id);
      if (keep && !record.synced) setError(data.history_error || "报告未保存到账户，请手动保存或导出。");
    } catch {
      if (session.current === ticket) setError("无法读取审计结果，请检查服务连接。");
    } finally {
      if (session.current === ticket) setBusy(false);
    }
  }

  function exportReport(r, json = false) {
    if (writing.current.has(r.id)) return notify("正在保存复核状态，请保存完成后再导出。");
    download(r, json);
  }

  const historyProps = {
    records: auth ? reports : [demo], open, go, save, remove:setRemove, syncStatus, exportReport,
    refresh: auth?.token ? () => loadHistory(auth) : null,
  };
  const group = navigation.find(([,items])=>items.includes(page))?.[0] || "工作空间";
  const nav = id => <button key={id} className="nav-item" title={pages[id][0]} aria-label={pages[id][0]}
    aria-current={page === id || (id === "history" && page === "report") ? "page" : undefined}
    onClick={() => go(id)}><Icon name={id} size={19}/><span>{pages[id][0]}</span>
    {id === "review" && count > 0 && <small>{count}</small>}</button>;
  return <div className={"app" + (collapsed ? " collapsed" : "") + (drawer ? " drawer" : "")}
    onKeyDown={e => { if (e.key === "Escape") setDrawer(false); }}>
    {drawer && <button aria-label="收起导航" className="scrim" onClick={() => setDrawer(false)} />}
    <aside>
      <button className="brand" onClick={() => go("overview")} aria-label="AuditAI 首页">
        <img src="/favicon.svg" alt="" width="34"/><span>Audit<b>AI</b></span>
      </button>
      <nav aria-label="主导航">
        {navigation.map(([name,items]) => <div key={name}><h4>{name}</h4>{items.map(nav)}</div>)}
      </nav>
      <div className="system">
        <div><Icon name="pulse" size={17}/><strong>系统状态</strong></div>
        <p>静态分析 <span className={health?.static_ready ? "ready" : ""}>{health?.static_ready ? "就绪" : health?.status === "offline" ? "离线" : health ? "未就绪" : "连接中"}</span></p>
        <p>AI 服务 <span className={health?.llm_configured ? "ready" : ""}>{health?.llm_configured ? "已配置" : health?.status === "offline" ? "未知" : health ? "未配置" : "连接中"}</span></p>
      </div>
      <footer>AuditAI {health?.version && "v" + health.version}</footer>
    </aside>
    <div className="shell">
      <div className="topbar">
        <Tool name="menu" label="切换导航" onClick={() => matchMedia("(max-width: 850px)").matches ? setDrawer(!drawer) : setCollapsed(!collapsed)} />
        <button className="brand mobile-brand" aria-label="AuditAI 首页" onClick={() => go("overview")}>
          <img src="/favicon.svg" alt="" width="25"/><span>Audit<b>AI</b></span>
        </button>
        <div className="crumb"><span>{group}</span><Icon name="right" size={14}/><strong>{pages[page][0]}</strong></div>
        <div className="spacer" />
        <div role="status" className={"service " + health?.status}><i />{service}</div>
        <Tool name={dark ? "sun" : "moon"} label={dark ? "切换浅色主题" : "切换深色主题"} onClick={() => setDark(!dark)} />
        {auth?.token ? <div className="row"><button className="address" onClick={()=>go("profile")} title={auth.address}>{auth.address.slice(0,6)}…{auth.address.slice(-4)}</button><button className="outline" onClick={logout}>退出</button></div>
          : <button className="primary wallet" disabled={connecting} onClick={connectWallet}><Icon name="wallet"/>{connecting ? "正在登录" : auth ? "重新连接" : "连接钱包"}</button>}
      </div>
      <main key={auth?.address || "guest"}>
        {page !== "report" && <div className={page === "scan" ? "banner" : page === "overview" ? "title overview-title" : "title"}>
          {page === "overview" && <button className="primary" onClick={()=>go("scan")}><Icon name="scan"/>新建审计</button>}
          <h1>{pages[page][1]}</h1><p>{pages[page][2]}</p>
          {page === "scan" && <button className="link" onClick={() => open(demo.id)}>查看示例报告 <Icon name="arrow" size={16}/></button>}
        </div>}
        {page === "scan" && Object.entries(health?.storage || {}).map(([key, status]) =>
          (status === "low" || status === "full") && <p className="warning" key={key}>
            服务端{storageNames[key]}{storageLabels[status]}，可能影响文件写入。
          </p>)}
        {syncStatus === "loading" && <div className="notice" role="status"><i className="spinner"/>正在恢复账户历史…</div>}
        {syncStatus === "failed" && <div className="warning" role="alert">
          账户历史加载失败，已保存的报告不会被清除。
          {auth?.token ? <button className="link" onClick={() => loadHistory(auth)}>重试</button> : "请重新连接钱包。"}
        </div>}
        {error && (typeof error === "object" ? <Coverage report={error} close={() => setError("")}/> : <div className="error" role="alert">
          <div className="error-lines">{error.split("\n").map((line, index) =>
            <div key={index}>{line}</div>
          )}</div>
          <Tool name="close" label="关闭提示" onClick={() => setError("")}/>
        </div>)}
        {busy && <div className="notice" role="status"><i className="spinner"/>正在分析 {draft.name}，完成后将打开报告。</div>}
        {page === "overview" && <Overview records={reports} go={(id)=>go(id,id==="issues"?"confirmed":"")} historyProps={historyProps}/>}
        {page === "projects" && <Projects records={reports} open={open} go={go}
          compare={(a,b)=>go("compare",b.id,a.id)} assign={(r,change)=>changeHistory(r,"project",change)}/>}
        {page === "library" && <Library/>}
        {page === "statistics" && <AuditStats records={reports} open={open} go={go}/>}
        {page === "profile" && <Profile auth={auth} records={reports} connect={connectWallet} connecting={connecting} logout={logout} go={go}/>}
        {page === "settings" && <Settings {...{dark,setDark,preferences}} update={updatePreference} environment={<Environment health={health}/>}/>}
        {page === "scan" && <>
          <div className="workspace">
            <Editor draft={draft} update={next => {setDraft(next); setError("");}} locked={busy} notify={notify}/>
            <Configuration {...{deep, setDeep, keep, setKeep, health, busy, connecting, auth:Boolean(auth?.token), connect:connectWallet, submit}}/>
          </div>
          <History {...historyProps} compact/>
        </>}
        {page === "history" && <History {...historyProps}/>}
        {page === "compare" && <Compare records={[...reports, demo, example(true)]} baseline={baseline} target={selected || records[0].id}/>}
        {["review","issues","repairs"].includes(page) && <>
          {!reports.length && <p className="notice">目前展示示例报告。示例中的状态修改仅在当前页面会话有效。</p>}
          <ReviewQueue key={page+selected+Boolean(reports.length)} view={page} initialStatus={selected} records={visible} decide={decide} open={open}/>
        </>}
        {page === "report" && current && <Report key={current.id} r={current} decide={decide} save={save} go={go} exportReport={exportReport} back={() => go(previous)}/>}
        {page === "report" && !current && syncStatus !== "loading" && <section className="card">
          <p>当前账户中已找不到这份报告。</p>
          <button className="link" onClick={() => go("history")}>返回审计历史</button>
        </section>}
        {page === "book" && <Guide go={go}/>}
      </main>
    </div>
    {connecting && <WalletLogin close={()=>setConnecting(false)} success={completeLogin}/>}
    {message && <div className="toast" role="status">{message}</div>}
    {remove && <Modal title="删除审计记录" close={() => setRemove(null)}>
      <p>从{remove.synced ? "账户数据库" : remove.saved ? "当前浏览器" : "本次会话"}删除 {remove.contract} 的这份报告及其复核标记？此操作无法撤销。</p>
      <div className="row end"><button className="outline" onClick={() => setRemove(null)}>取消</button>
        <button className="primary danger" onClick={confirmRemove}>删除</button></div>
    </Modal>}
  </div>;
}
