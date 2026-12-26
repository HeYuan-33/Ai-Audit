export async function historyRequest(base, token, method = "GET", suffix = "", body) {
  const response = await fetch(base + "/history" + suffix, {
    method, cache: "no-store", signal: AbortSignal.timeout(30000),
    headers: { Authorization: "Bearer " + token, ...(body && {"Content-Type": "application/json"}) },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) {
    const error = new Error("历史记录请求失败");
    error.status = response.status;
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

export async function fetchHistory(base, token, active) {
  const records = [];
  let before;
  do {
    const data = await historyRequest(base, token, "GET", before ? "?before=" + before : "");
    if (!active()) return [];
    records.push(...data.items.map(item => ({...item, synced:true})));
    before = data.next;
  } while (before);
  return records;
}

export function mergeReports(current, remote, atStart = []) {
  // 刷新时以账户数据为准，同时保留请求期间本页新建、修改和删除的记录。
  const previous = new Map(atStart.map(r => [r.id, r]));
  const byId = new Map(remote.map(r => [r.id, r]));
  for (const r of current) {
    const old = previous.get(r.id);
    previous.delete(r.id);
    if (r.synced ? old !== r : !byId.has(r.id)) byId.set(r.id, r);
  }
  for (const id of previous.keys()) byId.delete(id);
  return [...byId.values()].sort((a,b) => b.time - a.time);
}

export function updateLegacy(key, id, updated) {
  const records = JSON.parse(localStorage.getItem(key) || "[]");
  const next = updated ? records.map(r => r.id === id ? updated : r) : records.filter(r => r.id !== id);
  localStorage.setItem(key, JSON.stringify(next));
}
