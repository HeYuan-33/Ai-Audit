import { ruleFor } from "./findingText.js";

const clean = value => typeof value === "string" ? value.trim() : "";
const chinese = text => /[\u3400-\u9fff]/.test(text.replace(/[^\s()]*\.sol\b/gi, ""));
const short = text => (text.match(/[。！？]/g) || []).length < 2;
const paragraph = (...parts) => [...new Set(parts.filter(Boolean))].join("\n\n");

export function categoryOf(f) {
  const name = clean(f.display_category) || clean(f.vulnerability_type);
  return chinese(name) ? name : ruleFor(f)?.name || (name ? "其他检查（" + name + "）" : "未分类");
}

// 只摘录工具明确标出的名称和位置，不根据行号推断执行顺序。
function subject(title) {
  return title.match(/^(?:Reentrancy in |Function |Variable |Parameter |Local variable |State variable )?([a-zA-Z_$][\w$]*(?:\.[\w$]+)+)(?=\(|\s|$)/i)?.[1] || "";
}

function reportContext(f, name) {
  const location = clean(f.location_ref);
  const source = f.sources?.join("、") || "原报告";
  const object = name ? "标记了 " + name : "记录了这项检查";
  const sentences = [source + (location ? " 在 " + location + " " : " ") + object + "。"];
  const sections = [
    [/^External calls?(?: allowing reentrancy)?:/i, "外部调用"],
    [/^State variables written after the call\(s\):/i, "调用后的状态写入"],
    [/^Balance read before the call:/i, "调用前的余额读取"],
    [/^Possible stale balance used after the call/i, "调用后使用先前余额的判断"],
    [/^Event\(s\) emitted after/i, "调用后的事件记录"],
  ];
  const groups = new Map();
  let current;
  for (const line of clean(f.description).split(/\r?\n/)) {
    if (!line.trim()) continue;
    if (!line.trim().startsWith("-")) {
      current = sections.find(([pattern]) => pattern.test(line.trim()))?.[1];
      continue;
    }
    const ref = current && line.match(/([^/\\()\s]+\.sol)#(\d+(?:-\d+)?)\)/);
    if (ref) {
      if (!groups.has(current)) groups.set(current, new Set());
      groups.get(current).add(ref[1] + " 第 " + ref[2] + " 行");
    }
  }
  for (const [label, refs] of groups) {
    sentences.push(label + "涉及 " + [...refs].slice(0, 3).join("、") + (refs.size > 3 ? "等位置" : "") + "。");
  }
  return sentences.join("");
}

export function findingDetails(f) {
  const rule = ruleFor(f);
  const rawTitle = clean(f.title);
  const name = subject(rawTitle);
  const category = categoryOf(f);
  const label = rule && (f.vulnerability_type?.startsWith("reentrancy") || !chinese(clean(f.display_category)))
    ? rule.name : category;
  const english = [];
  function original(key) {
    const value = clean(f[key]);
    if (!value || chinese(value)) return value;
    if (!(key === "title" && clean(f.description).startsWith(value))) english.push(value);
    return "";
  }
  let title = original("title") || (name ? name + " 的" : "") + label;
  if (!chinese(rawTitle) && !name && f.location_ref) title += " · " + f.location_ref;
  let summary = original("summary");
  let description = original("description");
  let impact = original("impact");
  let recommendation = original("recommendation");
  if (!summary && chinese(rawTitle) && title.length > 24) {
    const split = title.search(/[，；。]/);
    if (split >= 8 && split < title.length - 1) {
      summary = title;
      title = title.slice(0, split);
    }
  }
  if (!impact) {
    const sentences = description.split(/(?<=[。！？])\s*|\n+/).filter(Boolean);
    const start = sentences.findIndex((s, i) => i > 0 &&
      /^(?:影响|潜在影响|可能后果)[：:]|(?:可能导致|从而|导致|造成|使得|因此|进而|以致|直到)/.test(s));
    if (start > 0) {
      description = sentences.slice(0, start).join("\n");
      impact = sentences.slice(start).join("\n").replace(/^(?:影响|潜在影响|可能后果)[：:]\s*/, "");
    }
  }
  if (summary === category + " · " + f.location_ref) summary = "";
  if (!summary && description && description !== title) {
    const first = description.match(/^(.{8,100}?[。！？])\s*(.+)$/s);
    if (first && first[1] !== title) {
      summary = first[1];
      description = first[2];
    }
  }
  if (!summary) summary = rule?.summary || (description && description !== title
    ? description : "报告将此项归为" + label + "。需要结合对应代码及业务约束判断它的实际含义。");
  if (description === summary) description = "";
  if (!description || short(description)) {
    const explanation = rule?.description || "应对照该位置的输入条件、处理过程和预期结果核实报告中的判断。仅凭规则名称和文件位置，无法确定具体原因。";
    description = paragraph(description || reportContext(f, name), explanation);
  }
  if (!impact || /^原?报告未单独说明影响/.test(impact)) {
    impact = rule?.impact || "现有记录没有说明哪些用户、数据或操作会受到影响。需要补充相关业务条件和实际结果，才能判断影响范围。";
  }
  if (!recommendation) recommendation = rule?.recommendation || "核对原始记录和对应业务要求，明确预期行为。补充能够验证预期结果的测试，再根据核对结果决定修改范围。";
  return { title, summary, description, impact, recommendation, originalText: paragraph(...english) };
}
