import test from "node:test";
import assert from "node:assert/strict";
import { fetchHistory, mergeReports, updateLegacy } from "../src/history.js";

test("登录加载多个分页，只向当前服务发送登录令牌", async t => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    urls.push(url);
    assert.equal(options.headers.Authorization, "Bearer test-token");
    return Response.json({items:[{id:String(urls.length)}], next:urls.length === 1 ? 35 : null});
  });
  const rows = await fetchHistory("http://localhost", "test-token", () => true);
  assert.deepEqual(urls, ["http://localhost/history", "http://localhost/history?before=35"]);
  assert.equal(rows.length, 2);
  assert.ok(rows.every(r => r.synced));
});

test("退出或切换钱包后舍弃旧请求的返回值", async t => {
  t.mock.method(globalThis, "fetch", async () => Response.json({items:[{id:"old"}], next:1}));
  assert.deepEqual(await fetchHistory("", "test-token", () => false), []);
});

test("历史合并保留新报告，迁移过的旧记录不重复显示", () => {
  const fresh = {id:"a",time:3,synced:true};
  const migrated = {id:"b",time:1,synced:true,decisions:{0:"fixed"}};
  const temporary = {id:"c",time:2};
  assert.deepEqual(mergeReports([fresh, temporary, {id:"b",saved:true}], [migrated]),
    [fresh, temporary, migrated]);
});

test("刷新时获取其他设备的复核和删除结果，不覆盖本页的新修改", () => {
  const old = id => ({id, time:id, synced:true, decisions:{}});
  const start = [old(1),old(2),old(3),old(4)];
  const reviewedHere = {...start[1],decisions:{0:"fixed"}};
  const reviewedElsewhere = {...start[0],decisions:{0:"confirmed"}};
  const temporary = {id:5,time:5};
  const current = [start[0], reviewedHere, start[2], temporary];
  const remote = [reviewedElsewhere, start[1], start[3]];
  assert.deepEqual(mergeReports(current, remote, start), [temporary, reviewedHere, reviewedElsewhere]);
});

test("迁移后只移除当前钱包中对应的旧记录", () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  const data = new Map([["a", '[{"id":"first"},{"id":"second"}]'], ["b", '[{"id":"first"}]']]);
  Object.defineProperty(globalThis, "localStorage", {
    configurable:true, value:{getItem:key => data.get(key), setItem:(key, value) => data.set(key,value)},
  });
  try {
    updateLegacy("a","first",null);
    assert.deepEqual(JSON.parse(data.get("a")), [{id:"second"}]);
    assert.deepEqual(JSON.parse(data.get("b")), [{id:"first"}]);
  } finally {
    if (original) Object.defineProperty(globalThis, "localStorage", original);
    else delete globalThis.localStorage;
  }
});
