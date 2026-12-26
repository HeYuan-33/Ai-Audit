// 旧报告的诊断信息只出现在 notes，按完整文件路径关联以区分同名文件。
export function coverage(files, notes = []) {
  const remaining = new Set(notes.filter(note => !/^静态分析完成 \d+\/\d+ 个文件，模型参与/.test(note)));
  const versions = new Map();
  const reasons = new Map();
  const failed = [];
  let model = 0, knowledge = 0;
  const rows = files.map(file => {
    const version = file.solc || "未知";
    const stats = versions.get(version) || { version, completed: 0, total: 0 };
    stats.total++;
    versions.set(version, stats);
    if (file.status === "completed") {
      stats.completed++;
      if (file.llm_used) model++;
      if (file.rag_used) knowledge++;
      return file;
    }
    const prefix = file.path + " · ";
    let reason = file.reason;
    for (const note of remaining) {
      if (note.startsWith(file.path + " 未完成，无法准备 solc ")) {
        reason ||= "编译器准备失败。";
      } else if (note.startsWith(prefix)) {
        const detail = note.slice(prefix.length).replace(/^solc \d+\.\d+\.\d+ · /, "");
        if (reason && !detail.includes(reason)) continue;
        reason ||= detail.replace(/^slither 未完成 · /, "");
      } else continue;
      remaining.delete(note);
      break;
    }
    reason ||= "报告未提供具体原因。";
    const key = reason.replace(/^第 \d+ 行，第 \d+ 列 · /, "")
      .replace(/^编译器未能读取导入文件.*$/, "编译器未能读取导入文件。");
    reasons.set(key, (reasons.get(key) || 0) + 1);
    const row = { ...file, reason, group: key };
    failed.push(row);
    return row;
  });
  const completed = files.length - failed.length;
  return {
    rows, failed, completed, model, knowledge, notes: [...remaining],
    versions: [...versions.values()], reasons: [...reasons].sort((a, b) => b[1] - a[1]),
    percent: files.length ? Math.round(completed / files.length * 1000) / 10 : 0,
  };
}

export function failureCsv(failed) {
  function quote(value) {
    const text = String(value ?? "");
    const safe = /^\s*[=+@-]/.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  }
  const rows = failed.map(file => [file.path, file.solc, file.group, file.reason]);
  return "\uFEFF" + [["文件", "目标 solc", "分类", "未完成原因"], ...rows]
    .map(row => row.map(quote).join(",")).join("\r\n");
}
