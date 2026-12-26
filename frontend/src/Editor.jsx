import { useMemo, useRef, useState } from "react";
import { Icon, Modal, Tool } from "./ui";
import { SAMPLE } from "./records";

function highlight(text) {
  // 对较大的文件仅显示纯文本，避免创建数万枚标记。
  if (text.length > 60000) return text;
  const pattern = /(\/\/[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:pragma|solidity|contract|function|external|public|internal|private|mapping|returns|payable|view|pure|return|require|if|else|event|emit|constructor|constant)\b|\b(?:uint\d*|int\d*|address|bool|string|bytes\d*|msg)\b|\b\d+\b|\b\w+(?=\s*\())/g;
  return text.split(pattern).map((token, i) => {
    if (i % 2 === 0) return token;
    const kind = token.startsWith("//") ? "comment" : /^["']/.test(token) ? "string" :
      /^\d/.test(token) ? "number" : /^(uint|int\d*$|address|bool|string|bytes|msg)/.test(token) ? "type" :
      /^(pragma|solidity|contract|function|external|public|internal|private|mapping|returns|payable|view|pure|return|require|if|else|event|emit|constructor|constant)$/.test(token) ? "keyword" : "function";
    return <span className={kind} key={i}>{token}</span>;
  });
}

function CodeArea({ source, change, disabled, name, expand, notify }) {
  const mirror = useRef(null);
  const gutter = useRef(null);
  const input = useRef(null);
  const colored = useMemo(() => highlight(source), [source]);
  const lines = useMemo(() => source.split("\n").length, [source]);
  const numbers = useMemo(() => lines <= 5000 ? Array.from({ length: lines }, (_, i) => i + 1).join("\n") : "", [lines]);
  function sync() {
    const el = input.current;
    mirror.current.style.transform = "translate(" + -el.scrollLeft + "px, " + -el.scrollTop + "px)";
    gutter.current.style.transform = "translateY(" + -el.scrollTop + "px)";
  }
  async function copy() {
    try { await navigator.clipboard.writeText(source); notify("源码已复制"); }
    catch { input.current.select(); notify("已选中源码，请手动复制"); }
  }
  return <div className="codebox">
    <div className="codebar">
      <svg viewBox="0 0 18 24" width="15" height="21" aria-hidden="true"><path fill="#a7bfff" d="M9 0 2 12l7 4 7-4zM2 14l7 10 7-10-7 4z"/><path fill="#688cf4" d="M9 0v16l7-4ZM9 18v6l7-10Z"/></svg>
      <span className="ellipsis">{name}</span>
      {source === SAMPLE && <small>示例</small>}
      <div className="spacer" />
      <Tool name="copy" label="复制源码" disabled={!source} onClick={copy} />
      <Tool name="clear" label="清空源码" disabled={disabled || !source} onClick={() => change("")} />
      {expand && <Tool name="expand" label="放大编辑器" onClick={expand} />}
    </div>
    <div className="codebody">
      <div className="gutter" aria-hidden="true"><pre ref={gutter}>{numbers}</pre></div>
      <div className="layer"><pre ref={mirror} aria-hidden="true">{colored}{"\n"}</pre>
        <textarea ref={input} aria-label="Solidity 合约源码" spellCheck={false} autoCapitalize="off" wrap="off"
          value={source} disabled={disabled} onChange={e => change(e.target.value)} onScroll={sync}
          placeholder="在此粘贴 Solidity 源码，或拖入 .sol / .zip 文件" />
      </div>
    </div>
    <div className="codefoot"><span>Solidity</span><span>UTF-8</span><span className="spacer" />{lines} 行<span>{new Blob([source]).size.toLocaleString()} B</span></div>
  </div>;
}

export default function Editor({ draft, update, locked, notify }) {
  const chooser = useRef(null);
  const [large, setLarge] = useState(false);
  const [over, setOver] = useState(false);
  const [reading, setReading] = useState(false);
  const disabled = locked || reading;
  const { source, name, zip } = draft;
  const change = value => update({ source: value, name: !value ? "Contract.sol" : name, zip: null });

  async function select(files) {
    const file = files[0];
    if (!file || disabled) return;
    if (files.length !== 1) return notify("多文件请先打包为一个 ZIP。");
    const archive = /\.zip$/i.test(file.name);
    if (!archive && !/\.sol$/i.test(file.name)) return notify("只支持 .sol 和 .zip 文件。");
    if (file.size > (archive ? 21000000 : 1000000)) return notify(archive ? "ZIP 最大 21 MB。" : "单个合约最大 1 MB。");
    if (!file.size) return notify("文件为空，请重新选择。");
    setReading(true);
    try {
      const code = archive ? "" : new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      update({ source: code.replace(/\r\n?/g, "\n"), name: file.name, zip: archive ? file : null });
    } catch { notify("文件读取失败，请使用 UTF-8 编码。"); }
    finally { setReading(false); }
  }
  const props = { name, source, change, disabled, notify };
  return <section className="card editor-card" onDragOver={e => { e.preventDefault(); if (!disabled) setOver(true); }}
    onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false); }}
    onDrop={e => { e.preventDefault(); setOver(false); select(e.dataTransfer.files); }}>
    <header>
      <h2><Icon name="code" size={20}/>合约源码</h2>
      <div className="row">
        <button className="quiet" disabled={disabled} onClick={() => {
          if (!source || source === SAMPLE || window.confirm("使用内置示例替换当前源码？")) update({ name: "RewardVault.sol", source: SAMPLE, zip: null });
        }}><Icon name="file" size={16}/>载入示例</button>
        <input ref={chooser} hidden type="file" accept=".sol,.zip" onChange={e => { select(e.target.files); e.target.value = ""; }} />
        <button className="outline" disabled={disabled} onClick={() => chooser.current.click()}><Icon name="upload" size={16}/>上传文件</button>
      </div>
    </header>
    {!zip && /^\s*import\b/m.test(source) && <p className="source-scope">
      当前只提交一个文件。源码中含有 import 声明，浏览器不会自动附带本地项目中的其他文件。
    </p>}
    {zip ? <div className="archive-drop"><Icon name="zip" size={42}/><h3>{name}</h3>
      <p>{(zip.size / 1000000).toFixed(2)} MB · 最多 25 个 .sol 文件，解压后合计限 20 MB</p>
      <button className="outline" disabled={disabled} onClick={() => change("")}>移除文件</button></div>
      : <CodeArea {...props} expand={() => setLarge(true)} />}
    {large && <Modal wide title="编辑合约源码" close={() => setLarge(false)}><CodeArea {...props} /></Modal>}
    {over && <div className="drag"><Icon name="upload" size={32}/>松开以上传 .sol 或 .zip 文件</div>}
  </section>;
}
