// 优先使用扩展主动公布的钱包信息，兼容旧钱包的独立注入方式。
export function discoverWallets(host, update) {
  const announced = new Map();
  function refresh() {
    const entries = [...announced.values()];
    const injected = host.ethereum;
    const fallback = Array.isArray(injected?.providers) && injected.providers.length
      ? injected.providers : [injected];
    for (const provider of fallback) {
      if (typeof provider?.request !== "function" || announced.has(provider)) continue;
      const name = provider.isRabby ? "Rabby" : provider.isCoinbaseWallet ? "Coinbase Wallet" :
        provider.isOkxWallet ? "OKX Wallet" : provider.isMetaMask ? "MetaMask" : "浏览器钱包";
      if (entries.some(entry => entry.provider === provider || (name !== "浏览器钱包" && entry.name === name))) continue;
      entries.push({name, provider, id:"legacy:" + name + ":" + fallback.indexOf(provider)});
    }
    update(entries);
  }
  function announce({detail}) {
    const {info, provider} = detail || {};
    if (typeof provider?.request !== "function" || typeof info?.name !== "string" ||
        !info.name.trim() || typeof info.rdns !== "string" || !info.rdns) return;
    announced.set(provider, {id:info.rdns.slice(0,128), name:info.name.trim().slice(0,64), provider});
    refresh();
  }
  host.addEventListener("eip6963:announceProvider", announce);
  host.addEventListener("ethereum#initialized", refresh);
  host.dispatchEvent(new Event("eip6963:requestProvider"));
  refresh();
  return () => {
    host.removeEventListener("eip6963:announceProvider", announce);
    host.removeEventListener("ethereum#initialized", refresh);
  };
}

// 扩展没有统一的撤回请求接口。停止等待后忽略迟到的结果。
export function walletRequest(provider, args, signal, timeout = 60000) {
  return new Promise((resolve,reject) => {
    signal.throwIfAborted();
    const cancel = () => finish(reject, signal.reason);
    const timer = setTimeout(() => finish(reject, new DOMException("钱包未响应", "TimeoutError")), timeout);
    signal.addEventListener("abort", cancel, {once:true});
    function finish(callback, value) {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      callback(value);
    }
    // 不等待任何异步检查，直接在用户点击时调用扩展。
    try {
      Promise.resolve(provider.request(args)).then(
        value => finish(resolve,value), err => finish(reject,err));
    } catch (err) { finish(reject,err); }
  });
}

export function walletError(err) {
  if (err?.name === "TimeoutError") return "钱包在 60 秒内没有响应。请打开浏览器工具栏里的钱包，检查解锁状态和待处理请求。";
  switch (Number(err?.code ?? err?.data?.originalError?.code)) {
    case 4001: return "你已在钱包中取消请求。";
    case -32002: return "钱包已有待处理请求。请先打开钱包扩展处理旧请求，再重新连接。";
    case 4100: return "钱包尚未授权本站访问账户，请在扩展里检查连接权限。";
    case 4200:
    case -32601: return "该钱包不支持本次登录所需的操作，请选择兼容的钱包。";
    case 4900:
    case 4901: return "钱包连接已断开，请检查扩展状态后重新连接。";
    default: return "钱包未能完成请求，请检查扩展是否解锁，或选择其他已安装的钱包。";
  }
}

async function api(base, endpoint, body, signal) {
  const response = await fetch(base + "/auth/" + endpoint, {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body),
    signal:AbortSignal.any([signal,AbortSignal.timeout(12000)]),
  });
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 429) throw new Error("登录请求过于频繁，请稍后再试。");
    throw new Error(typeof result.detail === "string" ? result.detail : "登录服务暂不可用。");
  }
  return result;
}

export async function prepareLogin(base, wallet, signal, progress) {
  progress("accounts");
  const accounts = await walletRequest(wallet.provider, {method:"eth_requestAccounts"}, signal);
  signal.throwIfAborted();
  const address = accounts?.[0];
  if (!/^0x[a-f0-9]{40}$/i.test(address)) throw new Error("没有可用的账户，请解锁钱包并选择账户。");
  progress("nonce");
  const challenge = await api(base,"nonce",{address},signal);
  signal.throwIfAborted();
  const message = challenge.message;
  if (typeof message !== "string" || !/^AuditAI 钱包登录\n地址: 0x[a-f0-9]{40}\n随机数: [a-zA-Z0-9_-]+\n签发时间: \d+\n有效期: 5 分钟$/.test(message) ||
      !message.startsWith("AuditAI 钱包登录\n地址: "+address.toLowerCase()+"\n") ||
      challenge.address !== address.toLowerCase() || !Number.isFinite(challenge.expires_in)) {
    throw new Error("登录消息与所选账户不匹配，请重新连接。");
  }
  return {wallet, address, message, expires:Date.now()+challenge.expires_in*1000};
}

export async function finishLogin(base, challenge, signal, progress) {
  const {wallet, address, message, expires} = challenge;
  if (Date.now() >= expires) throw new Error("登录消息已过期，请重新连接。");
  const hex = "0x" + Array.from(new TextEncoder().encode(message), b => b.toString(16).padStart(2,"0")).join("");
  progress("signature");
  const signature = await walletRequest(wallet.provider,{method:"personal_sign",params:[hex,address]}, signal);
  signal.throwIfAborted();
  progress("verify");
  const result = await api(base,"verify",{address,message,signature},signal);
  signal.throwIfAborted();
  if (!result.access_token || result.address !== address.toLowerCase() || !Number.isFinite(result.expires_in)) {
    throw new Error("登录服务返回的会话信息不完整，请重新连接。");
  }
  return {token:result.access_token, address:result.address, expires:Date.now()+result.expires_in*1000, walletId:wallet.id};
}
