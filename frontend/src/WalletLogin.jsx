import { useEffect, useRef, useState } from "react";
import { Modal, Icon } from "./ui";
import { API_URL } from "./records";
import { discoverWallets, prepareLogin, finishLogin, walletError } from "./wallet";

const labels = {
  accounts:"等待钱包授权账户", nonce:"正在获取登录消息",
  ready:"账户已连接", signature:"等待钱包确认签名", verify:"正在验证签名",
};

export default function WalletLogin({close, success}) {
  const [wallets,setWallets] = useState([]);
  const [refresh,setRefresh] = useState(0);
  const [step,setStep] = useState("");
  const [selected,setSelected] = useState(null);
  const [challenge,setChallenge] = useState(null);
  const [error,setError] = useState("");
  const controller = useRef(null);
  useEffect(() => discoverWallets(window,setWallets), [refresh]);
  useEffect(() => () => controller.current?.abort(), []);

  function reset() {
    controller.current?.abort();
    controller.current = null;
    setStep("");
    setSelected(null);
    setChallenge(null);
    setError("");
    setRefresh(n => n+1);
  }
  function dismiss() {
    controller.current?.abort();
    close();
  }

  async function run(wallet, sign = false) {
    if (controller.current) return;
    const attempt = new AbortController();
    controller.current = attempt;
    let stage = "";
    const progress = next => { stage = next; setStep(next); };
    setSelected(wallet);
    setError("");
    try {
      if (sign) {
        const account = await finishLogin(API_URL, challenge, attempt.signal, progress);
        if (!attempt.signal.aborted) success(account,wallet.provider);
      } else {
        const next = await prepareLogin(API_URL, wallet, attempt.signal, progress);
        if (attempt.signal.aborted) return;
        setChallenge(next);
        setStep("ready");
      }
    } catch (err) {
      if (attempt.signal.aborted) return;
      const server = stage === "nonce" || stage === "verify";
      let message = walletError(err);
      if (server) {
        message = err instanceof TypeError || err?.name === "TimeoutError" || err instanceof SyntaxError
          ? "登录服务没有正常响应，请检查后端连接。" : err?.message || "登录服务返回错误。";
      } else if (!stage || err?.message?.startsWith("没有可用的账户")) {
        message = err?.message || message;
      }
      setError((labels[stage] || "登录") + " · " + message);
      setStep("");
      setChallenge(null);
    } finally {
      if (controller.current === attempt) controller.current = null;
    }
  }

  return <Modal title="钱包登录" close={dismiss}>
    <div className="wallet-flow">
      {error && <p className="error" role="alert">{error}</p>}
      {!step ? <>
        <p>{wallets.length ? "选择要登录的浏览器钱包，授权账户后再确认登录消息。" :
          "没有检测到可用钱包。请在已安装钱包扩展的浏览器中打开本页，确认扩展获准访问当前网站。"}</p>
        {wallets.map((wallet,i) => <button className="outline" key={wallet.id+i} onClick={()=>run(wallet)}>
          <Icon name="wallet"/><span>{wallet.name}{!wallet.id.startsWith("legacy:") && <small>{wallet.id}</small>}</span>
          <Icon name="right" size={16}/>
        </button>)}
        <button className="link" onClick={reset}>重新检测钱包</button>
      </> : <>
        <strong className="row" role="status">{step !== "ready" && <i className="spinner"/>}{labels[step]} · {selected.name}</strong>
        {step === "ready" && <>
          <p>核对下方登录消息后，点击按钮在钱包中签名。此操作不会发起转账。</p>
          <pre>{challenge.message}</pre>
          <button className="primary" onClick={()=>run(selected,true)}><Icon name="wallet"/>打开钱包签名</button>
        </>}
        {(step==="accounts" || step==="signature") && <p>没有弹窗时，请点击浏览器右上角的扩展图标，打开 {selected.name}，检查是否已解锁或有待处理请求。60 秒无响应将停止等待。</p>}
        <button className="link" onClick={reset}>{step==="ready" ? "更换钱包" : "停止等待，重新选择钱包"}</button>
      </>}
      <small>关闭此窗口会停止本页登录。钱包中可能仍有待处理的请求。</small>
    </div>
  </Modal>;
}
