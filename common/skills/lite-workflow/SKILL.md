---
name: lite-workflow
description: "작은 변경·새 시제품을 수용 기준 → 구현+테스트 → 리뷰 1회로 끝낸다. `/common:lite-workflow`로 직접 부를 때만 실행한다."
user-invocable: true
disable-model-invocation: true
allowed-tools: AskUserQuestion, Read, Write, Edit, Glob, Grep, Bash, Agent, Skill
argument-hint: "<작업 설명>"
---

> **Project Overrides**: 실행 전 `.claude/common/common.md`와 `.claude/common/skills/lite-workflow.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

# Lite Workflow — 가벼운 구현 경로

작은 변경이나 새 시제품을 **수용 기준 → 구현과 테스트 → 리뷰 1회**로 끝낸다.
`start-workflow`의 상태 파일·RUN 폴더·evidence 기록·Plan 루프·PR gate·티어는 없다. 그 보장이 필요하면 `/common:start-workflow`를 쓴다.
예외는 1개다: 프로젝트에 verify 스킬이 있으면 그 스킬의 증거 폴더에 실행 확인의 증거를 남긴다.

사용자가 `/common:lite-workflow`를 직접 입력할 때만 동작한다. 다른 스킬·override·규칙 파일은 Skill 도구로 이 스킬을 부를 수 없다.

**Language**: 유저와의 모든 대화는 한국어로 진행한다.

## Step 1: 준비

- git 저장소인지 확인하고 시작 HEAD를 기록한다. 커밋이 0개이면 `없음`으로 기록한다.
- git 저장소가 아니면 대화형은 "git init / 커밋 없이 진행"을 1회 묻는다. 비대화형은 커밋 없이 진행하고 보고에 `커밋: 없음(git 아님)`을 적는다.
- 검증 명령(build·lint·test)은 manifest에서만 찾는다: `package.json` scripts, `Makefile`, `go.mod`, `pyproject.toml`. 추측한 명령을 실행하지 않는다.
- 의존성 설치는 사용자에게 묻고 승인받은 뒤에만 한다.

## Step 2: 중단 조건 확인

요청이 아래 중 하나에 해당하는지 본다.

| 중단 조건 |
|----------|
| 스키마 변경 · 데이터 마이그레이션 |
| 인증 · 인가 · 암호화 · 개인정보 처리 |
| 결제 · 정산 |
| 공유 미들웨어 · DI · 디자인 시스템 · 전역 상태 계약 |
| Breaking change (API · Props 계약) |
| 외부 서비스 연동 변경 |

- 대화형: "lite로 계속 / `/common:start-workflow`로 전환"을 1회 묻는다. 계속이면 그 항목을 보고의 `수용 예외`에 적는다.
- 비대화형: 구현하지 않고 `BLOCKED:LITE_FORBIDDEN`과 해당 항목을 보고하고 끝낸다.
- 어느 경우에도 `start-workflow`를 자동으로 호출하지 않는다.

## Step 3: 수용 기준

1. MUST: [작업 계약과 실행 원칙](../start-workflow/references/execution-policy.md)을 Read한다. 권한 EC와 교차 EC 규칙을 적용한다.
2. 요청 원문을 `AC-nn`(정상 흐름)과 `EC-nn`(예외) 목록으로 출력한다. 파일은 만들지 않는다.
3. 원문으로 정할 수 없는 항목은 대화형이면 1회 질문하고, 비대화형이면 `[Assumption]`으로 적고 진행한다.

## Step 4: 구현과 테스트

- 메인 세션이 직접 구현한다. 구현용 서브에이전트를 쓰지 않는다.
- 관측 가능한 `AC`/`EC`마다 테스트를 쓰고 테스트 이름에 ID를 남긴다.
- 테스트로 볼 수 없는 항목은 `미검증`으로 둔다. 러너가 없으면 `미검증(러너 없음)`으로 둔다.
- 수용 기준에 없는 동작은 바꾸지 않는다.

## Step 5: 검증

- Step 1에서 찾은 명령을 실행한다. 실패하면 고치고 다시 실행한다. 수정은 최대 2회다. 그 뒤에도 실패하면 `FAIL`로 보고하고 통과로 바꾸지 않는다.
- `.claude/skills/verify-*/SKILL.md` 가 있으면 MUST: [실행 확인](../create-verify-skill/references/workflow-run.md)을 Read 하고 따른다. 없으면 건너뛴다.
- 실행 확인의 `실패` 는 이 Step 의 수정 한도(2회)를 같이 쓴다. 한도 뒤에도 `실패` 이면 `FAIL` 이다. 앱을 띄우는 횟수는 이 Step 에서 최대 3회다.
- `해당 기능 없음`·`미검증`·`지도 갱신 필요` 는 진행을 막지 않는다. 보고에 적는다.

## Step 6: 리뷰 1회

읽기 전용 서브에이전트 1개를 호출한다. Agent 도구가 없으면 `SKIPPED:NO_AGENT`로 기록한다.

- 주는 것: `AC`/`EC` 목록, 시작 HEAD부터의 diff 범위(커밋이 없으면 변경 파일 목록), Step 2의 중단 조건 표.
- 받는 것: 충족하지 못한 ID, 결함(파일:줄과 근거), diff가 중단 조건에 해당하는지.
- 미충족과 결함을 고친 뒤 Step 5를 1회 다시 실행한다. 리뷰를 다시 하지 않는다.
- 실행 확인은 리뷰 수정이 고른 기능의 근거 파일을 바꿨을 때만 1회 다시 한다.
- diff가 중단 조건에 해당하면 대화형은 Step 2와 같이 묻는다. 비대화형은 코드를 되돌리지 않고, 커밋하지 않고, `BLOCKED:LITE_FORBIDDEN`과 변경 파일 목록을 보고한다.

## Step 7: 마무리

- 브랜치 판정과 이름 규칙은 `/common:commit-push`의 Step 1을 따른다. push는 하지 않는다.
- 비대화형이면 브랜치 질문을 하지 않는다. 보호 브랜치이면 이름 규칙에 맞는 `feat/` 브랜치를 만들고 보고에 적는다.
- 커밋은 `/common:commit` 절차로 한다. PR은 만들지 않는다. 사용자가 원하면 `/common:commit-pr`을 안내한다.

## 출력 형식

```markdown
## 📋 lite-workflow: {작업명}
- **결과**: {DONE | FAIL | BLOCKED:{사유}}
- **수용 기준**: | ID | 내용 | 테스트 | 결과(통과·실패·미검증) |
- **검증**: {실행한 명령과 결과}
- **실행 확인**: {기능, 결과, 증거 폴더 | 해당 기능 없음 | 미검증(사유) | 지도 갱신 필요}
- **리뷰**: {고친 항목 N건 | SKIPPED:NO_AGENT}
- **수용 예외**: {Step 2·6에서 계속을 고른 중단 조건}
- **가정**: {`[Assumption]` 항목}
- **커밋**: {브랜치와 커밋 | 없음(사유)}
```

항목이 없으면 그 줄을 지운다. verify 스킬이 없으면 `실행 확인` 줄을 지운다.

## 상태 코드

| 코드 | 의미 |
|------|------|
| `DONE` | 검증 명령 통과와 리뷰 반영을 끝냄 |
| `FAIL` | 수정 2회 뒤에도 검증 명령 또는 실행 확인이 실패함 |
| `SKIPPED:NO_AGENT` | Agent 도구가 없어서 Step 6을 건너뜀 |
| `BLOCKED:LITE_FORBIDDEN` | 비대화형에서 중단 조건에 해당함 |
