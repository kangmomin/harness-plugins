---
name: test-loop
description: "단위 테스트와 E2E 테스트를 실행하고, 실패하면 수정 후 재실행을 최대 5회 반복한다. '테스트 통과할 때까지 고쳐줘' 요청 시 사용."
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, AskUserQuestion
user-invocable: true
argument-hint: "[--smoke] [--unit-only] [--no-lock] [--max-iter N]"
---

> **Project Overrides**: 실행 전 `.claude/fe-harness/common.md`와 `.claude/fe-harness/skills/test-loop.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

실행 전에 [작업 계약과 실행 원칙](../start-workflow/references/execution-policy.md)을 읽는다.
> **Profile**: `.claude/fe-harness.local.md` 가 없으면 `.hyeondong-config.json` 을 profile로 사용한다 (레거시 호환, 읽기 전용). 탐색 순서·필드 매핑: 플러그인 루트 `PROFILE.md`.


# Test Loop

단위 테스트와 E2E 테스트를 실행하고, 실패 시 코드를 수정한 후 재실행한다.
최대 `{MAX_ITER}`회(기본 5, `--max-iter N`이 있으면 N) 반복하며, 모든 테스트가 통과하면 조기 종료한다.

**Language**: 유저와의 모든 대화는 profile의 `language` 값(기본 `ko`, 한국어)을 따른다.

## 모드

| 모드 | 진입 조건 | 테스트 파일 | 소스 |
|------|----------|------------|------|
| **기본** | 아래 조건에 해당하지 않을 때 | 수정 허용 | 수정 허용 |
| **frozen** | 프롬프트에 frozen 지시가 있거나, 전달받은 상태 파일에 `## TDD Test Map` 이 존재하거나 `## Quick Test Evidence`가 있음(`해당 없음` 제외) | **수정 금지** | 수정 허용 |

**frozen 모드**는 테스트가 구현보다 먼저 작성됐거나(TDD) 구현과 함께 Spec 근거로 고정된 경우(start-workflow quick 테스트 동반)에만 쓴다. 테스트를 고쳐서 통과시키면 테스트가 Spec 증거 역할을 잃기 때문이다.
frozen 모드에서는 테스트 파일(케이스·단언·fixture·스냅샷)을 수정·삭제하거나 `skip`·`only`로 우회하지 않는다 — 실패는 소스 수정 또는 `[TestConflict]` 보고로만 처리한다.

- 테스트가 잘못되었다고 판단되면 코드와 테스트 어느 쪽도 고치지 말고 `[TestConflict]` 태그로 **보고만** 한다.
- 실패를 상태 파일의 `## Test Baseline` 과 대조해 분류한다:

| # | 조건 | 분류 |
|---|------|------|
| 1 | `## TDD Test Map`에 등재된 테스트의 실패 | `new_red` |
| 2 | baseline에 동일 식별자 + **동일** 시그니처 | `pre_existing` |
| 3 | baseline에 동일 식별자 + **다른** 시그니처 | `regression` |
| 4 | baseline에 없는 식별자의 실패 | `regression` |
| 5 | 3·4 판정 전 **1회 재실행**, 결과가 뒤집히면 | `flaky` |

- 수정 우선순위: `regression` → `new_red`. **`pre_existing` 은 이번 범위 밖이므로 손대지 않는다.**
- `flaky`는 수정 대상이 아니며 보고만 한다.
- E2E 실패는 상태 파일에 FE 형식 `## Test Baseline`의 e2e 행이 **러너 완주 `Y`로 수집**돼 있을 때만 `${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/test_failures.py --runner {playwright|auto} --suite e2e --baseline {STATE_FILE}`로 위 표대로 분류한다. baseline과 같은 리포터·같은 cwd로 실행한다(playwright list는 cwd 기준, JSON은 rootDir 기준 경로라 섞어 대조하지 않는다). e2e 행이 수집 실패·완주 `N`이거나 섹션이 없으면(풀스택 `## Test Baseline (도메인별)`·단독 호출) 기존처럼 로그를 직접 읽어 분류한다.
- `## Test Baseline`의 e2e 행이 `SKIPPED:*`면(E2E baseline 없음 — start-workflow quick 출신 승격) E2E 실패에 4행을 적용하지 않는다. 이번 변경이 원인으로 확인된 실패만 근거와 함께 `regression`으로 수정하고, 나머지는 수정하지 않고 `unparsed(E2E baseline 없음)`로 보고한다. 사후 실행 결과를 baseline으로 쓰지 않는다.
- 분류는 두 값으로 보고한다. **관측 누적** = 이번 호출의 모든 실행(수정 전 실행 포함)에서 확정된 `regression`·판정 불가(`unparsed`·러너 완주 N) — flaky는 기존대로 수정 전 동일 트리 재실행으로 가려 제외한다. **최종 분류** = 최종 트리의 마지막 실행 결과. 수정으로 해결된 `regression`은 관측 누적에만 남는다.

> 진단 분류(`regression`·`pre_existing`·`new_red`·`flaky`)는 상태 코드가 아니라 데이터다. 결과 표의 셀 안에서만 쓴다.

---

## 플래그

| 플래그 | 효과 |
|--------|------|
| `--no-lock` | E2E 단계(Step 2)의 실행 락을 건너뛴다. 단독 실행/디버깅 전용 — 다른 에이전트와 동시에 돌면 dev 서버 포트가 충돌한다 |
| `--unit-only` | Step 1(단위 테스트, runner fallback 포함)만 실행하고 Step 2(E2E)는 run-context·락·실행 모두 건너뛴다. `--smoke`보다 우선한다. `E2E 실행 수준: SKIPPED:UNIT_ONLY`로 보고하며, 이 SKIP은 `ALL PASS`를 막지 않는다 |
| `--smoke` | E2E 범위만 축소한다 — 전달받은 상태 파일의 `## Related E2E Specs` 목록 파일만 실행. 단위 테스트·루프 상한·frozen 모드는 무변경. 목록이 `없음`·섹션 부재·파일 미존재·custom `e2eCommand`면 전체 실행(fail-safe) |
| `--max-iter N` | `{MAX_ITER}` 재정의. N이 양의 정수가 아니면 기본값 유지 |

---

## 실행 흐름

실패마다 요구·기준 문서에서 기대 동작을 확인하고 구현 오류 / 테스트 오류 / 환경 문제를 구분한다. 테스트 오류는 기존 `[TestConflict]`·수정 권한 계약을 따르며, 현재 응답에 맞추어 기대값을 완화하거나 테스트를 삭제하지 않는다. 필수 검증 완료 후 추가 반복에는 새 근거·미검증 가설·수정 영향이 필요하다.

```
for iteration in 1..{MAX_ITER}:
  1. 단위 테스트 실행
  2. 실패 시 → 원인 분석 → 코드 수정 → modified = true
  3. E2E 테스트 실행 (e2eRunner가 none이 아니고 `--unit-only`가 아닌 경우)
  4. 실패 시 → 원인 분석 → 코드 수정 → modified = true
  
  modified == false? → 루프 탈출
  modified == true? → 다음 iteration
```

### Step 1: 단위 테스트 실행

전달받은 FE 상태 파일의 `## Test Baseline`에 `단위 명령 (정본):` 다음 `sh` 펜스 블록이 있으면 그 원문(start-workflow Phase 4 확정 명령)을, 없으면 profile의 `testCommand`를 우선 사용한다. 첫 줄 `unset RED_MODE`는 상위 셸의 Red 빠른 실패 설정 상속을 막는다(`/fe-harness:unit-test` "빠른 실패"):

```bash
unset RED_MODE
{단위 명령}
```

`testCommand` 가 비어있으면 `testRunner` 값에 따라 설치된 로컬 runner로 fallback한다 (runner를 내려받을 수 있는 `npx`는 쓰지 않는다 — 로컬 실행 파일이 없으면 `SKIPPED`):
- **vitest**: `node_modules/.bin/vitest run --reporter=verbose`
- **jest**: `node_modules/.bin/jest --verbose`

실패 시:
1. 에러 메시지를 분석한다.
2. **기본 모드**: 테스트 코드 또는 소스 코드를 수정한다. **frozen 모드**: 소스 코드만 수정한다. (상위 워크플로우가 `codexMode: max` 위임 계약 포인터를 전달했으면 수정은 그 계약대로 — Codex `write` 슬롯/workspace-write)
3. `modified = true`로 설정한다.

### Step 2: E2E 테스트 실행

`--unit-only`면 이 Step 전체를 건너뛰고 `SKIPPED:UNIT_ONLY`로 기록한다 (`--smoke`보다 우선). `e2eRunner: none`이면 `SKIPPED:DISABLED`로 기록한다. `e2eCommand`가 비어있으면 아래 runner fallback·smoke 분기를 실행한다. 지원 runner도 없으면 `SKIPPED:NO_E2E_RUNNER`로 기록한다.
첫 E2E 진입 전에 `${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/references/run-context.md`를 Read하고 이번 루프의 실행 디렉토리·토큰을 한 번 확정한다. 이후 iteration은 같은 값을 쓴다.

**실행 락**: 여러 에이전트가 동시에 E2E를 돌리면 dev 서버 포트가 충돌한다. E2E 명령을 돌리기 전에 락을 잡고, 끝나면(실패해도) 해제한다. `--no-lock` 이면 건너뛴다.

```bash
# 획득 — 이 Bash 호출은 timeout: 600000 으로 실행한다
bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" \
  acquire "{E2E_BIND_ENDPOINT}" --token "{E2E_LOCK_TOKEN}" --label "test-loop iteration {N}"
```

profile의 `e2eLockDir`은 acquire·beat·release 모든 호출에 동일하게 적용한다. 장시간 실행 중에는 `bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" beat "{E2E_RESOURCE_KEY}" --token "{E2E_LOCK_TOKEN}"`으로 heartbeat를 보낸다.
종료 코드 1이면 `BLOCKED:LOCK_UNAVAILABLE`로 E2E를 실행하지 않고 보고한다. 종료 코드 2(`TIMEOUT`)면 E2E 단계만 `SKIPPED:LOCK_TIMEOUT` 으로 기록하고 루프 판정으로 넘어간다 (유닛 테스트 결과는 유효하다).
해제는 매 iteration 의 E2E 실행 직후:

```bash
bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" release "{E2E_RESOURCE_KEY}" --token "{E2E_LOCK_TOKEN}"
```

수정 단계에서는 락을 놓아 다른 에이전트가 순번을 가져갈 수 있게 한다.

**E2E 리셋** (profile `e2eResetCommand`가 있을 때만): 락 획득 뒤, 아래에서 확정한 최종 E2E 명령 직전에 매 iteration 실행한다(E2E가 `SKIPPED:*`면 실행하지 않는다). 이 Bash 호출은 `timeout: 600000`으로 실행한다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key e2eResetCommand --timeout 540
```

출력 `status`가 `PASS`·`SKIPPED`(미설정)면 E2E로 진행한다. 그 외(`FAIL`·`TIMEOUT`·`INTERRUPTED`·exit 2)면 이 iteration의 E2E를 실행하지 않고 `BLOCKED:E2E_RESET_FAILED`로 기록한다(단위 테스트 결과는 유효). 락 해제는 이 명령이 반환된 뒤에만 한다 — `--timeout`은 자식 프로세스 그룹 종료를 확인하고 반환한다. 환경 종료(컨테이너 down 등)는 프로젝트가 관리한다.

아래 명령은 후보이며, **실행 전에 `--smoke` 표까지 판정한 뒤 최종 명령 하나만 실행**한다. profile의 `e2eCommand`를 우선 선택:

```bash
{e2eCommand}
```

비어있으면 `e2eRunner` 값에 따라 설치된 로컬 runner로 fallback한다 (로컬 실행 파일이 없으면 `SKIPPED:NO_E2E_RUNNER`):
- **playwright**: `node_modules/.bin/playwright test --reporter=list`
- **cypress**: `node_modules/.bin/cypress run`

**`--smoke` 범위 판정** (E2E만, 매 iteration 동일):

| 조건 | 실행 | E2E 실행 수준 |
|------|------|---------------|
| `## Related E2E Specs`의 파일이 모두 존재 ∧ `e2eCommand` 비어있음 ∧ runner playwright | `node_modules/.bin/playwright test --reporter=list {files}` | `smoke` |
| 위와 같고 runner cypress | `node_modules/.bin/cypress run --spec {files 쉼표 결합}` | `smoke` |
| `e2eCommand`가 있음 (custom) | `{e2eCommand}` 전체 실행 | `full-command` |
| 목록이 `없음` / 섹션 부재 / 파일 하나라도 미존재 | 전체 실행 (fallback 명령) | `full(smoke 미적용: {사유})` |

어떤 경우에도 E2E를 조용히 건너뛰지 않는다 — `--smoke`가 범위를 줄일 수 없으면 전체를 실행하고 사유를 남긴다. `--smoke`가 없으면 실행 수준은 `full`.

**재실행 축소** (`--smoke`·`--unit-only` 없음 ∧ `e2eCommand` 비어 runner fallback ∧ 전달받은 상태 파일에 `## Global Impact Paths` 있음 — 단독·풀스택 호출은 섹션이 없어 미적용): 2번째 이후 iteration에서 마지막 full E2E 이후 이 루프가 수정한 파일이 모두 `## Global Impact Paths` 밖이면(값 `없음` = 전역 영향 경로 없음) `직전 실패 spec 파일 ∪ ## Related E2E Specs`(존재하는 파일만)만 위 smoke 명령 형식으로 실행한다. 축소 실행은 중간 실행이다 — 관측 누적에는 넣고 최종 분류 근거로 쓰지 않는다.
**탈출 직전 보장**: `modified == false`인 iteration의 E2E가 축소 실행이었으면 같은 트리에서 full을 1회 더 실행해 그 결과로 판정한다(실패 → 수정 가능하면 `modified = true`로 다음 iteration, 상한이면 `UNRESOLVED`). `E2E 실행 수준`은 최종 판정 실행의 수준이다.

실패 시:
1. 에러 메시지를 분석한다.
2. **기본 모드**: 테스트 코드 또는 소스 코드를 수정한다. **frozen 모드**: 소스 코드만 수정한다. (상위 워크플로우가 `codexMode: max` 위임 계약 포인터를 전달했으면 수정은 그 계약대로 — Codex `write` 슬롯/workspace-write)
3. `modified = true`로 설정한다.

### 루프 판정

- `modified == false` → 루프 탈출. 실행한 테스트의 실제 결과로 판정하며 E2E SKIP/BLOCKED가 있으면 전체 `ALL PASS`로 표시하지 않는다 (`SKIPPED:UNIT_ONLY`는 호출자가 요청한 범위이므로 예외 — 단위 테스트 결과로 판정)
- `modified == true` → 수정사항 있음, 다음 iteration
- `{MAX_ITER}`회 도달 → 미해결 사항 보고 후 강제 탈출. 마지막 회차에서 수정했으면 재검증 미실행을 기록하고 `UNRESOLVED`로 끝낸다 (마지막 E2E가 축소 실행이면 `E2E 실행 수준: reduced` — 최종 트리의 full 결과가 없으므로 `ALL PASS` 금지)

---

## 종료 시 출력

```markdown
## Test Loop 결과

- **모드**: 기본 / frozen
- **총 iteration**: N회
- **단위 테스트 수정**: M건
- **E2E 테스트 수정**: K건
- **최종 상태**: ALL PASS / SKIPPED:{사유} / BLOCKED:{사유} / UNRESOLVED ([미해결 목록])
- **E2E 실행 수준**: smoke / full / full(smoke 미적용: {사유}) / full-command / reduced / SKIPPED:{사유} / BLOCKED:{사유}

### frozen 모드일 때 추가
- **관측 누적**: regression [n]건 / 판정 불가 [n]건 (수정 전 실행 포함)
- **최종 분류**: regression [n]건 / new_red [n]건 / pre_existing [n]건(범위 밖) / flaky [n]건 (최종 트리의 마지막 실행)
- **`[TestConflict]`**: [테스트 ↔ 의심 사유, 없으면 "없음"]
```

> `E2E 실행 수준` 줄은 **의무 출력**이다 — 상위 워크플로우(start-workflow Phase 7.4)가 승격 판단과 보고서에 그대로 쓴다.
