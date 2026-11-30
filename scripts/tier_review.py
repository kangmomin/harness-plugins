#!/usr/bin/env python3
"""tier_review.py — Workflow Report 에서 검증 티어 판정의 원인과 결과를 모은다 (stdlib only, 읽기 전용).

사용법: tier_review.py --report-dir DIR [--report-dir DIR …] [--json]
  DIR 아래의 `*-report.md` 를 재귀로 읽고, frontmatter `tier` 나 `Verification Tier` 절이 있는 문서만 센다.
종료:   집계를 출력하면 exit 0. 폴더를 읽지 못하면 exit 2.
읽는 값: frontmatter `tier`·`escalated`·`regression_count`·`created`, 본문의 `티어 판정 기록` 줄,
        부록 B(상태 파일) `Verification Tier` 절의 `선언`·`C0`·`Plan 깊이` 줄. 형식이 다른 값은 `기록 없음` 으로 센다.
출력:   표 1 티어 — 규칙 버전과 유효 티어별 실행 수, 계산 티어, 선언이 계산보다 낮은 실행 수.
        표 2 원인 — 판정 원인(요소·금지 조건)마다 Plan 리뷰 1회차 APPROVE, 구현 뒤 수정 0건, 승격, 회귀.
        표 3 완화 — 적용된 완화마다 같은 열 (`티어 판정 기록` 줄이 있는 실행만).
        `n/m` 의 m 은 그 값이 기록된 실행 수다.
한계:   0건은 티어를 낮출 근거가 아니다 (검사가 잘 돌면 0건이다). 중단·BLOCKED 실행은 보고서가 없어서 빠진다.
        `티어 판정 기록` 줄이 없는 옛 보고서는 규칙 1로 세고 원인은 금지 조건만 읽는다. 절차: docs/workflow-ablation.md.
"""
import argparse
import json
import os
import re
import sys

TIERS = ("quick", "light", "standard")
RECORD = re.compile(r"^- \*\*티어 판정 기록\*\*:\s*(.+)$", re.M)
SECTION = re.compile(r"^#{2,4} Verification Tier[ \t]*\n(.*?)(?=^#{1,4} |\Z)", re.M | re.S)
COMPUTED = re.compile(r"^- (?:C0 \(\d\.\d\)|계산 티어):\s*(quick|light|standard)\b(.*)$", re.M)
PLAN_DEPTH = re.compile(r"^- Plan 깊이:\s*(quick|light|standard)\b([^\n]*)", re.M)
DECLARED = re.compile(r"^- 선언:\s*(.+)$", re.M)
ENVIRONMENT = set("④⑤⑥")
# Why: 보고서마다 금지 조건의 표기가 다르다. 원인 표가 한 행으로 모이게 고정 이름으로 바꾼다.
FORBIDDEN = (("스키마·마이그레이션", r"스키마|마이그레이션"), ("인증·인가", r"인증|암호화"), ("개인정보", r"개인정보"),
             ("결제·정산", r"결제|정산"), ("공유 미들웨어·DI", r"미들웨어|인터셉터|DI\b|공유 훅"),
             ("디자인 시스템·전역 계약", r"디자인 시스템|전역 레이아웃|전역 스토어"), ("Breaking change", r"Breaking"),
             ("외부 서비스 연동", r"외부 서비스 연동"))


def frontmatter(text):
    block = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    values = {}
    for line in (block.group(1).splitlines() if block else ()):
        pair = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not pair:
            continue
        try:
            values[pair.group(1)] = json.loads(pair.group(2))
        except ValueError:
            values[pair.group(1)] = pair.group(2).strip().strip("\"'")
    return values


def tier_of(value):
    word = re.match(r"\s*(quick|light|standard)\b", value) if isinstance(value, str) else None
    return word.group(1) if word else None


def cause_name(raw):
    for name, pattern in FORBIDDEN:
        if re.search(pattern, raw):
            return name
    return raw.strip()


def names(value):
    if value is None or "{" in value:
        return None
    return [] if value.strip() in ("없음", "-", "") else [part.strip() for part in value.split(",") if part.strip()]


def count(value):
    return int(value) if value is not None and value.isdigit() else None


def record_fields(line):
    found = {}
    for part in line.split(";"):
        part = part.strip()
        for key in ("규칙", "원인", "완화", "Plan 리뷰", "승격", "구현 뒤 수정"):
            if part.startswith(key + " "):
                found[key] = part[len(key):].strip()
    return found


def parse(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    meta = frontmatter(text)
    section = SECTION.search(text)
    if "tier" not in meta and not section:
        return None
    state = section.group(1) if section else ""
    computed = COMPUTED.search(state)
    depth = PLAN_DEPTH.search(state)
    declared = DECLARED.search(state)
    run = {"path": path, "created": meta.get("created"), "tier": tier_of(meta.get("tier")),
           "escalated": meta.get("escalated") if isinstance(meta.get("escalated"), bool) else None,
           "regression": meta.get("regression_count") if isinstance(meta.get("regression_count"), int) else None,
           "declared": (tier_of(declared.group(1)) or "none") if declared else None,
           "computed": computed.group(1) if computed else None, "row": None,
           "planDepth": depth.group(1) if depth else None, "planRow": None,
           "rules": 1, "causes": None, "relaxed": None, "planReviews": None, "planFirst": None,
           "promotions": None, "fixes": None}
    if computed:
        row = re.search(r"판정 #(\d)", computed.group(2))
        run["row"] = "#" + row.group(1) if row else None
    if depth:
        row = re.search(r"\bP#?(\d)\b", depth.group(2))
        run["planRow"] = "P" + row.group(1) if row else None
    record = RECORD.search(text)
    fields = record_fields(record.group(1)) if record else {}
    if fields:
        run["rules"] = count(fields.get("규칙")) or 2
        causes = names(fields.get("원인"))
        run["causes"] = None if causes is None else [cause_name(cause) for cause in causes]
        run["relaxed"] = names(fields.get("완화"))
        reviews = re.match(r"(\d+)회(?:\s+1회차\s+(APPROVE|CONCERN|REJECT))?", fields.get("Plan 리뷰", ""))
        if reviews:
            run["planReviews"], run["planFirst"] = int(reviews.group(1)), reviews.group(2)
        if "승격" in fields and "{" not in fields["승격"]:
            run["promotions"] = re.findall(r"[①②③④⑤⑥⑦]", fields["승격"])
        fixes = re.match(r"품질리뷰\s+(\S+)\s+E2E\s+(\S+)\s+Read-back\s+(\S+)", fields.get("구현 뒤 수정", ""))
        if fixes:
            run["fixes"] = {"quality": count(fixes.group(1)), "e2e": count(fixes.group(2)), "readback": count(fixes.group(3))}
    else:
        # Why: R0 줄은 소스 목록·계약도 담는다. `금지 조건` 뒤의 한 칸(다음 ` / ` 앞)만 본다.
        cells = re.findall(r"금지 조건([^\n]*?)(?= / |$)", state + "\n" + "\n".join(re.findall(r"^- \*\*검증 티어\*\*:.*$", text, re.M)), re.M)
        if cells:
            run["causes"] = sorted({name for cell in cells for name, pattern in FORBIDDEN if re.search(pattern, cell)})
    return run


def escalated(run):
    return bool(run["promotions"]) if run["promotions"] is not None else run["escalated"]


def ratio(runs, known, hit):
    recorded = [run for run in runs if known(run)]
    return "%d/%d" % (sum(1 for run in recorded if hit(run)), len(recorded))


def outcome(key, runs):
    fixes = lambda run: [value for value in (run["fixes"] or {}).values() if value is not None]
    return {"key": key, "runs": len(runs),
            "planFirstApprove": ratio(runs, lambda r: r["planFirst"] is not None, lambda r: r["planFirst"] == "APPROVE"),
            "noFixes": ratio(runs, lambda r: bool(fixes(r)), lambda r: sum(fixes(r)) == 0),
            "escalated": ratio(runs, lambda r: escalated(r) is not None, lambda r: escalated(r)),
            "environmentOnly": sum(1 for r in runs if r["promotions"] and set(r["promotions"]) <= ENVIRONMENT),
            "regressed": ratio(runs, lambda r: r["regression"] is not None, lambda r: r["regression"] >= 1)}


def grouped(runs, field):
    groups = {}
    for run in runs:
        for key in (run[field] or ["없음"]) if run[field] is not None else ["기록 없음"]:
            groups.setdefault(key, []).append(run)
    return [outcome(key, groups[key]) for key in sorted(groups, key=lambda key: (-len(groups[key]), key))]


def analyze(paths):
    runs = [run for run in (parse(path) for path in paths) if run]
    tiers = {}
    for run in runs:
        tiers.setdefault((run["rules"], run["tier"] or "기록 없음"), []).append(run)
    rank = TIERS.index
    table = [{"rules": rules, "tier": tier, "runs": len(group),
              "computed": {name: sum(1 for run in group if (run["computed"] or "기록 없음") == name) for name in TIERS + ("기록 없음",)},
              "declaredLower": sum(1 for run in group if run["declared"] in TIERS and run["computed"] in TIERS
                                   and rank(run["declared"]) < rank(run["computed"]))}
             for (rules, tier), group in sorted(tiers.items(), key=lambda item: (item[0][0], item[0][1]))]
    return {"runs": runs, "tiers": table, "causes": grouped(runs, "causes"),
            "relaxations": grouped([run for run in runs if run["rules"] >= 2], "relaxed")}


def render(result):
    out = ["## 티어 판정 기록 (%d개 실행)" % len(result["runs"]), "", "### 표 1. 티어", "",
           "| 규칙 | 유효 티어 | 실행 | 계산 quick | 계산 light | 계산 standard | 계산 기록 없음 | 선언 < 계산 |", "|---|---|---|---|---|---|---|---|"]
    for row in result["tiers"]:
        out.append("| %d | %s | %d | %s | %d |" % (row["rules"], row["tier"], row["runs"],
                                                  " | ".join(str(row["computed"][name]) for name in TIERS + ("기록 없음",)), row["declaredLower"]))
    for title, key, head in (("### 표 2. 원인", "causes", "원인"), ("### 표 3. 완화 (규칙 2 이상)", "relaxations", "완화")):
        out += ["", title, "", "| %s | 실행 | Plan 1회차 APPROVE | 구현 뒤 수정 0건 | 승격 | 그중 환경 승격만 | 회귀 1건 이상 |" % head, "|---|---|---|---|---|---|---|"]
        for row in result[key]:
            out.append("| %s | %d | %s | %s | %s | %d | %s |" % (row["key"].replace("|", "/"), row["runs"], row["planFirstApprove"],
                                                             row["noFixes"], row["escalated"], row["environmentOnly"], row["regressed"]))
    out += ["", "### 한계", "",
            "- `n/m` 의 m 은 그 값이 기록된 실행 수다. 환경 승격 = ④·⑤·⑥ 만 있는 실행.",
            "- 0건은 티어를 낮출 근거가 아니다 (검사가 잘 돌면 0건이다).",
            "- 중단·BLOCKED 실행은 보고서가 없어서 빠진다.",
            "- `티어 판정 기록` 줄이 없는 보고서는 규칙 1이고 원인은 금지 조건만 읽는다."]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report-dir", action="append", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    paths = []
    for directory in args.report_dir:
        if not os.path.isdir(directory):
            print("오류: 폴더를 읽지 못함: %s" % directory, file=sys.stderr)
            return 2
        for root, _, files in os.walk(directory):
            paths += [os.path.join(root, name) for name in files if name.endswith("-report.md")]
    try:
        result = analyze(sorted(set(paths)))
    except OSError as error:
        print("오류: %s" % error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
