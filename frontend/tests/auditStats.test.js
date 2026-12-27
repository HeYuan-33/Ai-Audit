import test from "node:test";
import assert from "node:assert/strict";
import { projectCsv, progress, projectRows, reportScope } from "../src/auditStats.js";

const now = new Date(2026,1,3,12);
const r = {id:1, project:"A",contract:"File.sol",time:+now,findings:[{severity:"high"}]};
const old = {...r,id:2,time:+new Date(2026,0,27,23,59)};
const other = {...r,id:3,project:"B",time:+new Date(2026,0,28)};

test("按项目和文件取范围内的最新报告，日期以本地零点为界，示例不纳入",()=>{
  const rows=[old,other,r,{...r,contract:"demo",demo:true}];
  assert.deepEqual(reportScope(rows,{},now),[r,other]);
  assert.deepEqual(reportScope(rows,{latest:false},now),[r,other,old]);
  assert.deepEqual(reportScope(rows,{latest:false,days:7},now),[r,other]);
  assert.deepEqual(reportScope(rows,{project:"A"},now),[r]);
  assert.equal(rows[0],old);
});

test("统计待处理等级、状态、修复率和部分报告，不混入提示及优化",()=>{
  const findings=["critical","high","high","low","medium","high","informational","optimization"].map(severity=>({severity}));
  const data=progress([{...r,findings,status:"partial",decisions:{1:"fixed",2:"dismissed",3:"repairing",4:"verifying",5:"confirmed",6:"confirmed"}}]);
  assert.equal(data.open,4);
  assert.equal(data.urgent,2);
  assert.equal(data.rate,1/4);
  assert.equal(data.states.pending,1);
  assert.equal(data.states.dismissed,1);
  assert.equal(data.incomplete,1);
  assert.equal(progress([r]).rate,null);
});

test("项目按紧急程度排序，导出仅含汇总，转义公式及引号",()=>{
  const rows=projectRows([{...other,decisions:{0:"fixed"}},{...r,project:'=abc,"def"',report_markdown:"私密报告内容"}]);
  assert.equal(rows[0].urgent,1);
  const text=projectCsv(rows,"近七天","全部报告");
  assert.ok(text.startsWith("\uFEFF"));
  assert.ok(text.includes('"\u0027=abc,""def"""'));
  assert.ok(!text.includes("私密报告内容"));
  assert.match(text,/100%/);
});
