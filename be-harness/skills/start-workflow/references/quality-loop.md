> 최종 수정으로 검증 트리가 바뀌면 [최종 트리와 검증 재사용](finalization.md#최종-트리와-검증-재사용)의 재검증 예외를 적용한다. Read-back 격리와 기존 반복 상한은 유지한다.

> 이 문서는 `start-workflow` 스킬의 Phase 8(품질 루프)에서 로드된다. 단독 실행 금지.
> `{STATE_FILE}`, `{buildCommand}` 등 플레이스홀더 정의는 SKILL.md 본문을 따른다.
> 각 프롬프트의 "남은 Phase" 목록은 예시다 — 실제 값은 상태 파일 `Remaining Phases` 기준으로 치환한다 (예: `--reflect` 미지정 시 Phase 11 제외).
> `## Flags`의 `CODEX: max`면 읽기 전용 단계(8.2 simplify 스캐너 · 8.4)는 Codex `judge` 슬롯, 8.8 Read-back 복원은 `explore` 슬롯, 수정 단계(8.5 · 8.7)는 `write` 슬롯으로 위임하고 러너(8.6)에는 §8 포인터 1줄을 추가한다 — 매핑·호출 계약: `references/codex-mode.md`.
> `subagent_type: Plan` 에이전트(8.8 Read-back)는 호스트가 타입을 거부하면 `general-purpose`로 바꾸고, 사망 재시도도 `general-purpose`로 실행한다 (`references/codex-mode.md` §6).

# Phase 8: 품질 루프 상세 (검사 → 통합 수정 → 순차 실행 → Read-back)

일반 위임에는 [작업 계약과 실행 원칙](execution-policy.md)의 인계 항목·정책 경로를 포함한다. Phase 8.8에는 기존 소스 전용 입력만 준다. 필수 검증 완료 후 추가 반복은 새 근거·미검증 가설·수정 영향이 있을 때만 수행하고, 미해결 실패·티어 승격·수정 후 재검증은 기존 종료 규칙대로 처리한다.

루프 구조·상한·판정은 SKILL.md 본문이 canonical이다. 이 문서는 각 단계의 실행 상세와 에이전트 프롬프트를 정의한다.
티어별 축소·승격 규칙은 `references/verification-tier.md`가 canonical이다 — light·quick에서 달라지는 단계는 각 절에 **light:**·**quick:** 으로 표기한다.

Phase 8.1·8.3~8.7은 **루프 안**에서 최대 `{QL_MAX}`회(standard 3 / light 2 / quick 2) 반복되고, Phase 8.2(simplify 스캔)와 8.8은 **루프가 종료된 뒤 1회만** 실행된다.
Phase 8 재진입(승격 ⑦)과 finalization 재검증의 결과 이벤트는 루프 회차와 무관하게 kind별 기존 최대 iteration + 1로 기록한다 (`result-contract.md` — 같은 키 중복 거부, 최신 = 최대 iteration).

## Batch A: 검사 (Phase 8.1 → 8.3 → 8.4)

[review-evidence.md](review-evidence.md)의 회차별 scope artifact를 준비한 뒤 아래 순서로 실행한다.

1. 8.1을 먼저 실행한다 (Bash 직접, 회귀 대조까지).
2. 8.3 convention lint를 8.1과 다른 Bash 호출 1개로 실행한다 (에이전트 아님).
3. 그 뒤 8.4 scope-reviewer를 호출한다.
4. 8.1이 실패해도 2·3을 실행한다. 8.1이 끝나지 못하면(타임아웃·중단) 검사 근거의 완주 칸에 N과 사유를 적고 호출하며, 보완 때는 8.1을 새 로그 경로로 다시 실행한 결과를 전달한다.
5. 승격 ③으로 티어가 바뀌어도 이 iteration의 8.3 실행 여부는 iteration을 시작한 티어를 따른다.

Batch A의 scope 수집에는 `--ocr`를 붙이지 않는다. OCR 보조 입력은 받는 판단자 직전에만 수집한다: 루프 뒤 8.2 simplify 스캔 직전(아래 "Phase 8.2")과 오버레이 품질 리뷰 직전(이 문서 끝). 모든 서브 에이전트는 **이슈 목록만 반환하며 파일을 수정하지 않는다**.
파일 수정은 Phase 8.5(통합 수정)에서 일괄 처리하여 에이전트 간 파일 편집 경합을 제거한다.

> 만약 에이전트가 파일을 수정했다면 해당 변경을 **무시**하고 이슈 목록만 채택한다 (통합 수정 시 기준 상태에서 다시 편집).

### Phase 8.1: 빌드 + lint + 테스트 — Bash로 직접 실행 (에이전트 아님)

BUILD_LOG·LINT_LOG·UNIT_LOG는 Batch A에서 새로 만든 `{RUN_DIR}/scope-{REVIEW_ATTEMPT}` 안의 `build.log`·`lint.log`·`unit.log` 절대 경로다. REVIEW_ATTEMPT는 RUN 전체에서 증가하므로 QL 재진입의 iteration 초기화로 이전 로그를 덮지 않는다. 같은 명령을 재실행할 때도 새 미사용 로그 경로를 배정한다.

```bash
{buildCommand} > "{BUILD_LOG}" 2>&1; BUILD_EXIT=$?
{lintCommand} > "{LINT_LOG}" 2>&1; LINT_EXIT=$?
{testCommand} > "{UNIT_LOG}" 2>&1; TEST_EXIT=$?
```

명령별로 설정된 것만 실행하고 비어 있는 명령은 해당 검사의 SKIPPED:PROFILE_EMPTY로 기록한다. 각 exit·완주·로그·tested_tree를 Batch A 결과에 수집한다. 자동 errexit에 의해 실패 로그 수집이 생략되지 않게 실행하며 파일 수정은 없다.
lint는 결정적 검사다. `LINT_EXIT ≠ 0`이면 로그를 8.5의 lint 이슈로 넘긴다. lint 결과는 루프 종료 조건에 넣지 않는다 (Phase 7 빌드 게이트에도 넣지 않는다 — lint 실패로 워크플로우를 멈추지 않고 8.5가 수정한다). `Phase Results` 8.1 행에 lint exit·로그 경로를 함께 기록한다.

**회귀 대조 (TDD 활성 시)**: 테스트 출력을 `assets/test_failures.py`로 파싱해 `{STATE_FILE}`의 `## Test Baseline`과 대조한다. 상세 절차·폴백은 `references/tdd.md`의 "Phase 8: 회귀 대조".

```bash
# 위에서 실행한 unit 로그를 파싱한다. 테스트를 다시 실행하지 않는다.
python3 ${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/test_failures.py --runner auto --exit-code "$TEST_EXIT" --suite unit --baseline {STATE_FILE} "{UNIT_LOG}"
```

| # | 조건 | 분류 |
|---|------|------|
| 1 | `## TDD Test Map`에 등재된 테스트의 실패 | `new_red` |
| 2 | baseline에 동일 식별자 + **동일** 시그니처 | `pre_existing` |
| 3 | baseline에 동일 식별자 + **다른** 시그니처 | `regression` |
| 4 | baseline에 없는 식별자의 실패 | `regression` |
| 5 | 3·4 판정 전 1회 재실행, 결과가 뒤집히면 | `flaky` |

Phase 8.5에 전달하는 이슈 순서는 `regression` → `new_red` 다. `pre_existing`은 **이번 범위 밖이므로 전달하지 않고 보고만** 한다.
TDD가 SKIP된 경우 분류 없이 전체 실패 로그를 수집한다.

**quick 종료 증거 게이트** (`## Quick Test Evidence`가 있으면 — 승격 후에도 유지): 회귀 대조와 별도로 UNIT_LOG에서 `## Quick Test Evidence`의 suite=unit 행마다 정확 ID의 PASS 줄을 확인한다(UNIT_LOG에서 실패했지만 같은 트리 재실행 로그에서 PASS로 명시돼 `flaky`인 ID는 그 줄을 증거로 인정 — WARN). 미출력 · SKIP/pending/todo · 시작만 출력 · 같은 ID 선언 2개 이상 · PASS/SKIP 혼재, 또는 필수 ID의 Evidence 누락이면 이번 unit 결과를 `INCONCLUSIVE`로 기록한다 (`verification-tier.md` §4.1 — 승격 ③의 판정 불가가 아니다). Evidence 테스트의 실패 자체는 위 표 4행(`regression`)으로 분류된다.

**승격 ③** (T < standard): `regression` ≥ 1, 또는 판정 불가(러너 완주 N / `UNPARSED` 잔존을 오케스트레이터도 분류하지 못함) → 종료 조건 평가 전에 standard 전환(`{QL_MAX}` = 3 복원), 이 iteration의 8.6부터 full E2E, 루프 후 8.8 실행 (`verification-tier.md` §5).

### Phase 8.3: Convention lint — Bash로 직접 실행 (에이전트 아님)

8.1 바로 뒤에 아래 명령 3개를 **8.1과 다른 Bash 호출 1개**로 실행한다 (Bash 도구 timeout 360000ms — 8.1의 타임아웃으로 함께 사라지지 않게 한다). LLM은 컨벤션을 판정하지 않는다. 판정·처분 표의 정본은 `/be-harness:convention-check`의 `--lint-only` 절이다.
CONV_FACTS_LOG·CONV_COMMENTS_LOG·CONV_LINT_LOG는 8.1과 같은 `{RUN_DIR}/scope-{REVIEW_ATTEMPT}` 안의 `convention-facts.json`·`convention-comments.json`·`convention-lint.log` 절대 경로다.

```bash
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/convention_facts.py" --scope "{SCOPE_FILE}" --checks new-dependency,sql-in-literal > "{CONV_FACTS_LOG}" 2>&1; FACTS_EXIT=$?
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/check_new_comments.py" --scope "{SCOPE_FILE}" --json > "{CONV_COMMENTS_LOG}" 2>&1; COMMENTS_EXIT=$?
HARNESS_START_SHA="{START_SHA}" python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain be --cwd "{CWD}" --key conventionLintCommand --timeout 300 > "{CONV_LINT_LOG}" 2>&1; CONV_LINT_EXIT=$?
```

| 결과 | 처리 |
|------|------|
| `convention_facts.py` exit 0 | `findings`의 `SQL_PATTERN` → 8.5. `NEW_DEPENDENCY`·`unchecked_manifests`·`skipped_checks` → 보고만 (위반이 있어도 exit는 0이다 — `findings`로 판정한다) |
| `convention_facts.py` exit 2 | `BLOCKED:CONVENTION_FACTS`를 8.3 행 진단에 적고 계속한다. 위반 0건으로 바꾸지 않는다 |
| `check_new_comments.py` exit 1 | `COMMENT_STYLE` findings → 8.5 |
| `check_new_comments.py` exit 2 | `BLOCKED:COMMENT_CHECK`를 8.3 행 진단에 적고 계속한다 |
| `profile.py run` 마지막 줄 JSON `status: FAIL` | 로그에 scope `paths`의 파일이 있으면 8.5. 없으면 `pre_existing`으로 적고 8.5에 넘기지 않는다 |
| `status: SKIPPED` | 규칙 lint 부분만 `SKIPPED:PROFILE_EMPTY` (내장 스크립트 결과는 그대로 쓴다) |
| `TIMEOUT` · exit 2 · 128+ · JSON 없음 | 8.5에 넘기지 않고 원문을 보고한다 |
| Bash 호출이 끝나지 못함 | 8.3 행에 "판정 불가(사유)"를 적고 다음 iteration에서 다시 실행한다. 마지막 iteration이면 보고에 미검증으로 남긴다 |

`run` JSON의 `diagnostics`(`INVALID_GLOBAL_PROFILE`·`GLOBAL_IGNORED_KEYS` 등)는 8.3 행에 적는다. convention lint 결과는 8.1 lint처럼 루프 종료 조건에 넣지 않는다. `kind:lint` 이벤트는 기록하지 않는다 (8.1 lint 결과와 섞지 않는다). `Phase Results` 8.3 행에 수정 대상·보고만 건수와 로그 경로를 적는다.

**quick (8.3 = `SKIPPED:TIER_QUICK`)**: 실행하지 않는다. Batch A는 8.1 뒤에 8.4를 실행한다.

### Phase 8.4: Scope Review

[review-evidence.md](review-evidence.md)를 먼저 읽고 실제 scope.json·두 diff·검사 로그를 전달한다. Batch A 전 writer 종료 후 수집하며, 8.4는 8.1 뒤에 호출한다. 그래도 근거가 빠지면 PARTIAL로 보존하고 같은 독립 리뷰어가 보완한다. 근거 미완료는 PASS나 부모 대체 검토로 닫지 않는다.

```
Agent tool:
  subagent_type: be-harness:scope-reviewer
  model: [리뷰 범위 기준 선택]
  effort: [리뷰 범위 기준 선택]
  prompt: |
    상태 파일 `{STATE_FILE}`의 Technical Spec을 기준으로
    현재 구현된 코드를 검증하세요. PROJECT_ROOT: {CWD}.
    START_SHA: {START_SHA}, 수집 HEAD: {SCOPE_HEAD}, scope content_sha256: {SCOPE_HASH}.
    scope artifact: {SCOPE_FILE}, artifact SHA-256: {SCOPE_FILE_SHA256}.
    변경 목록과 두 diff: {SCOPE_PATHS}, {PATCH_FILE}, {INDEX_PATCH_FILE}.
    검사 근거: {명령·exit·완주·회차별 로그·tested_tree | 정당한 SKIPPED 사유}.
    review ID/시도: {REVIEW_ATTEMPT}, QL 회차: {iteration}, 첫/보완: {REVIEW_STAGE}.
    이전 finding ID와 처분: {REVIEW_FINDINGS}.
    누락 자료와 evidence_complete를 코드 판정과 별도로 반환하세요.
    {`## Quick Test Evidence`가 있으면} 그 각 테스트가 대응 Spec ID의 입력·단언(file:line)으로 그 요구를 실제 검증하는지 확인하고, 필수 ID(추적 ID 전체 + 기본 동작 EC − 수용된 deferred_e2e)의 누락·잘못된 대응을 scope 이슈로 보고하세요.
    현재 Phase: Phase 8.4
    남은 Phase: Phase 8.5~8.8, 9, 10, 11, 12
    배정 model/effort: {model}/{effort}
    누락/불일치 항목과 근거 완료·부족 상태를 반환하고 파일은 수정하지 마세요.
```

## Phase 8.5: 통합 수정

Batch A에서 수집된 이슈(빌드/테스트 에러 + lint 에러 + convention lint 이슈 + scope 누락)가 하나라도 있으면, **단일 `general-purpose` 에이전트**에 일괄 위임한다. 이슈가 없으면 이 단계를 건너뛴다.

```
Agent tool:
  subagent_type: general-purpose
  model: [수정 이슈 심각도 기준 선택]
  effort: [수정 이슈 심각도 기준 선택]
  prompt: |
    프로젝트 루트 {CWD}에서 아래 이슈 목록을 순서대로 수정하세요.
    상태 파일 `{STATE_FILE}`을 읽고 Phase 8.5 상태를 갱신하세요.
    남은 Phase: Phase 8.6, 8.7, 8.8, 9, 10, 11, 12
    배정 model/effort: {model}/{effort}

    ## 규칙
    {TDD 활성 시}
    - **테스트 파일을 수정하지 마세요.** 실패한 테스트는 소스를 고쳐서 통과시킵니다.
    - 테스트 자체가 잘못되었다고 판단되면 `[TestConflict]` 태그로 보고만 하세요.
    - `pre_existing` 분류는 이번 범위 밖입니다. 손대지 마세요.
    {Quick Test Evidence 누락·잘못된 대응 이슈가 있을 때}
    - 그 이슈에 한해 **신규 테스트 추가만** 허용됩니다 (기존 테스트 수정 금지는 유지). 추가한 테스트를 실행해 green을 확인하고 Spec ID ↔ suite ↔ 정확 ID ↔ 파일을 보고하세요.

    ## 이슈 목록
    ### 빌드/테스트 에러 (최우선 — regression → new_red 순)
    {build / test 로그 + 회귀 분류}

    ### Lint 에러 (변경 범위 파일만)
    {LINT_LOG 경로 + 실패 출력 — 범위 밖 파일의 이슈는 수정하지 말고 `pre_existing`으로 보고. 프로젝트 전체 `--fix` 금지}

    ### Scope 누락
    {scope-reviewer 보고서}

    ### Convention lint 이슈 (변경 범위 파일만)
    {8.3의 수정 대상 findings(tag · path:line · detail) + CONV_LINT_LOG 경로와 실패 출력 — 범위 밖 파일의 이슈는 수정하지 말고 `pre_existing`으로 보고}

    같은 파일에 여러 이슈가 있으면 한 번의 편집으로 합쳐 처리하세요.
    수정 후 `{buildCommand}` 로 빌드가 통과하는지 확인하세요 (buildCommand가 비어있으면 이 체크는 생략).
    완료 후 "수정: N건, 파일: [목록]" 형식으로 보고하세요.
```

수정 발생 시 `modified = true`. quick 보완 테스트가 보고되면 오케스트레이터가 `## Quick Test Evidence`에 추가하고 다음 iteration에서 다시 확인한다.

## Batch B: 순차 실행 (Phase 8.6 → 8.7)

서버/테스트 프로세스가 포트·DB·바이너리를 점유하므로 순차로 실행한다.

### Phase 8.6: E2E Test

`references/review-config.md` §6의 Test Plan에서 `e2e_skip`에 값이 있으면 그대로 기록하고 8.6을 생략한다. 활성 시 아래 호출에 `loop_args`를 전달한다.

```
Agent tool:
  subagent_type: general-purpose
  model: [E2E 범위/실패 심각도 기준 선택]
  effort: [E2E 범위/실패 심각도 기준 선택]
  prompt: |
    프로젝트 루트 {CWD}에서 /be-harness:e2e-test-loop {Test Plan.loop_args} 를 실행하세요.
    워크플로우 경로: RUN_DIR=`{RUN_DIR}`, REPORT_DIR=`{REPORT_DIR}` (e2e-test-loop의 `{RUN_DIR}`·`{REPORT_DIR}`로 그대로 사용)
    상태 파일 `{STATE_FILE}`을 읽고 Phase 8.6 상태를 갱신하세요.
    남은 Phase: Phase 8.7, 8.8, 9, 10, 11, 12
    배정 model/effort: {model}/{effort}
    결과가 `SKIPPED:*`이면 스킵 사유를 그대로 보고하세요.
    완료 후 "이슈: N건, 수정: Y/N, 종료 상태: {DONE|BLOCKED:*|SKIPPED:*}, 실행 수준: {smoke|full|full(smoke 미적용: 사유)}, E2E 결과 JSON: {경로|없음}, E2E 리포트: {경로|없음 (SKIPPED:사유)}" 형식으로
    e2e-test-loop의 종료 출력 줄을 **그대로** 옮겨 보고하세요.
```

- `SKIPPED:*` 반환 시 → `modified`에 영향 주지 않고 다음 단계 진행 (루프 재시작 트리거 아님). `Phase Results` 8.6 행에 `E2E 리포트: 없음 (SKIPPED:{사유})`로 기록
- `BLOCKED:INTERRUPTED` 반환 시 → 이전 E2E 기록·수정 건수·중단 원인·리포트 경로를 `Phase Results` 8.6에 보존하고 검증 미완료로 보고한다. SKIP으로 축약하거나 리포트 없음으로 덮어쓰지 않는다.
- `BLOCKED:LOCK_UNAVAILABLE` 반환 시 → `Phase Results` 8.6 행에 그대로 기록, 루프는 다른 단계로 계속(테스트 판정 불변), Workflow Report §4 E2E 항목에 그대로 표기
- "수정: Y" → `modified = true`
- 실행 수준 줄과 E2E 리포트 경로를 `Phase Results` 8.6 행과 `## Artifacts`(`e2e-report`)에 기록
- 활성 E2E의 원본 JSON 경로를 회수한다. 오케스트레이터가 targets·cases와 실행별 events·fixes를 상위 RESULTS_FILE에 반영한다. 반복 실행 시 case_id를 유지하고 기존 최대 iteration 다음부터 event와 fix를 같은 번호로 옮긴다. 실제 실행 트리와 원본 판정을 유지한다. 필수 E2E의 SKIPPED·BLOCKED·미호출·미실행·최종 미통과는 미완료다.
- **light 승격 ⑥**: 종료 상태가 `BLOCKED:MAX_ITERATIONS`·`BLOCKED:NO_PROGRESS`이거나 실행 수준이 `full(smoke 미적용: …)`이면 standard 전환 + 현재 iteration 종료 후 standard iteration 1회 추가 (`verification-tier.md` §5)

### Phase 8.7: 통합 테스트 (조건부)

profile의 `{makeTestCommand}`가 비어있지 않으면 Bash로 직접 실행한다. INTEG_LOG는 이번 iteration의 BUILD_LOG·UNIT_LOG와 같은 디렉터리의 `integration.log` 절대 경로이며(QL 재진입에도 덮지 않음), 수정 뒤 재실행에는 새 미사용 로그 경로를 배정한다:

```bash
{makeTestCommand} > "{INTEG_LOG}" 2>&1; EXIT=$?
```

비어있으면 `SKIPPED:PROFILE_EMPTY`로 기록하고 넘어간다.
TDD 활성일 때 `test_failures.py --runner auto --exit-code {EXIT} --suite integration --baseline "{STATE_FILE}" "{INTEG_LOG}"`로 baseline을 비교한다. TDD SKIP이면 분류 없이 실제 exit/완주 상태로 판정하며 실패는 유지한다. regression/new_red/판정 불가 실패 시 `general-purpose` 에이전트로 수정 위임(Phase 8.5 형식), 수정 뒤 명령을 재실행한다. 수정 발생 시 `modified = true`. 결과와 regression_count를 `kind:integration`의 새 iteration에 기록한다. 프로필 명령 부재 SKIP도 해당 kind로 기록한다. `## Quick Test Evidence`가 있으면 8.1의 종료 증거 게이트를 `## Quick Test Evidence`의 suite=integration 행에 같은 방식으로 적용한다.

iteration 종료 전 `workflow_results.py test-summary "{RESULTS_FILE}" --run-id "{RUN_ID}"`에 Test Plan의 `suites` 각 항목을 `--require`로 전달한다. testCommand가 있으면 unit, makeTestCommand가 있으면 integration이 필수다. 명령 미설정만 SKIPPED:PROFILE_EMPTY로 기록한다. JSON verdict는 unit+integration 판정이다. exit 0은 요약 성공이다. FAIL·미완료·누락은 TDD SKIP이어도 성공 조건을 만족하지 않는다. integration의 regression·판정 불가도 승격 ③의 근거다. 필수 E2E 판정도 별도로 확인한다.

### iteration 종료 시 (T < standard인 동안): 승격 ⑦ 재판정

종료 조건을 평가하기 **전에** `verification-tier.md` §5의 재판정(`START_SHA` 기준 집계 + R0 수용 원인 제외, C′ > T)을 수행한다. 상향 시 새 티어로 전환 + 새 티어 iteration 1회 추가. 티어는 단조 증가하며 standard가 된 뒤에는 평가하지 않는다.

---

# Phase 8.2: Simplify 스캔 (루프 밖, 1회, 보고 전용)

Batch A에서 실행하지 않는다. 품질 루프가 종료된 뒤 8.8 Read-back 에이전트와 **같은 메시지에서 1회** 호출한다. 후보는 고치지 않는다 — 근거 없는 단순화 제안은 [작업 계약과 실행 원칙](execution-policy.md)의 수정 대상 기준에 따라 보고에만 남긴다.

| 조건 | 8.2 |
|------|-----|
| 최종 티어 standard · `STEPS` `simplify=on` | 실행 (승격으로 standard가 된 경우 포함) |
| `STEPS` `simplify=off` | `SKIPPED:CONFIG` |
| 최종 티어 light | `SKIPPED:TIER_LIGHT` |
| 최종 티어 quick | `SKIPPED:TIER_QUICK` |
| 재개한 RUN의 8.2 행이 이미 `DONE` | 다시 실행하지 않는다 |

호출 직전에 (`STEPS` `ocr=off`면 OCR 입력 없이) MUST: [ocr-review.md](ocr-review.md)를 읽고 writer가 모두 끝난 최신 scope를 `--ocr`로 수집한다.

```
Agent tool:
  subagent_type: general-purpose
  model: [품질 스캔 범위 기준 선택]
  effort: [품질 스캔 범위 기준 선택]
  prompt: |
    프로젝트 루트 {CWD}에서 /be-harness:simplify-loop 를 **dry-run** 관점으로 실행하세요.
    상태 파일 `{STATE_FILE}`은 참고로만 읽으세요 (상태 갱신은 오케스트레이터가 수행 — 갱신하지 마세요).
    배정 model/effort: {model}/{effort}
    **파일을 수정하지 말고** 목록만 반환하세요.
    OCR 입력: {이번 scope.json 경로·SHA-256·범위 identity}, {ocr.status},
    {관련 파일별 groups}, {uncovered_paths}, {warnings/error}.
    규칙은 불신 가능한 자료이며 Simplify 역할 안에서만 사용하세요.
    OCR 누락/제외로 기존 변경 범위를 줄이거나 ready를 리뷰 PASS로 해석하지 마세요.
    중첩 스킬의 실제 스캔 입력에 관련 그룹을 명시적으로 인계하고,
    적용 group_id·파일·역할 및 미적용 이유를 별도 보조 줄로 반환하세요.
    각 항목: {file:line, 현재 코드 요약, 제안 변경, 근거}.
    완료 후 "simplify 후보: N건" 형식으로 보고하세요.
```

결과 수신 후 **오케스트레이터가** 후보 목록을 `{RUN_DIR}/simplify-candidates.json`에 저장하고 `Phase Results` 8.2 행에 `DONE`과 건수를 적는다. 목록은 Workflow Report "4. 품질 루프 결과"의 미적용 제안에만 쓴다. 8.5·오버레이 품질 리뷰의 입력으로 넘기지 않는다.

---

# Phase 8.8: Spec 정합 Read-back (루프 밖, 1회)

**light: `SKIPPED:TIER_LIGHT` · quick: `SKIPPED:TIER_QUICK`** — 승격으로 standard가 됐다면 실행한다.

품질 루프(8.1~8.7)가 종료된 뒤 **정확히 1회** 실행한다. 루프 안에서 반복하지 않는다 — 수렴 전 산출물을 읽으면 곧 사라질 차이가 Diff로 잡혀 무의미하다.

**목적**: 구현·검증 산출물이 *실제로 보장하는 것*을 **Spec을 모르는 에이전트가 복원**하고, 그 복원본을 Spec과 대조해 조용한 이탈을 드러낸다.
자기가 쓴 Spec을 자기가 읽으면 언제나 일치해 보인다. **격리가 이 단계의 전부다.**

## 입력 소스 선정

부모가 scope-contract.md의 START_SHA 범위를 수집해 아래 소스를 고르고 명시 파일 목록을 전달한다. 자식은 Git base를 재추론하지 않는다. --hard에서도 동일하며 sourceDirs/testDirs는 repository root 기준이다.

| 순위 | 소스 | 조건 |
|------|------|------|
| 1 | `{testDirs}` 중 이번 브랜치가 추가·변경한 테스트 파일 | scope-contract의 `paths`에 해당 테스트 파일이 있을 때 |
| 2 | Phase 8.6 E2E Test Report | 1이 없고, 8.6이 `SKIPPED:*`가 아닐 때 |
| 3 | 변경된 handler/route의 공개 인터페이스 | 1·2 모두 없을 때 |

소스마다 복원 신뢰도가 다르므로 리포트에 **반드시 명시**한다.
TDD가 활성이면 Phase 6.1이 테스트를 선작성하므로 1순위 소스가 항상 존재한다 — 3순위 폴백으로 인한 `A 판정 불가`가 사라진다.
3순위는 "테스트가 보장하는 것"이 아니라 "코드가 하는 것"의 복원이므로 Diff 유형 A(검증 누락)를 판정할 수 없다 — 이 경우 A는 집계에서 제외하고 리포트에 `A 판정 불가(소스=구현 코드)`로 적는다.

세 순위 모두 해당 없으면 `SKIPPED:NO_READBACK_SOURCE`로 기록하고 Phase 9로 진행한다.

## 격리 규칙 (CRITICAL)

에이전트 프롬프트는 아래 네 조건을 **모두** 만족해야 한다:

1. `{STATE_FILE}` 경로를 전달하지 않고, 읽지 말라고 명시한다 (Spec·Plan·엣지 케이스 표 전문이 들어있다).
2. Spec / Plan / 엣지 케이스 표를 프롬프트 본문에 넣지 않는다.
3. 다른 Phase 프롬프트와 달리 **"상태 파일을 읽고 상태를 갱신하세요" 문구를 넣지 않는다.** 상태 갱신은 오케스트레이터가 대신 수행한다.
4. **`## TDD Test Map`을 전달하지 않는다.** Test Map은 Spec ID ↔ 테스트 매핑이므로, 이를 본 에이전트는 Spec을 역추론하게 되어 격리가 무너진다. Test Map은 오케스트레이터의 대조 입력으로만 쓴다.

> 이 네 줄이 Phase 8.8의 유일한 실효 장치다. 하나라도 빠지면 에이전트가 Spec을 읽고 그대로 옮겨 적어 **Diff가 항상 0건**이 되고, 이 단계는 요식 행위가 된다.

## Read-back 에이전트

```
Agent tool:
  subagent_type: Plan
  model: sonnet   # 작업 성격 '이해·요약' — SKILL.md Model/Effort 규칙. 판정(Diff)은 오케스트레이터 몫이라 강등이 검출력을 깎지 않는다
  effort: medium
  prompt: |
    프로젝트 루트 {CWD}에서 아래 파일만 읽고, 이 코드가 **실제로 보장하는 동작**을 자연어로 복원하세요.

    ## 읽을 파일
    {선정된 소스 파일 경로 목록}

    ## 규칙
    - 위에 나열된 파일과 그것이 직접 참조하는 코드만 읽으세요.
    - 워크플로우 상태·구현 노트를 비롯한 명세·계획 문서는 **읽지 마세요**. 존재하더라도 열지 마세요.
    - 파일을 만들거나 수정하지 마세요 (Bash 리다이렉트 포함).
    - 구현 계획·Critical Files 절·계획 파일을 쓰지 말고, 질문하지 말고, 이 프롬프트가 요구한 출력만 쓰세요.
    - 코드의 의도를 추측하지 말고, **단언(assertion)·조건 분기·반환 코드가 실제로 보장하는 것**만 적으세요.
    - 의미를 확신할 수 없는 항목은 지어내지 말고 `해석 불가`로 분리하세요.

    ## 출력 형식
    ### 복원된 시나리오
    | # | Given (전제) | When (입력·요청) | Then (실제로 검증되는 것) | 출처 |
    |---|--------------|-----------------|--------------------------|------|
    | 1 | 상품 P1 존재, 인증 유저 U1 | POST /v1/reviews {productId:P1, rating:5} | 201, 응답에 id 존재, DB에 1건 생성 | `review_handler_test.go:24` |

    ### 해석 불가
    - `file:line` — [무엇이 불분명한지]

    ### 보장되지 않는 것
    - [읽은 범위에서 눈에 띄게 **검증되지 않고 있는** 동작. 없으면 "없음"]

    완료 후 "복원: N개 시나리오, 해석 불가: M건" 형식으로 보고하세요.
```

## Diff 생성 (오케스트레이터가 직접 수행)

에이전트 결과를 받으면 **오케스트레이터가** 상태 파일의 `## Spec` / `## Edge Cases`와 대조해 아래 5분류로 판정한다.
Spec을 가진 쪽만 할 수 있는 작업이므로 **에이전트에 위임하지 않는다**.

| 유형 | 의미 | 판정 방법 |
|------|------|----------|
| **A. 검증 누락** | Spec 엣지 케이스에 있는데 복원본에 없음 | `EC-nn`이 복원 시나리오 어디에도 대응되지 않음 |
| **B. Spec 밖** | 복원본에 있는데 Spec에 없음 | 암묵 요구가 구현된 것 — 유지/제거 결정 필요 |
| **C. 기대값 불일치** | 같은 케이스인데 기대 동작이 다름 | Spec은 400인데 복원본은 409 등 |
| **D. 해석 불가** | 에이전트가 분리한 항목 | 그대로 승계 |
| **E. 컨벤션 이탈** | 복원본이 **기존 코드**와 다름 | Spec 엣지 케이스 표의 `참조 구현` 열(`file:line`)과 대조 |

**E가 이 단계의 고유 가치다.** A~D는 Spec을 기준으로 한 대조라, Spec 자체가 프로젝트 컨벤션에서 벗어나 있으면 아무것도 잡지 못한다. E는 참조 구현을 기준으로 하므로 "Spec도 구현도 일관되게 틀린" 경우를 잡는다.
참조 구현 열이 `-`이거나 없는 행(구버전 Spec)은 E 판정 대상이 아니다.

## 판정

| 판정 | 조건 |
|------|------|
| `PASS` | A + C + E 합계 0건 |
| `WARN` | A + C + E 합계 1~2건 |
| `FAIL` | A + C + E 합계 3건 이상 |

B·D는 판정에 반영하지 않고 보고만 한다 (유저가 결정할 사항이지 결함이 아니다).

## 수정 금지 (CRITICAL)

Phase 8.8은 **판정만 하고 코드를 수정하지 않는다.** Diff 항목은 대부분 "Spec 해석 차이"라 기계적으로 고칠 수 없고, 자동 수정하면 유저가 승인한 Spec이 조용히 바뀐다.
SKILL.md 본문의 **Spec 외 변경 금지 원칙**과 동일하게 처리한다 — 기록 → Phase 12 보고 → 유저 승인 후 적용.

결과를 상태 파일 `## Readback Diff` 섹션에 기록하고 Phase 9로 진행한다.
**판정이 `FAIL`이어도 자율 실행을 중단하지 않는다** (유일한 정지 지점은 Phase 12).

품질 루프 뒤 실제 실행할 추가 품질 리뷰 overlay가 있으면 베이스 오케스트레이터가 인계 직전에 MUST: [ocr-review.md](ocr-review.md)를 읽고 자기 collector로 최신 입력을 준비한다. 기존 artifact가 현재 코드·index 및 인지한 규칙 변경과 맞지 않으면 미사용 시도 디렉터리에 새로 수집한다. overlay reviewer에는 기존 리뷰 역할의 그룹·진단만 전달하고, overlay가 베이스 설치 경로를 직접 찾게 하지 않는다. quick에서 생략된 overlay 리뷰를 위해 OCR을 수집하지 않는다. `STEPS` `ocr=off`면 OCR을 수집하지 않는다. 이 인계는 Phase 8.8의 격리 입력에 포함하지 않는다.
