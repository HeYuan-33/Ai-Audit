import assert from "node:assert/strict";
import test from "node:test";
import {discoverWallets, prepareLogin, finishLogin, walletRequest, walletError} from "../src/wallet.js";

const address = "0x" + "ab".repeat(20);
const message = "AuditAI 钱包登录\n地址: " + address + "\n随机数: example\n签发时间: 1200\n有效期: 5 分钟";

test("同时发现已公布及旧式钱包，只使用用户选中的提供者", () => {
  const host = new EventTarget();
  const one = {request() {}};
  const two = {request() {}};
  host.ethereum = {providers:[one,two]};
  const detail = {provider:one, info:{name:"Sample",rdns:"test.example"}};
  host.addEventListener("eip6963:requestProvider",()=>host.dispatchEvent(new CustomEvent("eip6963:announceProvider",{detail})));
  let wallets;
  const stop=discoverWallets(host,list=>{wallets=list;});
  assert.equal(wallets.length,2);
  assert.equal(wallets[0].provider,one);
  assert.equal(wallets[1].provider,two);
  stop();
  host.ethereum = null;
  host.dispatchEvent(new Event("ethereum#initialized"));
  assert.equal(wallets.length,2);
});

test("授权和签名分两次触发，登录服务收到原始中文消息", async t => {
  const steps=[], requests=[];
  const {signal} = new AbortController();
  const wallet={id:"sample", provider:{request(args){
    requests.push(args.method);
    if(args.method==="eth_requestAccounts")return [address];
    assert.equal(args.method,"personal_sign");
    assert.equal(Buffer.from(args.params[0].slice(2),"hex").toString(),message);
    assert.equal(args.params[1],address);
    return "test-only";
  }}};
  t.mock.method(globalThis,"fetch",async(url,{body})=>{
    if(url.endsWith("/nonce")) return Response.json({address,message,expires_in:300});
    assert.equal(url,"/auth/verify");
    assert.deepEqual(JSON.parse(body),{address,message,signature:"test-only"});
    return Response.json({access_token:"test",expires_in:120,address});
  });
  const challenge = await prepareLogin("",wallet,signal,x=>steps.push(x));
  assert.deepEqual(requests,["eth_requestAccounts"]);
  const session = await finishLogin("",challenge,signal,x=>steps.push(x));
  assert.deepEqual(steps,["accounts","nonce","signature","verify"]);
  assert.equal(session.walletId,wallet.id);
  assert.equal(session.address,address);
});

test("钱包无响应会超时，已挂起和拒绝分别提示", async () => {
  await assert.rejects(walletRequest({request:()=>new Promise(()=>{})},{},new AbortController().signal,5),{name:"TimeoutError"});
  assert.match(walletError({code:-32002}),/待处理/);
  assert.match(walletError({code:4001}),/取消/);
});

test("主动停止后到达的授权结果不会再触发登录请求", async t=>{
  let resolve;
  const wallet={provider:{request:()=>new Promise(ok=>{resolve=ok;})}};
  const fetchMock=t.mock.method(globalThis,"fetch",()=>{throw new Error("unexpected");});
  const abort=new AbortController();
  const request=prepareLogin("",wallet,abort.signal,()=>{});
  abort.abort();
  resolve([address]);
  await assert.rejects(request,{name:"AbortError"});
  assert.equal(fetchMock.mock.callCount(),0);
});

test("不匹配的挑战和已过期的消息均不可进入签名", async t=>{
  const wallet={provider:{request:()=>[address]}};
  const {signal}=new AbortController();
  t.mock.method(globalThis,"fetch",async()=>Response.json({address,message:"unexpected",expires_in:300}));
  await assert.rejects(prepareLogin("",wallet,signal,()=>{}),/不匹配/);
  await assert.rejects(finishLogin("",{wallet,address,message,expires:0},signal,()=>{}),/过期/);
});
