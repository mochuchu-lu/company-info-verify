#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一社会信用代码（USCC）校验工具，依据 GB 32100-2015。

两层检查：
  硬校验 — 长度 18 位、字符集合规（不含 I/O/S/V/Z）、校验位正确。不通过即 valid=false。
  软校验 — 结构启发式，识别"校验位合法但明显是编的"代码（如 123456789012345678）。

用法：
    python verify_uscc.py 91310115MA1K2A3B4C
    python verify_uscc.py --file codes.txt
    python verify_uscc.py --file data.csv --column 统一社会信用代码
    cat codes.txt | python verify_uscc.py --stdin

输出：每行一条 JSON，字段 code / valid / suspect / reason / warnings。
退出码：全部干净为 0；存在不通过或可疑为 1；参数错误为 2。
"""

import argparse
import csv
import json
import sys

CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"  # 31 位，不含 I O S V Z
WEIGHTS = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
# 登记管理部门代码：1 机构编制 2 外交 3 司法行政 4 文化 5 民政
# 6 旅游 7 宗教 8 工会 9 工商 A 军委改革和编制办 N 农业 Y 其他
DEPT_CODES = set("123456789ANY")


def hard_check(code: str):
    """返回 (是否通过, 说明)。"""
    if code is None:
        return False, "空值"
    if not code:
        return False, "空值"
    if len(code) != 18:
        return False, f"长度 {len(code)}，应为 18 位"
    bad = [c for c in code if c not in CHARSET]
    if bad:
        return False, f"含非法字符 {'/'.join(sorted(set(bad)))}（I/O/S/V/Z 不用于信用代码）"

    total = sum(WEIGHTS[i] * CHARSET.index(code[i]) for i in range(17))
    expect = CHARSET[(31 - total % 31) % 31]
    if code[17] != expect:
        return False, f"校验位不符，应为 {expect}"
    return True, "通过"


def soft_check(code: str):
    """结构启发式，返回告警列表。空列表表示未见异常。"""
    warns = []

    if code[0] not in DEPT_CODES:
        warns.append(f"首位登记管理部门码 {code[0]} 不在常见取值内")

    if code[2:8] == "000000":
        warns.append("行政区划码段全为 0")

    if len(set(code[8:17])) == 1:
        warns.append("主体标识码为同一字符重复")

    if len(set(code)) == 1:
        warns.append("18 位完全相同")

    if code.isdigit():
        diffs = {(int(code[i + 1]) - int(code[i])) % 10 for i in range(17)}
        if len(diffs) == 1 and diffs.pop() in (1, 9):
            warns.append("整体为连续递增或递减数字串，疑似伪造")

    return warns


def check(code):
    """返回结果字典。"""
    raw = "" if code is None else str(code).strip()
    norm = raw.upper().replace(" ", "").replace("\u3000", "")

    ok, reason = hard_check(norm)
    if not ok:
        return {"code": raw, "valid": False, "suspect": False,
                "reason": reason, "warnings": []}

    warns = soft_check(norm)
    return {
        "code": raw,
        "valid": True,
        "suspect": bool(warns),
        "reason": "格式合法但结构可疑" if warns else "通过",
        "warnings": warns,
    }


def iter_codes(args):
    if args.code:
        for c in args.code:
            yield c
    if args.file:
        with open(args.file, "r", encoding="utf-8-sig", newline="") as f:
            if args.file.lower().endswith(".csv") and args.column:
                reader = csv.DictReader(f)
                if args.column not in (reader.fieldnames or []):
                    sys.exit(json.dumps(
                        {"error": f"未找到列 {args.column}，现有列：{reader.fieldnames}"},
                        ensure_ascii=False))
                for row in reader:
                    yield row.get(args.column, "")
            else:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        yield line
    if args.stdin:
        for line in sys.stdin:
            line = line.strip()
            if line:
                yield line


def main():
    p = argparse.ArgumentParser(description="GB 32100-2015 统一社会信用代码校验")
    p.add_argument("code", nargs="*", help="一个或多个待校验代码")
    p.add_argument("--file", help="批量文件（.txt 每行一个，或 .csv 配合 --column）")
    p.add_argument("--column", help="CSV 中代码所在列名")
    p.add_argument("--stdin", action="store_true", help="从标准输入读取")
    args = p.parse_args()

    codes = list(iter_codes(args))
    if not codes:
        p.print_help()
        sys.exit(2)

    clean = True
    for c in codes:
        r = check(c)
        if not r["valid"] or r["suspect"]:
            clean = False
        print(json.dumps(r, ensure_ascii=False))
    sys.exit(0 if clean else 1)


if __name__ == "__main__":
    main()
