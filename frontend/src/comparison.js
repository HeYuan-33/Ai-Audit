// 保留两份报告各自的原始下标，详情和人工复核状态都要从对应报告读取。
export function compareFindings(baseline, current) {
  const key = f => JSON.stringify([f.vulnerability_type, f.location_ref]);
  const buckets = new Map();
  baseline.forEach((f, index) => {
    const id = key(f);
    if (!buckets.has(id)) buckets.set(id, []);
    buckets.get(id).push(index);
  });

  const rows = current.map((_, after) => ({ before: null, after }));
  // 同一位置可能有多条警告。先匹配同标题，避免改名的条目抢占其他条目的对应项。
  for (const row of rows) {
    const f = current[row.after];
    const candidates = buckets.get(key(f));
    const match = candidates?.findIndex(i => baseline[i].title === f.title);
    if (match >= 0) row.before = candidates.splice(match, 1)[0];
  }
  const added = [], kept = [];
  for (const row of rows) {
    row.before ??= buckets.get(key(current[row.after]))?.shift() ?? null;
    if (row.before === null) added.push(row);
    else kept.push(row);
  }
  const missing = [...buckets.values()].flat().sort((a, b) => a - b)
    .map(before => ({ before, after: null }));
  return [["新增", added], ["本次未出现", missing], ["两次均有", kept]];
}
