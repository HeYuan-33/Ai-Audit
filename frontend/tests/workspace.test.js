import test from "node:test";
import assert from "node:assert/strict";
import { activeStates, activityFor, byProject, metrics, stats, trend } from "../src/workspace.js";
import { filterWarnings } from "../src/warnings.js";
import { confirmedCount, exportContent } from "../src/confirmedReport.js";

const report = {contract:"a.sol", time:new Date(2026,0,31,23).getTime(), findings:Array.from({length:6}, () => ({severity:"low"})),
  decisions:{1:"confirmed",2:"repairing",3:"verifying",4:"fixed",5:"dismissed"}};

test("修复率只统计进入修复流程的条目，最终报告仍只收录已确认",()=>{
  const data=stats([report]);
  assert.equal(data.total,6);
  assert.equal(data.tracked,4);
  assert.equal(data.repairRate,0.25);
  assert.equal(data.states.pending,1);
  assert.equal(confirmedCount(report),1);
  assert.deepEqual(filterWarnings([report],{allowed:activeStates}).entries.map(e=>e.i),[1,2,3,4]);
  assert.equal(stats([]).repairRate,null);
});

test("按项目汇总版本，按本地自然日统计跨月趋势",()=>{
  const later={...report,project:"a.sol",contract:"b.sol",time:new Date(2026,1,1,0).getTime()};
  const records=[report,later];
  const groups=byProject(records);
  assert.equal(groups.length,1);
  assert.equal(groups[0].reports[0],later);
  assert.equal(records[0],report);
  assert.deepEqual(trend(records,3,new Date(2026,1,1)).map(p=>p.count),[0,1,1]);
});

test("同状态备注保留，重复空操作不产生记录",()=>{
  assert.equal(activityFor(report,{index:1,state:"confirmed"}).length,0);
  const [event]=activityFor(report,{index:1,state:"confirmed",note:" 核对 "});
  assert.equal(event.note,"核对");
  assert.equal(event.previous,"confirmed");
});

test("最终报告带项目与版本，不携带内部备注",()=>{
  const r={...report,project:"项目甲",version:"v2",activity:[{note:"内部说明"}]};
  const md=exportContent(r);
  const json=exportContent(r,true);
  assert.match(md,/项目甲/);
  assert.equal(JSON.parse(json).version,"v2");
  assert.doesNotMatch(md+json,/内部说明/);
});

test("实验指标由计数重算，缺少分母不显示虚假百分比",()=>{
  const row={name:"demo",analyzed:2,failed:2,tp:2,fp:2,fn:0,seconds:6};
  const [a,b]=metrics([row,{...row,tp:0,fp:0}]);
  assert.equal(a.f1,2/3);
  assert.equal(a.fdr,0.5);
  assert.equal(a.duration,3);
  assert.equal(b.precision,null);
  assert.throws(()=>metrics([{...row,fp:-1}]));
  assert.throws(()=>metrics([]));
});
