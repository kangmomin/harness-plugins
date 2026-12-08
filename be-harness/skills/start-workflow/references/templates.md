> 이 문서는 `start-workflow` 스킬의 Phase 5(상태 파일·라이브 노트 생성)와 Phase 12(최종 보고·md 아카이브)에서 로드된다. 단독 실행 금지.
> `{STATE_FILE}`, `{IMPL_NOTES}`, `{REPORT_DIR}`, `{WORK_REPORT}` 등 플레이스홀더 정의는 SKILL.md 본문을 따른다. `{REPORT_DIR}`은 run-lifecycle create/resume 출력값이며 profile에서 다시 읽지 않는다.

# 템플릿 모음

## Phase 5: 상태 파일 템플릿

Write tool로 `{STATE_FILE}`을 생성한다:

`RUN_ID`는 Pre-flight 결과를 사용한다. 신규 실행의 구현 직전에 `START_SHA`만 1회 수집하며, 재개 시 두 값과 기존 상태/노트를 보존한다:

```bash
START_SHA=$(git rev-parse HEAD 2>/dev/null || echo 없음)
```

```markdown
# Workflow State

## Run
- CWD: {CWD}
- MODE: be
- RUN_ID: {RUN_ID}
- RUN_DIR: {RUN_DIR}

## Flags
- MODE: be
- HARD_MODE: {true|false}
- PUBLISH_POLICY: {pr|push|local} — entry-contract.md의 유효값
- ROUTE_TARGET: {be|fe|mm|hd|fs} — entry-contract.md의 확정 경로
- TDD: {true|false}
- TIER: {quick|light|standard} — 유효 티어 (승격 시 이력 행과 같은 Edit로 갱신, 재개 기준)
- CODEX: {none|mix|max}
- CODEX_MODELS: {review={provider}/{model}@{effort},explore=…,judge=…,write=… | N/A} — 4슬롯 고정 순서·확정 effort(`-` = 키 생략), `CODEX: none`이면 `N/A` (`references/codex-mode.md` §2.1)
- REVIEW: plan={codex|gemini|claude},quality={codex|gemini|claude} — 공통 설정 resolve 결과 (`references/review-config.md` §1)
- STEPS: ocr={on|off},e2e={on|off},simplify={on|off}
- GEMINI_MODEL: {model | -} — `REVIEW`에 gemini가 있을 때만
- RUN_ID: {RUN_ID}
- START_SHA: {START_SHA}

## Spec
[작업 계약을 포함한 Technical Spec 전문 그대로 복사. 대상·기준·완료·승인 근거·미결 결정을 보존]

## Task Type
[생성/수정/검토/디버깅]

## Difficulty
[N]/10 — Phase 4.1 동결 (`CODEX_MODELS` `tiered` 입력)

## Verification Tier
- 선언: {quick|light|standard ({CLI|대화}) | 없음 | 무시됨(FS)}
- C0 (4.1): {quick|light|standard} — 판정 #{n}, A [a]/10, B [b]/10
- 승인 기준 R0 (4.4): 판정 #{n} / A·B 요소값 / 소스 {N}개 ({목록}) / 금지 조건 {해당 없음|{항목}} / 계약 {변경 없음|{요약}} / TDD {적용|SKIP:{사유}} / deferred_e2e {없음|{ID}} / 전략 {sequential|parallel-slices} / 선언 유지 사유 {없음|{원인}}
- 유효 티어: {quick|light|standard}
- Plan 깊이: {quick|light|standard} — P#{n}{, 선언 상한}{, 제외: {요소}←{금지 항목}} / 4.2 {3에이전트|1에이전트|SKIPPED:PLAN_PANEL|SKIPPED:PLAN_QUICK} / PLAN_MAX {3|2|0} {/ 변경: {4.1 값} → {최종} ({4.4 재판정|선언 변경|①})}
- 수용 예외: {없음 | {금지 항목} · {정규화 경로} · {행위·대상} · Plan v{N}, …}
- 근거: {요소별 밴드 요약 + risk_facts.py 출력 요약}
- 시작 커밋: {START_SHA}
- 축소 항목 (T 기준 — 4.2·4.3·PLAN_MAX는 `Plan 깊이` 줄): {light: QL_MAX 2 / 8.2 SKIP / 8.6 smoke / 8.8 SKIP | quick: 6.1·8.2·8.3·8.6·8.8 SKIP / QL_MAX 2 | 없음}

| 시점 | 트리거 | 근거 | 조치 | 의무 | 완료 |
|------|--------|------|------|------|------|
[승격 발생 시 append (`## Flags` `TIER`와 같은 Edit) — 예: `6.2 완료 직후` | `② C′ light (소스 5 > 3)` | `a.go, b.go, …` | `quick → light 전환` | `-` | `-`
/ `Phase 10 직전` | `⑦ C′ standard (금지 조건: DI wiring)` | `wire.go` | `standard 전환, 미재실행: 4.2` | `Phase 8 재진입` | `N`]

## Codex Runtime
- 상태: {active | fallback({global:{사유} | provider:{id}:{사유} | slot:{슬롯}:{사유}, …})} — 생성 시 `$CODEX_RUNTIME` 값 그대로 (`references/codex-mode.md` §7 직렬화). `CODEX: none`이면 `N/A`

| 호출 ID | 사용 종류 | 범위 | S0 | 핸들 |
|---------|----------|------|----|------|
[§5 쓰기 안전 `pending` 표 — Codex 쓰기 호출 dispatch 전에 행 기록, writer-safety.md의 실제 종료·결과 검증 후 해소. 재개 시 소유 job/PID 조회; 핸들 소실은 사망 증거가 아니며 불명 상태는 보존]

## Current Phase
Phase 5 - 자율 실행 시작 (agent: orchestrator, model: 현재 세션, effort: 현재 세션)

## Phase Assignments
| Phase | Agent | Model | Effort | Status |
|-------|-------|-------|--------|--------|
| 1 | orchestrator | 현재 세션 | 현재 세션 | DONE |
| 2 | orchestrator | 현재 세션 | 현재 세션 | DONE |
| 3 | orchestrator | 현재 세션 | 현재 세션 | DONE |
| 4 | review agents + orchestrator | 난이도 기준 | 난이도 기준 | DONE |
| 4.5 | orchestrator | 현재 세션 | 현재 세션 | DONE 또는 SKIPPED:NO_API_CHANGE (FE 이슈 결과는 `## API Contract`) |
| 5 | orchestrator | 현재 세션 | 현재 세션 | IN_PROGRESS |
| 6.1 | unit-test agent (Red) | 난이도 기준 | 난이도 기준 | PENDING |
| 6.2 | workflow-implementer/general-purpose | 난이도 기준 | 난이도 기준 | PENDING |
| 7 | orchestrator/build-fix agent | 난이도 기준 | 난이도 기준 | PENDING |
| 8 | quality agents | 난이도 기준 | 난이도 기준 | PENDING |
| 9 | doc-sync agent | 난이도 기준 | 난이도 기준 | PENDING |
| 10 | workflow-pr 또는 직접 push(--hard 모드) | 난이도 기준 | 난이도 기준 | PENDING |
| 12 | orchestrator | 현재 세션 | 현재 세션 | PENDING |

## Remaining Phases
- Phase 6.1: 테스트 우선 (Red)
- Phase 6.2: 구현 (Green)
- Phase 7: 빌드 체크
- Phase 8: 품질 루프
- Phase 9: 문서 동기화
- Phase 10: PR / Push
- Phase 12: 최종 보고

## Execution Strategy
[sequential/parallel-slices]

## Acceptance Criteria
[Spec의 정상 흐름 표(`AC-nn`)를 그대로 복사. 없으면 `없음`. Phase 6.1 테스트 근거의 일부다]

## Edge Cases
[Spec의 엣지 케이스 표를 **ID·참조 구현 열까지 그대로** 복사. Phase 8.6 커버리지 대조와 Phase 8.8 Diff 판정의 기준이므로 ID를 생략하거나 다시 매기지 않는다]

## Test Baseline
[Phase 5에서 수집. TDD SKIP 시 사유만 기록 — 예: `SKIPPED:NO_TEST_COMMAND`]

- 커밋: {SHA}   |   수집 Phase: 5 (자율 실행 진입 전)   |   **불변 — 이후 갱신하지 않는다**

| suite | 명령 | 러너 완주 | 통과 | 실패 | 실패 목록 (식별자 :: 정규화 시그니처) |
|-------|------|----------|------|------|--------------------------------------|
| unit | {testCommand} | Y | 142 | 2 | `example.com/app/user::TestFoo` :: `nil pointer` / `example.com/app/order::TestBar` :: `want 3 got 2` |

**Tombstone** (Spec이 승인한 테스트 이름 변경·삭제만 기록. 대조 시 매핑에만 쓰고 위 판정 데이터는 바꾸지 않는다):
- `{구 식별자}` → `{신 식별자}` 또는 `삭제({근거})`

## TDD Test Map
[Phase 6.1에서 기록. Phase 8 회귀 대조와 Phase 12 보고서의 기준]
> **Phase 8.8 read-back 에이전트에 이 표를 전달하지 않는다** — Spec 역추론으로 격리가 무너진다.

| Spec ID | 테스트 | 파일 | Red | Green |
|---------|--------|------|-----|-------|
| AC-01 | example.com/app/user::Test_Create_정상 | user_test.go:12 | red_assertion | PASS |
| EC-01 | example.com/app/user::Test_Create_중복이메일 | user_test.go:42 | already_satisfied | PASS |
| EC-02 | — | — | deferred_e2e | - |

## Quick Test Evidence
[quick + TDD 활성일 때만 Phase 6.2 직후 기록하고, 8.5 보완 테스트는 append. `## TDD Test Map`과 별개의 최상위 섹션이며 회귀 분류에 쓰지 않는다 (`references/verification-tier.md` §4.1). 재개 시 보존한다. 그 외 티어는 `해당 없음`]

| Spec ID | suite | 테스트 ID | 파일 |
|---------|-------|-----------|------|
| AC-01 | unit | example.com/app/user::Test_List_status필터 | user_test.go:30 |
| EC-09 | unit | example.com/app/user::Test_List_필터없음_기존결과동일 | user_test.go:58 |

## Plan
[확정된 Plan 전문 그대로 복사]

## Plan Verification Log
[Phase 4.3 검증 루프의 Iteration Diff Log — Phase 5 ①에서 복사]

## API Contract
[Phase 4.4 계약 승인·4.5 FE 이슈 결과 — Phase 5 ①에서 복사 (`references/api-contract.md` §5). API 작업이 아니면 `SKIPPED:NO_API_CHANGE` 한 줄]
- 계약 표: [사용자가 승인한 최종 표]
- 승인: [시각 | 수정 후 재승인 시각]
- FE 이슈: [DONE {URL} | SKIPPED:NO_EXTERNAL_CHANGE | SKIPPED:FRONTEND_REPO_EMPTY | SKIPPED:USER_DECLINED | SKIPPED:GH_UNAVAILABLE({오류 1줄})]
- FE 이슈 초안: [`{RUN_DIR}/fe-issue.md` 경로. 변경 없음이면 `-`]

## Readback Diff
[Phase 8.8 결과. Phase 8.8 실행 전에는 `미실행`, light면 `SKIPPED:TIER_LIGHT`, quick이면 `SKIPPED:TIER_QUICK`]

## Final Decisions
[Phase 12 ②·③에서 받은 유저 결정을 받는 즉시 append. 재개 시 기록된 항목은 다시 묻지 않는다]

| 항목 | 결정 | 시각 |
|------|------|------|

## Review Findings
[review-evidence.md 기준. 첫/보완 결과와 처분을 append하며 무응답은 unknown, 미반영을 오탐으로 세지 않는다]

| finding ID | review ID / 첫·보완 | 지적·file:line | 처분 | 근거·수정 commit·후속 issue | 확인 시점 |
|---|---|---|---|---|---|

## Artifacts
- scope-reviews: {시도별 scope.json·두 diff·검사 로그 경로 | 미수집}
- workflow-report: {아카이브 경로 | 미생성}
- e2e-report: {경로 | 없음 (SKIPPED:{사유}) | 미생성}

## Phase Results
[Phase 완료 시 아래 표에 행 append. `Status`는 상태 코드(8.2/8.3처럼 Phase Assignments에 개별 행이 없는 하위 단계도 여기에 기록).
`진단` 열은 발생 시에만 — `agent_retry({원인})` / `degraded_fallback({원인} / {축소 내용})` / `tier_escalated({트리거})` / `script_fallback({스크립트}:{사유})` / `codex_fallback({단계}:{사유})`, 없으면 `-`]

| Phase | Status | 결과 요약 | 진단 |
|-------|--------|----------|------|
```

`parallel-slices`인 경우 아래를 추가한다:

```markdown
## Slices
[Plan에서 정의한 Slice 정보 그대로 복사]
```

light·quick 티어: 생략 단계(`SKIPPED:TIER_LIGHT`·`SKIPPED:TIER_QUICK`)를 `Phase Results`·Phase Assignments에 미리 기록하지 않는다 — 승격으로 실행될 수 있으므로 해당 단계 도달 시점에 기록한다. 4.2·4.3의 `SKIPPED:PLAN_QUICK`과 4.2의 `SKIPPED:PLAN_PANEL`은 4.4 확정 뒤 이 상태 파일을 만들 때 기록한다.

## Phase 5: Implementation Notes 라이브 파일 초기화

상태 파일과 별개로 `{IMPL_NOTES}`를 Write tool로 생성한다. 신규 실행에서만 생성하며, 검증된 재개에서는 기존 파일을 덮어쓰지 않고 보존한다.

```markdown
# Implementation Notes — {작업 요약}

> 자율 실행 중 발생한 판단·편차·트레이드오프·미결 질문이 실시간으로 누적됩니다.
> 유저는 언제든 이 파일을 열어 비동기로 피드백할 수 있으며, Phase 12에서 Workflow Report 부록 C로 원문이 보존됩니다.

## 설계 결정
<!-- "- {Phase} | {file:line 또는 범위} — 선택: {택1} (대안: {택2}) — 근거: {1~2줄}" -->

## 편차
<!-- "- {Phase} | {file:line 또는 범위} — Spec: {원래 기대 동작} → 실제: {바뀐 동작} — 사유: {1~2줄}" — [Assumption] 보고와 1:1 대응 -->

## 트레이드오프
<!-- "- {Phase} | {결정} — 채택안: {A} / 기각안: {B,C} — 이유: {1~2줄}" -->

## 미결 질문
<!-- "- [ ] {Phase} | {질문} — 영향: {핵심 동작/주변 영향/판단 보류}" -->
```

> 4개 섹션 헤더(`## 설계 결정`, `## 편차`, `## 트레이드오프`, `## 미결 질문`)는 정확히 이 형태로 유지한다. Phase 12의 `workflow_archive.py`가 헤더 텍스트로 섹션을 검증하고, 오케스트레이터는 `## 미결 질문`만 읽어 보고서 상단에 표면화한다.

## Phase 12 실행 절차

> SKILL.md Phase 12의 "절차 요약" ①~④의 상세 규칙이다. 순서를 바꾸지 않는다.

1. **Workflow Report 초안 작성**: Phase 6~10 결과를 종합해 아래 템플릿(섹션 머리글 변경 금지)으로 `{WORK_REPORT}`를 Write tool로 작성하고, 최종 결정 반영 후 갱신한다. 최종 경로·파일명은 4의 스크립트가 정한다 — Claude는 `{REPORT_DIR}`(run-lifecycle 출력, 기본 `<doc root>/<project>/`) 아래에 직접 쓰지 않는다.
   표 복제 금지: §2는 2~3줄 + "상세: 부록 A", §4의 단계별 건수는 "부록 B `Phase Results`"로 대신한다. §3·§4.1·§8은 유저 결정 근거이므로 그대로 채운다.
   `{IMPL_NOTES}`는 `## 미결 질문` 섹션만 읽는다 — 1건 이상이면 보고서 최상단에 "사용자 확인 필요" 블록을 삽입한다 (다른 섹션은 읽지 않는다. 원문은 부록 C로 보존된다).
   채팅에는 `{WORK_REPORT}` 경로 + §1 + 유저 결정이 필요한 항목(4.1, 8, 미결 질문, `[Assumption]`)만 출력한다. 보고서 전문을 채팅에 복제하지 않는다.
2. **TDD 미해결 항목 처리** (보고서 4.1 섹션이 비어있지 않을 때만): 자율 실행 중 이연된 `BLOCKED:*`·`[TestConflict]`·`[Breaking]`·`cannot_compile`을 각각 제시하고 결정을 받는다.
   Phase 6~8에서 유저 질문이 금지되어 이연된 항목들이므로 **여기가 첫 결정 지점**이다.
   - 결정에 따른 수정이 필요하면 적용한 뒤 4의 재검증·commit/push 절차를 따른다. 승인 전에는 수정하지 않는다.
   - "이번 범위 외" 판단 항목은 보고서에 `보류`로 남긴다.
3. **Read-back Diff 처리** (Phase 8.8 판정이 `WARN`/`FAIL`일 때만): 보고서 8번 섹션의 각 항목을 유저에게 제시하고 결정을 받는다.
   - 결정에 따른 코드/Spec 수정이 필요하면 적용한 뒤 4의 재검증·commit/push 절차를 따른다. 유저가 승인하기 전에는 수정하지 않는다 (Spec 외 변경 금지 원칙).
   - 유저가 "이번 범위 외"로 판단한 항목은 보고서에 `보류`로 남기고 넘어간다.

   2·3의 각 결정은 받는 즉시 상태 파일 `## Final Decisions`에 한 줄 append한다 (항목 / 결정 / 시각). 컨텍스트 요약·재개 후에는 기록된 항목을 다시 묻지 않는다.
4. **재검증·반영 + 정리 + md 아카이브**: 먼저 `finalization.md`를 Read하여 승인 수정 → 관련 검증 → 기존 브랜치 commit/push → 보고서 갱신을 완료한다. 미해결 항목이 없을 때만 상태를 마감하고 아래 "md 아카이브"를 실행한다.
   기본은 상태 파일과 라이브 노트를 **보관**. 사용자가 정리를 요청한 경우에만 `rm -f {STATE_FILE} {IMPL_NOTES} {WORK_REPORT}`.
   아카이브 산출물(`*-workflow-report.md`, `*-e2e-report.md`)은 자동 삭제하지 않는다.

## Phase 12: md 아카이브

`{WORK_REPORT}`(슬림 보고서)에 실행 요약·상태 파일 전문·Implementation Notes를 부록으로 붙여 `{REPORT_DIR}`에 md 1개로 영구 저장한다. Claude 토큰을 쓰지 않는 결정적 단계이므로 스크립트가 수행한다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_archive.py" report \
  --src "{WORK_REPORT}" --state "{STATE_FILE}" --run-id "{RUN_ID}" --results "{RESULTS_FILE}" --impl-notes "{IMPL_NOTES}" \
  --report-dir "{REPORT_DIR}" --task "{task-name-kebab}" --start-sha "{START_SHA}" \
  --require-headings "1. 작업 요약,2. 구현 내역,3. 요구사항 대응,4. 품질 루프 결과,5. 문서 동기화,8. Read-back Diff,9. 축소 실행 내역"
```

- `task-name-kebab`: Phase 5 브랜치명 또는 Spec 제목을 kebab-case로 (스크립트가 다시 슬러그화한다). `START_SHA`가 `없음`이면 `--start-sha`를 생략한다.
- 출력 파일: `{REPORT_DIR}/{YYYYMMDD}-{task}-{RUN_ID}-workflow-report.md` — frontmatter(`title / type: report / tags / status: active / created / updated` + 파싱 가능 시 `run_id / tier / escalated / regression_count / touched_paths`) + 보고서 본문 + `## 부록 A: 실행 요약`(시작/종료 SHA·Flags·티어·승격 이력·최종 테스트/E2E 판정·미결 질문 수·커밋 목록) + `## 부록 B: 상태 파일 전문`(헤딩 1단계 강등) + `## 부록 C: Implementation Notes`(원문 verbatim).
  같은 `RUN_ID`의 파일이 이미 있으면(재시도) 재생성하지 않고 그 경로를 출력한다.
- stdout 두 줄 `경로: …` / `상태: OK|DEGRADED({사유})`. `경로`를 `## Artifacts`의 `workflow-report`에 기록하고 채팅에 출력한다.
  `DEGRADED`(머리글 누락·impl-notes 섹션 누락 등)면 파일은 생성된 것이므로 `Phase Results` 12행 진단에 `script_fallback(workflow_archive:{사유})`만 기록한다.
- 스크립트 실패 시 원문·RESULTS_FILE을 실행 디렉터리에 그대로 보관하고 경로와 실패 이유를 보고한다. 영구 보고서 경로로 수동 결합/덮어쓰기 폴백을 하지 않는다. 진단 `script_fallback(workflow_archive:exit {code})`.

## Phase 12: Workflow Report 템플릿

```markdown
## Workflow Report

### 1. 작업 요약
- **작업 유형**: [생성/수정/검토/디버깅]
- **난이도**: [N]/10 (산정) → [M]/10 (체감)
- **검증 티어**: [{T} (선언 {D|없음}, 계산 {C0}) | {이전} → {최종} ({트리거}, 미재실행: {목록})] · Plan 깊이 {P | 구 상태면 `-`}
- **티어 판정 기록**: 규칙 2; 원인 {요소·금지 조건 이름, 쉼표 구분 | 없음}; 완화 {없음 | 구조, 외부연동, 개인정보, Plan깊이 중 적용된 것}; Plan 리뷰 {N}회 1회차 {APPROVE|CONCERN|REJECT|-}; 승격 {없음 | ①…⑦}; 구현 뒤 수정 품질리뷰 {n|-} E2E {n|-} Read-back {n|-}
- **Codex 모드**: [none | mix | max] · 모델: [기본 | {CODEX_MODELS}]{ · runtime: fallback({항목}, …)}
- **리뷰·단계**: 리뷰: {REVIEW} · 단계: {STEPS}{ · gemini: fallback({사유})}
- **PR**: [PR URL]
- **API 계약·FE 이슈**: [승인 {N}건 · FE 이슈 {URL | `SKIPPED:*` — 초안 `{RUN_DIR}/fe-issue.md`, 수동 등록 안내} | `SKIPPED:NO_API_CHANGE`]

### 2. 구현 내역
- **변경 파일 / 커밋**: [N]개 / [M]개 — 목록은 부록 A
- **핵심 로직**: [2~3줄 요약]

### 3. 요구사항 대응
| ID | 케이스 | 대응 방법 | Unit | E2E | Read-back |
|----|--------|----------|------|-----|-----------|
| AC-01 | [정상 흐름] | [대응] | PASS | PASS | 일치 |
| EC-01 | [케이스] | [대응] | PASS | PASS | 일치 |
| EC-02 | [케이스] | [대응] | deferred_e2e | `UNCOVERED:{사유}` | A 검증 누락 |

- `Unit` 열: Phase 6.1 TDD Test Map의 Green 결과 또는 진단 분류. quick이면 `## Quick Test Evidence`의 테스트와 최신 suite 결과(PASS 증거 확인), R0가 수용한 deferred_e2e는 `미검증(E2E 이연)`. TDD SKIP이면 `-`
- `E2E` 열: Phase 8.6 리포트의 해당 ID 판정. 미실행이면 `-`
- `Read-back` 열: Phase 8.8 Diff 유형(A~E) 또는 `일치`. Phase 8.8이 SKIP이면 `-`

### 4. 품질 루프 결과
- **Scope**: 최초 판정 [값/미판정] / 보완 [N]회 / 최종 [값] / evidence_complete [true/false] / 부족 [항목/없음]. finding 처분은 부록 Review Findings에 기록하며 최초 작업·재검토·미확인 분모를 구분한다.
- **루프**: [N]회 (상한 `{QL_MAX}`) / 수정 [M]건 — 단계별 건수·상태는 부록 B `Phase Results`
- **미적용 제안**: simplify [N]건 — [file:line 요약, 최대 10건 | 없음 | SKIPPED:{사유}] (8.2는 보고 전용이다. 적용하려면 `/be-harness:simplify-loop`를 직접 실행한다)
- **E2E**: 실행 수준 [smoke | full | full(smoke 미적용: {사유})] / 종료 [DONE | BLOCKED:* | SKIPPED:*] / 리포트 [경로 | 없음]

**테스트 판정**: [PASS/WARN/FAIL] — regression [n]건 / new_red [n]건 / flaky [n]건 / pre_existing [n]건(범위 밖)

### 4.1 TDD 미해결 항목 (유저 결정 필요)
> TDD가 SKIP이거나 미해결 항목이 없으면 "없음"으로 적고 이 섹션을 비운다.

| 유형 | 항목 | 상세 | 필요한 결정 |
|------|------|------|------------|
| `BLOCKED:TEST_NOT_GREEN` | 품질 루프 상한(`{QL_MAX}`회) 후에도 테스트 미통과 | [실패 목록] | 추가 수정 / 범위 제외 |
| `BLOCKED:NO_VALID_RED` | 유효 Red를 만들지 못함 | [사유] | 테스트 재작성 / TDD 없이 유지 |
| `BLOCKED:REGRESSION_AT_RED` | 테스트 추가만으로 기존 동작이 깨짐 | [테스트명] | 원인 조사 / 기존 테스트 수정 승인 |
| `[TestConflict]` | Spec 조항이 모호해 판정 보류 | [테스트 ↔ 조항] | Spec 확정 |
| `[Breaking]` | 기존 테스트의 기대 동작을 변경함 | [테스트명, 변경 내용] | 호환성 검토 |
| `cannot_compile` | 3회 시도 후 되돌린 테스트 | [Spec ID] | 수동 작성 / 범위 제외 |

**Read-back 판정**: [PASS/WARN/FAIL | SKIPPED:TIER_*] — A [n]건 / C [n]건 / E [n]건 (소스: 테스트 파일 / E2E 리포트 / 구현 코드)

### 5. 문서 동기화
- API 문서 동기화: [Y/N/SKIPPED, 요약]

### 8. Read-back Diff (유저 결정 필요)
> Phase 8.8이 SKIP이거나 판정이 PASS면 "없음"으로 적고 이 섹션을 비운다.

| 유형 | 항목 | Spec | 실제 보장 | 참조 구현 | 필요한 결정 |
|------|------|------|----------|----------|------------|
| C 기대값 불일치 | 중복 리뷰 (EC-05) | 400 | 409 | `order_handler.go:88` → 409 | 어느 쪽으로 통일할지 |
| A 검증 누락 | 일일 5회 제한 (EC-07) | 429 | 검증 없음 | - | 테스트 추가 / 범위 제외 |
| B Spec 밖 | body 길이 2000자 제한 | 없음 | 400 반환 | - | Spec에 반영 / 제거 |
| E 컨벤션 이탈 | `now == startAt` (EC-02) | 예정 | 예정 | `promotion.go:41` → 진행중 | 기존 컨벤션 따를지 |
| D 해석 불가 | `assert.Eventually` (`x_test.go:103`) | - | 불명 | - | 의도 확인 |

### 9. 축소 실행 내역
> `agent_retry`·`degraded_fallback`·`tier_escalated`·`script_fallback`·`codex_fallback`·`SKIPPED:BUDGET_PRESERVED`·`SKIPPED:AGENT_DIED`가 한 건도 없으면 "없음"으로 적고 이 섹션을 비운다.
> `Status`는 상태 코드, `진단`은 진단 분류 — 두 어휘를 한 열에 섞지 않는다 (`docs/skill-authoring.md` §5).

| Phase | Status | 진단 | 원인·축소 내용 | 재실행 권장 |
|-------|--------|------|---------------|------------|
| 8.4 | DONE | `degraded_fallback` | 세션 한계 사망 ×2 — 오케스트레이터 직접 scope 검토 (독립성 상실) | Y — `scope-reviewer` 재실행 |
| 9 | SKIPPED:BUDGET_PRESERVED | - | 검증 예산 보존 | Y — 문서 동기화 별도 실행 |
| 8 | DONE | `tier_escalated(②)` | 재판정 C′ standard (A 파일 수 9 = 높음) — light → standard, 4.2는 light로 실행 | N |
```

`티어 판정 기록` 줄: `-` = 그 단계를 실행하지 않음. 수정 = 그 단계의 지적으로 프로덕션 코드를 고친 건수. 원인 = 계산 티어를 정한 판정표 요소와 금지 조건의 이름(`references/verification-tier.md` §2의 표기 그대로). 완화 = 이 실행의 판정에 쓰인 것(구조: 구조·범위 요소 허용 / 외부연동·개인정보: 금지 조건 정의의 제외 / Plan깊이: 금지 조건인데 P light). 품질리뷰 = convention lint·scope 리뷰 (simplify 후보는 고치지 않으므로 세지 않는다). 판정 의견은 적지 않는다 — `scripts/tier_review.py`가 이 줄을 모은다.
