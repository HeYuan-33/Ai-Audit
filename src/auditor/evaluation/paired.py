"""根据人工核实的合约级正、负标签，计算两种模式的配对检出率和误报率。"""

import argparse
import csv
import json
from pathlib import Path


def summarize(path: Path) -> dict:
    modes = ("static", "enhanced")
    totals = {key: dict(tp=0, fp=0, tn=0, fn=0) for key in modes}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for line, row in enumerate(csv.DictReader(stream), 2):
            sample = (row.get("sample_id") or "").strip()
            if not sample or sample in seen:
                raise ValueError(f"第 {line} 行样本编号为空或重复")
            if any(row.get(key) not in ("0", "1") for key in ("label", *modes)):
                raise ValueError(f"第 {line} 行缺少配对结果，标签和两组预测均须为 0 或 1")
            seen.add(sample)
            for mode in modes:
                correct = row[mode] == row["label"]
                cell = ("t" if correct else "f") + ("p" if row[mode] == "1" else "n")
                totals[mode][cell] += 1
    for counts in totals.values():
        positives = counts["tp"] + counts["fn"]
        negatives = counts["fp"] + counts["tn"]
        if not positives or not negatives:
            raise ValueError("计算检出率和误报率需要同时提供已确认的正样本与负样本。")
        counts["recall"] = counts["tp"] / positives
        counts["fpr"] = counts["fp"] / negatives
    return {"samples": len(seen), **totals}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.csv), indent=2))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
