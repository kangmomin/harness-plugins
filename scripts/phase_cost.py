#!/usr/bin/env python3
"""phase_cost.py — Claude Code 세션 로그에서 start-workflow 의 Phase·에이전트별 토큰을 집계한다 (stdlib only, 읽기 전용).

사용법: phase_cost.py <session.jsonl> [<session.jsonl> …] [--json]
  같은 폴더의 `<session-id>/subagents/agent-*.jsonl` 과 `agent-*.meta.json` 을 함께 읽는다.
종료:   집계를 출력하면 exit 0. 파일을 읽지 못하면 exit 2.
출력:   세션마다 표 3개와 한계.
  표 1 에이전트 — 에이전트마다 1행 (dispatch 시점의 main 칸, agentType, description, Phase 표시, 배정·실행 model/effort, 요청 수, 토큰).
    배정 = Agent 도구 호출에 넣은 `model`·`effort` 인자. 실행 = 에이전트 로그의 assistant 행에 기록된 값. 없는 쪽은 `-`.
  표 2 main 칸 — main 요청을 `{mode}:{phase}` 칸으로 나눈다. Phase 표시 전은 `pre`.
  표 3 도구 사용 — 종류별 호출 수와 결과 크기(bytes). `skills/` 문서는 문서별·방법별(read, bash, body)로 센다.
  합계 — 에이전트 인자와 Phase 표시의 수. 분모 = main 이 직접 부른 에이전트 중 main 칸이 `pre` 가 아닌 것.
한계:   main 의 Phase 귀속은 근사값이다. USD 는 계산하지 않는다.
        Claude 밖 모델(Codex 등)의 토큰과 assistant 행이 없는 요청(compaction 등)은 로그에 없다.
        로그에 `cost-state` 행이 있으면 그 누적값과의 차이와 로그가 덮는 비율을 함께 출력한다.
        절차: docs/workflow-ablation.md.
"""
import argparse
import glob
import json
import os
import re
import sys

FIELDS = (("input", "input_tokens"), ("output", "output_tokens"),
          ("cacheRead", "cache_read_input_tokens"), ("cacheWrite", "cache_creation_input_tokens"))
COST_FIELDS = (("input", "inputTokens"), ("output", "outputTokens"),
               ("cacheRead", "cacheReadInputTokens"), ("cacheWrite", "cacheCreationInputTokens"))
STATE_FILE = "workflow-state.md"
RUN_CALL = re.compile(r"workflow_run\.py\S*\s+(create|resume)\b")
RUN_MODE = re.compile(r"--mode[\s=]+(\w+)")
AGENT_PHASE = re.compile(r"현재 Phase:\s*(?:Phase\s+)?([\w.]+)")
# Why: common/hooks/register.tsx 의 DESCRIPTION_PHASE 와 같은 규칙이다. 스킬 규칙대로 시작에 고정하고, ASCII 로 읽어 `Phase 8.4리뷰` 를 8.4 로 읽는다.
DESCRIPTION_PHASE = re.compile(r"\s*Phase\s+(\d[\w.+]*|[AV]\d+)", re.ASCII)
STATE_HEADING = re.compile(r"## Current Phase\s+(?:Phase\s+)?([\w.]+)")
STATE_LINE = re.compile(r"Phase\s+([\w.]+)\s+-\s")
SKILL_DOC = re.compile(r"(?:skills/[\w.-]+/)?(?:references/[\w.-]+|SKILL)\.md")
SKILL_BODY = re.compile(r"Base directory for this skill:\s*(\S+)")
READ_COMMANDS = re.compile(r"(?:^|[\s;&|(])(?:cat|sed|grep|head|tail|awk|less)\s")
AGENT_TOOLS = ("Agent", "Task")


def rows(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def blocks(row):
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [block for block in content or [] if isinstance(block, dict)]


def text_of(content):
    if isinstance(content, str):
        return content
    parts = content if isinstance(content, list) else []
    return "".join(part.get("text", "") for part in parts if isinstance(part, dict) and isinstance(part.get("text"), str))


def zero():
    return {name: 0 for name, _ in FIELDS}


def add(into, tokens):
    for name, _ in FIELDS:
        into[name] += tokens[name]


def request_key(row):
    return (row.get("message") or {}).get("id") or row.get("requestId") or row.get("uuid")


def clean(phase):
    return phase.rstrip(".")


def pair_text(model, effort):
    return "/".join(value.replace("|", "/") if isinstance(value, str) and value else "-" for value in (model, effort))


def state_phase(text):
    heading = STATE_HEADING.search(text)
    if heading:
        return clean(heading.group(1))
    # Why: 상태 갱신은 replace(old, new) 꼴이 많다. 새 값이 뒤에 온다.
    lines = STATE_LINE.findall(text)
    return clean(lines[-1]) if lines else None


def new_text(name, tool_input):
    if name == "Edit":
        return str(tool_input.get("new_string", ""))
    if name == "Write":
        return str(tool_input.get("content", ""))
    return str(tool_input.get("command", ""))


def plugin_doc(path):
    """`…/{plugin}[/{version}]/skills/{name}/…md` → `{plugin}/skills/{name}/…md`. be·fe·common 의 같은 스킬 이름을 나눈다."""
    head, _, tail = path.partition("/skills/")
    parts = [part for part in head.split("/") if part]
    plugin = parts[-1] if parts else ""
    if re.fullmatch(r"[\d.]+", plugin) and len(parts) > 1:
        plugin = parts[-2]
    return "%s/skills/%s" % (plugin, tail) if plugin else "skills/" + tail


def classify(name, tool_input):
    """도구 호출 1개의 종류와 문서 이름. 종류: skills-doc, state, results, agent, other:{name}."""
    if name == "Read":
        path = str(tool_input.get("file_path", ""))
        if "/skills/" in path and SKILL_DOC.search(path):
            return "skills-doc", "read", [plugin_doc(path)]
    if name == "Bash":
        command = str(tool_input.get("command", ""))
        found = sorted(set(SKILL_DOC.findall(command)))
        if found and READ_COMMANDS.search(command):
            return "skills-doc", "bash", found
        if STATE_FILE in command:
            return "state", "", []
        if "workflow_results.py" in command:
            return "results", "", []
    if name in ("Edit", "Write") and STATE_FILE in str(tool_input.get("file_path", "")):
        return "state", "", []
    if name in AGENT_TOOLS:
        return "agent", "", []
    return "other:" + name, "", []


class Usage:
    """요청 묶음마다 필드별 최댓값을 쓴다. 같은 요청의 뒤 행은 0일 수 있다."""

    def __init__(self):
        self.requests = {}
        self.bucket_of = {}
        self.ran = {}

    def see(self, row, bucket):
        usage = (row.get("message") or {}).get("usage")
        key = request_key(row)
        if not isinstance(usage, dict) or key is None:
            return
        self.bucket_of.setdefault(key, bucket)
        model = row["message"].get("model")
        # Why: `<synthetic>` 행은 모델 요청이 아니다 (호스트가 만든 오류·중단 응답).
        if isinstance(model, str) and model and model != "<synthetic>":
            self.ran.setdefault(key, (model[len("claude-"):] if model.startswith("claude-") else model, row.get("effort")))
        current = self.requests.setdefault(key, zero())
        for name, field in FIELDS:
            value = usage.get(field)
            if isinstance(value, (int, float)) and value > current[name]:
                current[name] = value

    def by_bucket(self):
        result = {}
        for key, tokens in self.requests.items():
            entry = result.setdefault(self.bucket_of[key], {"requests": 0, "tokens": zero()})
            entry["requests"] += 1
            add(entry["tokens"], tokens)
        return result

    def total(self):
        total = zero()
        for tokens in self.requests.values():
            add(total, tokens)
        return total

    def ran_text(self):
        counts = {}
        for pair in self.ran.values():
            counts[pair] = counts.get(pair, 0) + 1
        ordered = sorted(counts, key=lambda pair: (-counts[pair], pair_text(*pair)))
        return "+".join(pair_text(*pair) for pair in ordered) or "-"


class Tools:
    def __init__(self):
        self.pending = {}
        self.table = {}
        self.asked = {}

    def entry(self, side, kind, doc, method):
        return self.table.setdefault((side, kind, doc, method), {"calls": 0, "bytes": 0})

    def call(self, side, block):
        kind, method, docs = classify(block.get("name", ""), block.get("input") or {})
        doc = "+".join(docs)
        self.entry(side, kind, doc, method)["calls"] += 1
        if isinstance(block.get("id"), str):
            self.pending[block["id"]] = (side, kind, doc, method)
            if block.get("name") in AGENT_TOOLS:
                # Why: meta.json 의 model 은 인자를 안 넣어도 상속한 모델 ID 로 채워진다. 배정 값은 도구 인자에서만 읽는다.
                self.asked[block["id"]] = pair_text((block.get("input") or {}).get("model"), (block.get("input") or {}).get("effort"))

    def result(self, block):
        key = self.pending.pop(str(block.get("tool_use_id", "")), None)
        if key:
            self.table[key]["bytes"] += len(text_of(block.get("content")).encode("utf-8"))

    def body(self, side, text):
        found = SKILL_BODY.search(text)
        if not found:
            return
        entry = self.entry(side, "skills-doc", plugin_doc(found.group(1).rstrip("/") + "/SKILL.md"), "body")
        entry["calls"] += 1
        entry["bytes"] += len(text.encode("utf-8"))


def scan_main(path, tools):
    """main 로그를 순서대로 읽는다. 반환: usage, Agent 호출 id → (main 칸, 순서), cost-state."""
    usage, dispatched, cost = Usage(), {}, None
    mode, runs, phase, order = "", {}, "pre", 0
    for row in rows(path):
        kind = row.get("type")
        if kind == "cost-state" and isinstance(row.get("modelUsage"), dict):
            cost = row["modelUsage"]
        if kind == "user":
            for block in blocks(row):
                if block.get("type") == "tool_result":
                    tools.result(block)
                elif row.get("isMeta") and block.get("type") == "text":
                    tools.body("main", block.get("text", ""))
            continue
        if kind != "assistant":
            continue
        bucket = "%s:%s" % (mode, phase) if mode else phase
        # Why: 요청은 그 요청이 시작될 때의 칸에 넣는다. 이 요청의 도구 호출은 다음 요청부터 칸을 바꾼다.
        usage.see(row, bucket)
        for block in blocks(row):
            if block.get("type") != "tool_use":
                continue
            name, tool_input = block.get("name", ""), block.get("input") or {}
            tools.call("main", block)
            if name in AGENT_TOOLS:
                order += 1
                found = AGENT_PHASE.search(str(tool_input.get("prompt", "")))
                if found and mode:
                    phase = clean(found.group(1))
                    bucket = "%s:%s" % (mode, phase)
                dispatched[block.get("id")] = (bucket, order)
                continue
            text = new_text(name, tool_input)
            run = RUN_CALL.search(text) if name == "Bash" else None
            if run and run.group(1) == "resume" and mode:
                continue
            if run:
                found = RUN_MODE.search(text)
                base = found.group(1) if found else "wf"
                runs[base] = runs.get(base, 0) + 1
                # Why: 한 세션에서 be 다음 fe 를 실행하면 같은 번호(8)의 뜻이 다르다.
                mode = base if runs[base] == 1 else "%s#%d" % (base, runs[base])
                phase = "pre"
            elif mode and STATE_FILE in json.dumps(tool_input, ensure_ascii=False):
                phase = state_phase(text) or phase
    return usage, dispatched, cost


def scan_agent(path, tools):
    usage, prompt, uses = Usage(), None, set()
    for row in rows(path):
        kind = row.get("type")
        if kind == "user":
            if prompt is None and not usage.requests:
                prompt = text_of((row.get("message") or {}).get("content"))
            for block in blocks(row):
                if block.get("type") == "tool_result":
                    tools.result(block)
        elif kind == "assistant":
            usage.see(row, "agent")
            for block in blocks(row):
                if block.get("type") == "tool_use":
                    tools.call("sub", block)
                    uses.add(block.get("id"))
    found = AGENT_PHASE.search(prompt or "")
    return usage, clean(found.group(1)) if found else "-", uses


def analyze(path):
    tools = Tools()
    main, dispatched, cost = scan_main(path, tools)
    agents, owner = [], {}
    for log in sorted(glob.glob(os.path.join(path[:-len(".jsonl")], "subagents", "agent-*.jsonl"))):
        meta = {}
        try:
            with open(log[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as handle:
                meta = json.load(handle)
        except (OSError, ValueError):
            pass
        usage, phase, uses = scan_agent(log, tools)
        # Why: main 칸 전환(scan_main)에는 쓰지 않는다. 다른 스킬의 `Phase 3 …` description 이 main 칸을 바꾸지 않게 한다.
        found = DESCRIPTION_PHASE.match(meta.get("description") or "") if phase == "-" else None
        if found:
            phase = clean(found.group(1))
        agent = {"id": os.path.basename(log)[len("agent-"):-len(".jsonl")], "toolUseId": meta.get("toolUseId"),
                 "agentType": meta.get("agentType") or "-", "description": meta.get("description") or "-",
                 "phase": phase, "assigned": "-/-", "ran": usage.ran_text(),
                 "requests": len(usage.requests), "tokens": usage.total()}
        agents.append(agent)
        for use in uses:
            owner[use] = agent
    for agent in agents:
        agent["assigned"] = tools.asked.get(agent["toolUseId"], "-/-")
        # Why: depth 2 에이전트의 호출은 main 로그에 없다. 부모 에이전트의 칸과 Phase 를 쓴다.
        seen, parent = set(), agent
        while parent["toolUseId"] not in dispatched and parent["toolUseId"] in owner and id(parent) not in seen:
            seen.add(id(parent))
            parent = owner[parent["toolUseId"]]
            if agent["phase"] == "-":
                agent["phase"] = parent["phase"]
        agent["bucket"], agent["order"] = dispatched.get(parent["toolUseId"], ("-", 0))
    last = len(agents) + 1
    agents.sort(key=lambda agent: (agent["order"] or last, agent["id"]))

    # Why: main 이 직접 부른 에이전트는 부모의 Phase 를 받지 않는다. 여기서 `phase` 는 자기 프롬프트·description 의 값이다.
    counted = [agent for agent in agents if agent["toolUseId"] in dispatched and agent["bucket"] != "pre"]
    agent_args = {"agents": len(counted),
                  "model": sum(not agent["assigned"].startswith("-/") for agent in counted),
                  "effort": sum(not agent["assigned"].endswith("/-") for agent in counted),
                  "phase": sum(agent["phase"] != "-" for agent in counted)}

    sub_total = zero()
    for agent in agents:
        add(sub_total, agent["tokens"])
    total = main.total()
    add(total, sub_total)
    grand = sum(total.values())
    main_buckets = main.by_bucket()
    # Why: `pre` 는 워크플로우 밖이다. `{mode}:pre` 는 상태 파일이 생기기 전(Phase 1~4)이라 main 을 Phase 로 나눌 수 없다.
    outside = sum(sum(entry["tokens"].values()) for bucket, entry in main_buckets.items() if bucket == "pre")
    outside += sum(sum(agent["tokens"].values()) for agent in agents if agent["bucket"] == "pre")
    lost = sum(sum(entry["tokens"].values()) for bucket, entry in main_buckets.items() if bucket.endswith(":pre"))
    lost += sum(sum(agent["tokens"].values()) for agent in agents if agent["bucket"] == "-")
    result = {
        "session": os.path.basename(path), "agents": agents,
        "main": [{"bucket": bucket, **entry} for bucket, entry in main_buckets.items()],
        "tools": [{"side": side, "kind": kind, "doc": doc, "method": method, **entry}
                  for (side, kind, doc, method), entry in sorted(tools.table.items())],
        "total": {"main": main.total(), "sub": sub_total, "all": total}, "mainRan": main.ran_text(),
        "outsideWorkflowShare": round(outside / grand, 4) if grand else 0.0,
        "unattributedShare": round(lost / grand, 4) if grand else 0.0,
        "agentArgs": agent_args, "costStateDiff": None, "costStateCoverage": None,
    }
    if cost:
        diff, coverage = {}, {}
        for name, field in COST_FIELDS:
            recorded = sum(model.get(field) or 0 for model in cost.values() if isinstance(model, dict))
            diff[name] = recorded - total[name]
            coverage[name] = round(total[name] / recorded, 4) if recorded else None
        result["costStateDiff"], result["costStateCoverage"] = diff, coverage
    return result


def numbers(tokens):
    return " | ".join("%d" % tokens[name] for name, _ in FIELDS)


def render(result):
    grand = sum(result["total"]["all"].values()) or 1

    def share(tokens):
        return "%.1f%%" % (100.0 * sum(tokens.values()) / grand)

    heads = " | ".join(name for name, _ in FIELDS)
    out = ["## %s" % result["session"], "",
           "### 표 1. 에이전트", "",
           "| # | main 칸 | agentType | description | Phase | 배정 | 실행 | 요청 | %s | 비율 |" % heads,
           "|---|---|---|---|---|---|---|---|" + "---|" * (len(FIELDS) + 1)]
    for agent in result["agents"]:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %d | %s | %s |" % (
            agent["order"] or "-", agent["bucket"], agent["agentType"], agent["description"].replace("|", "/"),
            agent["phase"], agent["assigned"], agent["ran"], agent["requests"], numbers(agent["tokens"]), share(agent["tokens"])))
    out += ["", "### 표 2. main 칸 (근사값)", "",
            "| 칸 | 요청 | %s | 비율 |" % heads, "|---|---|" + "---|" * (len(FIELDS) + 1)]
    for entry in result["main"]:
        out.append("| %s | %d | %s | %s |" % (entry["bucket"], entry["requests"], numbers(entry["tokens"]), share(entry["tokens"])))
    out += ["", "### 표 3. 도구 사용", "", "| side | 종류 | 문서 | 방법 | 호출 | 결과 bytes |", "|---|---|---|---|---|---|"]
    for entry in result["tools"]:
        out.append("| %s | %s | %s | %s | %d | %d |" % (
            entry["side"], entry["kind"], entry["doc"] or "-", entry["method"] or "-", entry["calls"], entry["bytes"]))
    out += ["", "### 합계와 한계", "",
            "- main: %s" % numbers(result["total"]["main"]),
            "- sub: %s" % numbers(result["total"]["sub"]),
            "- 열 순서: %s" % heads,
            "- main 실행 model/effort: %s" % result["mainRan"],
            "- 워크플로우 밖 비율(`pre`): %.1f%%" % (100.0 * result["outsideWorkflowShare"]),
            "- Phase 로 나누지 못한 비율(main `{mode}:pre`, 에이전트 `-`): %.1f%%" % (100.0 * result["unattributedShare"]),
            "- 에이전트 인자(main 이 직접 부른 에이전트, `pre` 칸 제외): model %(model)d/%(agents)d · effort %(effort)d/%(agents)d" % result["agentArgs"],
            "- Phase 표시가 있는 에이전트: %(phase)d/%(agents)d" % result["agentArgs"]]
    if result["costStateDiff"] is not None:
        covered = " | ".join("-" if value is None else "%.0f%%" % (100.0 * value)
                             for value in (result["costStateCoverage"][name] for name, _ in FIELDS))
        out += ["- `cost-state` − 로그 합: %s" % numbers(result["costStateDiff"]),
                "- 로그가 덮는 비율(`cost-state` 대비): %s" % covered]
    out += ["- main 의 Phase 귀속은 근사값이다. USD 는 계산하지 않는다.",
            "- 로그에 없는 것: Claude 밖 모델(Codex 등)의 토큰, assistant 행이 없는 요청(compaction 등).", ""]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sessions", nargs="+", metavar="session.jsonl")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    results = []
    for path in args.sessions:
        if not path.endswith(".jsonl") or not os.path.isfile(path):
            print("phase_cost error: 세션 로그가 아닙니다: %s" % path, file=sys.stderr)
            return 2
        results.append(analyze(path))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print("\n".join(render(result) for result in results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
