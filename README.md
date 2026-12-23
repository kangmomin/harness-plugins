# harness-plugins

Claude Code와 Codex에서 사용하는 개발 워크플로우 하네스.

**[양쪽 설치와 실행 방법](docs/dual-host.md)** · [호스트 지원 범위](#호스트-지원-범위) · [작업 기록](work-log/README.md)

| 환경 | 시작 예시 |
|---|---|
| Claude Code | `/common:start-workflow --be 주문 조회 API를 개선해줘` |
| Codex | `$harness:start-workflow --be 주문 조회 API를 개선해줘` |

Codex는 Claude Code 없이 실행할 수 있다. 기존 Claude 플러그인 설치 방식과 `--codex` 위임 옵션도 유지한다.

Technical Spec 작성, Plan 리뷰, 테스트 선작성(TDD), 구현, 품질 루프, 커밋/PR까지 반복되는 개발 절차를 플러그인과 스킬로 묶어 제공한다.

`start-workflow` 는 **Spec의 추적 ID(`AC`/`EC`/`RC`)를 근거로 실패 테스트를 먼저 고정한 뒤 구현한다.** 테스트 범위는 Spec이 상한이며, 구현 직전에 수집한 회귀 baseline과 대조해 이번 변경이 깨뜨린 것과 원래 깨져 있던 것을 구분한다. TDD가 맞지 않는 상황(`--no-tdd`, 테스트 인프라 부재 등)에서는 자동으로 기존 흐름으로 되돌아간다.

Spec에는 대상·기준 문서·완료 조건·승인 범위를 짧은 작업 계약으로 남긴다. 같은 승인과 결정을 인계하고, 필수 검증 이후 추가 리뷰는 새 근거가 있을 때 수행한다. 테스트 기대값과 역할별 권한 조건은 현재 요구에서 정한다. 공통 기준은 [작업 계약과 실행 원칙](be-harness/skills/start-workflow/references/execution-policy.md)에 있으며 BE/FE/common 패키지에 동일하게 포함된다.

## 2026-12-23 Slack·Velog 글쓰기 스킬 추가

minmos 3.1.0 (이슈 #66).

- `/minmos-harness:write-momin-slack`: 업무 공유, 스레드 답변, DM, 블로그 공유 문구를 쓴다.
- `/minmos-harness:write-momin-blog`: Velog 기술 설명, 의견, 개발 공부 조언을 쓴다.
- 둘 다 초안만 출력한다. 전송하거나 게시하지 않는다.

## 2026-12-23 하네스 줄이기: 삭제, 검사 완화, Plan 리뷰 1회, md 축소

BE 2.0.0, FE 2.0.0, common 0.32.0, minmos 3.0.0, hyeondongs 3.1.2, harness-settings 0.3.0. be·fe·common·minmos 를 같이 올린다. 섞어 쓰면 `--fs` 가 `BLOCKED:OVERLAY_SOURCE` 로 막히거나, `--hard` 가 없는 스킬을 부르거나, Plan 리뷰가 옛 절차로 돈다.

근거: 이 PC 의 실제 작업 세션 5주 기록 (2026-11-02 ~ 12-08). 사용자 결정 (2026-12-08): 하네스를 빡빡하게 가져가면 역효과다.

**1. 안 쓰는 것 삭제 (BREAKING)** — 5주 동안 0회 쓴 것.

| 지운 것 | 대신 쓰는 것 |
|---|---|
| be `request`, fe `request` (minmos `overlay/request.md` 포함) | `start-workflow` Phase 1 이 Spec 을 직접 정리한다. 인터뷰가 필요하면 `/common:ready-for-impl` |
| fe `component` | 없음 |
| common `how-to-use` | 각 플러그인 README 의 스킬 표 |
| common `commit-hard-push` | `/common:commit` → `/common:commit-push` Step 3 의 Assumption Gate → `git push` |
| common `resolve-assumption` | `/common:commit-push` Step 3 의 Assumption Gate |
| minmos `api-share-note` | 없음 |
| minmos `db-gen-committed` | `db-tools` 플러그인의 `db-gen` |
| 플래그 `--analyze`·`-a`·`--verify`·`-v` (BE), `--reflect` | 없음. 앞의 4개는 `route` 가 `BLOCKED:UNSUPPORTED_MODE:{토큰}` 으로 거부한다 |
| 성찰 Phase (BE 11, FE 10, 풀스택 10) 와 보완점 적용 | 없음. Phase 번호는 다시 매기지 않는다 (구멍으로 둔다) |
| 에이전트 be `code-analyzer`·`edge-case-analyzer`·`workflow-reflection`, fe `workflow-reflection` | 없음 |

- `submit-feedback` 은 남겼다 (다른 PC 에서 쓴 기록이 있다).

**2. helper 스크립트의 막는 검사 완화** — 마찰 기록 44건 중 30건이 helper 의 검사였다.

- `workflow_results.py record`: scope 이벤트에 `review_id`·`review_stage` 가 없으면 `scope-{iteration}`·`initial` 로 채운다.
- `workflow_scope.py`: `--owned-files` 가 `[` 로 시작하면 인라인 JSON 으로 읽는다. 그 밖에는 파일로 읽는다.
- `check_new_comments.py`: 들여쓴 Go 선언(interface method, struct field, 묶음 선언)의 문서 주석도 예외다.
- 오류 문구에 해결 방법을 더했다 (profile 의 배열 키 형식, `check-current` 의 루트 tree 갱신, `check-scope` 의 `--patch-dir` 재수집). 검사 조건은 그대로다.
- profile parser 는 바꾸지 않았다. 옛 형식 profile 은 파일을 새 형식으로 고친다.

**3. Plan 리뷰를 1회로** — 패널은 세션 30개 중 2개에서만 REJECT 를 냈다. 24개는 2회 이상 반복했다.

- BE 4.2, FE 3.2, 풀스택 4.4 는 Plan 을 1회만 리뷰한다. 반복 루프(BE 4.3, FE 3.3), Plan 깊이, `{PLAN_MAX}`, 3관점 패널, 승격 ①·⑤ 를 지웠다 (②③④⑥⑦ 번호 유지).
- 생략 조건은 유효 티어다. quick 이면 `SKIPPED:TIER_QUICK`.
- `REJECT` 이거나 축소 리뷰면 기존 승인을 재사용하지 않는다. 다시 리뷰하지 않고 사용자 승인을 받는다.
- 공통 규칙은 `codex-mode.md` §6 1곳에 있다.
- 달라지는 동작: Plan 깊이가 quick 이던 light·standard 실행은 리뷰가 0회에서 1회로 는다.

**4. `start-workflow` md 축소** — 같은 실행에서 두 번 읽는 규칙, 이유만 적은 문장, 스크립트 내부 설명을 지웠다.

| 대상 | 전 | 후 |
|---|---|---|
| BE `SKILL.md` | 44.6KB | 31.2KB |
| BE `start-workflow` md 전체 | 284.1KB | 229.4KB |
| FE `SKILL.md` | 39.3KB | 28.1KB |
| FE `start-workflow` md 전체 | 263.5KB | 226.5KB |
| 스킬·에이전트·overlay md 전체 | 1,689KB (157개) | 1,452KB (142개) |

- `tdd.md` 는 미로드일 때만, `api-contract.md` 는 API 작업일 때만 읽는다.
- 지우기 전에 남는 쪽 본문을 BE·FE·풀스택 각각 확인했다. 남는 쪽에 같은 내용이 없는 후보 3개는 지우지 않았다.
- 지운 절의 번호는 다시 매기지 않았다 (`api-contract.md` §1, `verification-tier.md` §6).

남은 한계:

- 사용 기록은 이 PC 1대의 것이다.
- Plan 리뷰를 1회로 줄인 뒤의 품질 변화는 재지 않았다.
- 작업 설명에 `-v`, `-a`, `--verify`, `--analyze` 가 따로 떨어진 토큰으로 있으면 거부된다. `--` 뒤에 쓰면 통과한다.
- 변경 전에 시작한 run 을 재개하면 상태 파일에 성찰 Phase 행과 `REFLECT` 가 남아 있다. 그 행은 건너뛴다.
- 프로젝트에 복사한 옛 minmos 오버레이는 다시 init 하기 전까지 옛 문구를 쓴다.
- 조사에서 찾은 문서 사이의 모순 6개는 고치지 않았다 (어느 쪽이 맞는지 정해야 한다).

## 2026-12-15 단독 convention-check 가 lint 를 실행하고, LLM 검사를 스크립트로 옮긴다

BE 1.22.0, FE 1.21.0.

- `/convention-check` 기본 실행(인자 없음)이 `lintCommand`·`conventionLintCommand`·`typeCheckCommand` 를 `profile.py run` 으로 실행한다. 판정·처분은 `--lint-only` 의 표를 따른다. 보고만 하고 `--fix` 는 쓰지 않는다.
- LLM 이 판정하던 검사 중 문법으로 정해지는 것을 `convention_facts.py` 의 새 check 로 옮겼다. 새 줄만 보고, 테스트·stories·생성 파일은 제외한다. 모두 보고만 한다.
  - BE·FE: `import-alias` (`[IMPORT_ALIAS]` — START 시점의 같은 import 와 다른 alias, Go·JS/TS 한 줄 import), `commit-prefix` (`[COMMIT_PREFIX]` — first-parent 커밋 제목, profile `commitPrefixes`).
  - FE: `hooks-disable` (`[HOOKS_DISABLE]`), `fe-rules` (default-conventions 1.1·1.2·1.3·5.1·5.3·6.2·6.3 — `any`·`enum`·Props `type`·Props 이름·boolean Prop 접두사·`export default`·화살표 컴포넌트·파일당 컴포넌트 1개·`lodash` 전체 import·Next.js `<img>`). `fe-rules` 는 `default-conventions` 를 적용할 때만 넘긴다.
- LLM 에 남는 것: `[Assumption]` 누락, SQL 의미 판정, 여러 줄 선언·import, 래퍼 컴포넌트, `[PREV_SESSION]`, atomic 분류, 판단이 필요한 산문 규칙, `unchecked_manifests`.
- `--lint-only` 와 품질 루프의 convention 단계는 바뀌지 않는다. 새 태그는 보고만이라 루프에서 고칠 것이 없다 (2026-12-02 에 워크플로우에서 뺀 검사다).
- minmos 는 오버레이로 같은 절차를 따른다.
- 남은 한계: `lintCommand`·`typeCheckCommand` 는 변경 범위가 아니라 프로젝트 전체를 검사할 수 있다. 로그에 변경 범위 파일이 없는 FAIL 은 `pre_existing` 이다. 새 규칙은 정규식이라 여러 줄 선언을 놓치고, 드물게 오탐한다 (예: JSX 글 안의 `: any`).

## 2026-12-12 Codex 단독 실행과 호스트 간 인계

common 0.31.0, BE 1.21.0, FE 1.20.0, minmos 2.10.1, Codex harness 1.0.0, work-log 0.7.2.

- `python scripts/build-plugins.py`로 두 설치본을 만든다. Codex는 BE, FE, 풀스택과 두 오버레이를 한 플러그인에 담았다. `work-log`는 독립 플러그인이다.
- `--resume`으로 같은 작업 트리에서 미완료 작업을 이어받는다. 두 호스트가 동일한 실행 경로와 검증 결과를 사용한다.
- [푸시 훅](common/README.md)은 Claude의 Bash·PowerShell과 Codex의 셸 호출에서 각 전송 ref와 메시지 범위를 다시 검사한다. 기존 SHA 한 줄짜리 PASS 기록은 재사용하지 않는다.
- 단일 도메인의 [테스트 계획](common/skills/start-workflow/references/review-config.md)은 설정·티어·프로필로 필수 검사를 정한다. `e2e=off`이면 FE baseline·중간 실행·리셋·최종 E2E를 생략한다. `check-current --gate-tests`는 필수 테스트의 누락과 미통과를 차단한다.
- E2E JSON은 target_id와 case_id로 누락을 확인한다. 반복 통과는 CLEAN PASS로 집계한다. FE는 Playwright·Cypress의 테스트별 결과를 기록한다. Go 재실행은 같은 ID의 중복 및 SKIP 혼재를 구분한다.

## 2026-12-07 push 전 Assumption Gate 를 hook 으로 강제

common 0.30.0. 이슈 #46.

- common 이 `PreToolUse` 명령 hook(`hooks/push_gate.py`)을 설치한다. Bash 의 `git push` 만 검사한다.
- 브랜치에 미해결 `[Assumption]` 태그가 있으면 push 를 거부하고, 태그 목록과 `/common:commit-push` Step 3 안내를 돌려준다.
- 검사는 `git_checks.py assumptions` 와 같다. base 는 `origin/HEAD`, 메시지 범위는 `@{upstream}` (없으면 base).
- 스킬의 Gate 가 PASS 하면 head SHA 를 git dir 의 `harness-assumption-pass` 에 기록한다. 같은 HEAD 면 hook 이 push 를 허용한다 (검토한 리터럴 태그용).
- mod 의 `tool.call` 은 쓰지 않는다. Bash 의 백그라운드 전환이 유지된다.
- 남은 한계: `origin/HEAD` 가 없거나 git 저장소가 아니면 검사하지 않는다. `git -C dir push` 의 dir 은 보지 않고 hook 의 cwd 로 검사한다. hook 의 `if` 필드를 무시하는 빌드에서는 모든 Bash 호출마다 python 이 1번 실행된다.

## 2026-12-07 E2E 리포트: 검증 인프라 수정은 "수정 후 통과"에서 뺀다

BE 1.20.1. 이슈 #51.

- `render_e2e_report.py`: 모든 수정의 귀속이 `검증 인프라` 인 TC 는 `PASS (after N infra fixes)` 로 따로 센다.
- 직답의 "수정 후 통과" 는 제품 코드 수정(본 변경 코드·혼합·미분류)이 있는 TC 만 센다. 검증 인프라 수정 후 통과는 직답을 낮추지 않고 사유 줄에만 적는다.
- 바꾸지 않은 것: 경성 결함 규칙(`INCONCLUSIVE(수정 없이 재시도 통과)` 등)은 그대로다.

## 2026-12-07 루프 상한을 난이도별 최대 3회로

BE 1.20.0, FE 1.19.0, common 0.29.0, minmos 2.10.0. `start-workflow` 안의 루프 상한을 티어(하 = quick, 중 = light, 상 = standard)로 나누고 3회를 넘지 않게 했다.

| 루프 | quick | light | standard | 전 값 |
|---|---|---|---|---|
| Plan 검증 `{PLAN_MAX}` (BE 4.3, FE 3.3) | 0 | 2 | 3 | 0 / 3 / 5 |
| 풀스택 Plan 검증 (4.4) | — | — | 3 | 5 |
| 품질 루프 `{QL_MAX}` | 2 | 2 | 3 | 같음 |
| BE 8.6 `e2e-test-loop` (워크플로우 안) | 생략 | 2 | 3 | 생략 / 3 / 5 |
| FE 7.4 `test-loop` (워크플로우 안) | 2 | 2 | 3 | 5 / 5 / 5 |
| minmos 품질 리뷰 `{REVIEW_MAX}` | 생략 | 2 | 3 | 생략 / 2 / 4 |

- 상한 도달 뒤의 "N회 추가" 선택지를 지웠다 (BE 4.3, FE 3.3, 풀스택 4.4, minmos 품질 리뷰). 선택지는 "현재 상태로 진행 / 중단" 2개다.
- Plan 검증 루프의 "동일 이슈 3회 반복 지적" 안전장치를 지웠다. 상한 3회에서는 항상 상한 회차와 같은 시점이고, "응답 후 재개"가 상한을 넘는 경로가 된다.
- `/be-harness:e2e-test-loop`, `/fe-harness:test-loop`: 새 플래그 `--max-iter N`. 워크플로우가 티어 값을 넘긴다 (`e2e=off` 에서도 넘긴다). 단독 실행의 기본값(5회, BE `--smoke` 3회)은 그대로다.
- `/fe-harness:test-loop`: 마지막 회차에서 수정했으면 재검증 미실행을 기록하고 `UNRESOLVED` 로 끝낸다. FE 승격 ⑥ 이 이 상태를 포함한다.
- 풀스택: 승인 화면에서 통신 계약을 "수정"한 뒤의 4.4 재진입은 새 루프다 (상한 3회를 새로 센다). 전에는 상한을 공유했다.
- 승격 ①: light 상한 2회 소진 → standard, `{PLAN_MAX}` = 3, 카운터 승계 (1회 추가). minmos 리뷰의 승격 뒤 잔여 = 3 − 사용.
- 근거: 사용자 결정 (2026-12-07). [FreeHand](https://github.com/microsoft/FreeHand) 검토 뒤에 루프 상한을 유지하되 줄이기로 했다. 2026-11 실측에서 `start-workflow` 의 비용은 플러그인 없는 조건의 8.8배였다.
- 남은 한계: 이 변경의 비용·품질 효과를 재지 않았다. light Plan 이 2회 안에 APPROVE 를 받지 못하면 승격 ① 로 T 도 standard 가 된다 (전보다 자주 일어난다). 프로젝트에 복사한 옛 minmos 오버레이는 다시 init 하기 전까지 옛 값을 쓴다. 변경 전에 시작한 run 은 다음 회차부터 새 표를 쓴다. standard 에서 E2E 가 상한까지 실패해도 품질 루프에 BLOCKED 코드가 없는 기존 문제는 고치지 않았다. Codex 리뷰를 쓰지 못해서 Claude 패널 3관점으로 검토했다.

## 2026-12-06 에이전트 model·effort 인자와 Phase 표시의 규칙 문장

BE 1.19.2, FE 1.18.2, common 0.28.2. `start-workflow` 의 Agent 호출에 `model`·`effort` 인자와 Phase 표시가 들어가도록 규칙 문장을 고치고, 지켜진 수를 집계에 더했다.

- Model / Effort 선택 규칙(BE·FE·풀스택): "작업 복잡도에 맞춰 정한다" 를 "이 스킬은 모든 Agent 호출에 표의 `model`과 `effort`를 요구한다" 로 바꿨다. `effort` 인자는 호스트 Agent 도구에 그 인자가 없을 때만 생략한다. 프롬프트의 `배정 model/effort` 줄은 인자를 대신하지 않는다. 등급표의 값은 그대로다.
- Agent 호출의 `description` 은 `Phase {번호}` 로 시작한다. Plan 검증 루프 패널의 지시문(`codex-mode.md`)에도 인자와 `description` 규칙을 넣었다.
- `scripts/phase_cost.py`: 에이전트 행의 Phase 를 프롬프트에 없으면 `description` 의 시작에서 읽는다. "합계와 한계" 에 `에이전트 인자: model N/M · effort N/M` 과 `Phase 표시가 있는 에이전트: N/M` 을 더했다 (`--json` 은 `agentArgs`). 분모는 main 이 직접 부른 에이전트 중 main 칸이 `pre` 가 아닌 것이다.
- 근거: 2026-12-01 ~ 12-06 의 실제 BE 세션에서 규칙이 있는 버전(1.16.0 ~ 1.19.0)의 Agent 호출 97개 중 `effort` 인자는 15개, `model` 인자는 83개, Phase 표시는 3개였다. 넣은 `effort` 15개는 모두 그대로 실행됐다. 13개 호출은 프롬프트에 `배정 model/effort` 를 쓰고 인자는 뺐다. Plan 리뷰 패널 호출 53개 중 `effort` 인자는 2개였다.
- 남은 한계: 이 변경도 문장을 바꾼다. 2026-11-30 의 문장 변경 뒤에도 전달률은 15% 였다. 새 문장으로 전달률이 오르는지는 재지 않았다. 다음 실제 실행의 요약 2줄로 확인한다. 인자가 지켜지면 opus 에이전트는 medium 에서 high·xhigh 로 올라 비용이 늘 수 있다. 프롬프트 템플릿의 `model:`·`effort:` 자리는 바꾸지 않았다. Codex 위임 호출에는 `description` 이 없다.

## 2026-12-06 테스트 실패 요약의 잘림 표시와 빈 메시지 처리

BE 1.19.1, FE 1.18.1. `test_failures.py` 의 Playwright 진단 문장 2가지를 고쳤다.

- 잘림 표시: 진단 문장 4곳이 80자·120자에서 표시 없이 잘렸다. 이제 잘린 문장 끝에 `…` 를 붙인다 (`clip()`). 시그니처 표시(`display()`)는 전과 같다.
- 빈 메시지: Playwright JSON 의 최상위 `errors` 항목에 `message` 가 없거나 비어 있으면 파서가 예외로 끝났다. 이제 `Playwright 전역 오류: (메시지 없음)` 을 적는다.
- 근거: 2026-12-06 하네스 감사에서 찾았다. 빈 메시지 4종(`""`, `None`, 키 없음, 빈 문자열 항목)으로 예외를 재현했다. 테스트 사례 1개를 추가했다.
- 남은 한계: 실제 Playwright 실행에서 `message` 가 없는 오류가 나오는 빈도는 재지 않았다.

## 2026-12-02 ponytail 규칙 적용

BE 1.19.0, FE 1.18.0, common 0.28.1. [ponytail](https://github.com/DietrichGebert/ponytail) 의 규칙 중 하네스에 없던 4가지를 넣었다.

- 실행 원칙(`execution-policy.md`): 요구를 완전히 충족하는 첫 대안을 고른다 (기존 코드·패턴 → 표준 라이브러리·플랫폼 기능 → 이미 설치된 의존성 → 새 코드). 이 변경이 깨는 호출자·테스트·fixture 는 그 워크플로우의 수정 권한 안에서 같이 끝낸다.
- 줄이지 않는 것: 신뢰 경계의 입력 검증, 데이터 손실을 막는 에러 처리, 보안, 접근성은 Spec 이 정한 것과 옮기는 코드에 이미 있는 것을 빼지 않는다. Spec 에 없는 관측 동작(새 거부 조건·새 응답)은 더하지 않고 `[Assumption]` 으로 보고한다. ponytail 원문("절대 줄이지 않는다")보다 좁다. Spec 이 상한이기 때문이다.
- 구현 단계의 대안 순서는 항상 적용한다. `ready-for-impl --ponytail` 은 Spec 단계의 질문만 켠다.
- `fix-workflow` Step 5: 고치기 전에 고칠 함수의 호출자를 찾고 호출자 수를 원인에 적는다. 다른 호출자의 기대 결과를 요청 원문·기준 문서로 정할 수 있을 때만 공유 코드에서 1번 고친다. 리뷰가 같이 고쳐진 호출자의 적은 결과와 실제 변화를 대조한다.
- 주석 lint(`check_new_comments.py`): 새 주석의 접두사로 `shortcut:` 을 받는다 (`// shortcut: {한계}, {바꿀 조건}`). ponytail 을 같이 켠 세션의 주석이 품질 루프에서 다시 고쳐지지 않는다. 블록 2줄 상한과 Spec ID 금지는 그대로다.
- `docs/workflow-ablation.md` 5절: 후보 지표 3개(숨긴 검사 통과, 넣은 버그의 검출률, 코드 크기)와 짝 비교 규칙을 더했다. 2026-11 과제는 Bare 의 통과율이 96~100% 라서 조건을 가르지 못했다.
- 근거: ponytail 의 벤치마크(39 과제, 조건마다 5회)는 코드 -53%, 비용 -26%, 숨긴 검사 통과 97% 대 96% 를 보고한다. 제작자가 직접 쟀고 Bash 를 끈 조건이다. 2026-11 3차 실험의 ponytail 조건은 비용 0.7배, 체크리스트 34/36 이었다 (표본 1개).
- 남은 한계: 이 규칙들의 효과를 재지 않았다. 호출자 규칙은 실행으로 확인하지 않았다 (eval 사례가 Step 3 에서 멈춘다). 호출자 규칙은 `fix-workflow` 에만 있다. `init` 으로 프로젝트에 복사한 옛 `check_new_comments.py` 는 `shortcut:` 을 오류로 본다. 다시 복사한다.

## 2026-12-02 verify 스킬 유지와 lite·fix 의 실행 확인

common 0.28.0. 만든 verify 스킬을 낡지 않게 유지하는 스킬을 추가했다. `lite-workflow`·`fix-workflow` 가 verify 스킬로 바뀐 기능 1개를 실행해서 확인한다.

- `/common:maintain-verify-skill [앱 이름]`: verify 스킬과 기능 지도를 코드와 대조한다 (틀, 색인, 근거, 연결, 쓰기 분류). 마지막 실행 확인 commit 뒤에 근거 파일이 바뀐 기능만 소스를 다시 읽는다. 모든 기능을 1개씩 조작해 통과·지도 오류·제품 결함·도달 불가로 판정한다. 통과가 아닌 기능에는 `- 실행하지 않음` 줄을 남긴다. 편집 범위는 verify 스킬 폴더뿐이다. 직접 입력할 때만 동작한다.
- `lite-workflow` Step 5, `fix-workflow` Step 6: `.claude/skills/verify-*/SKILL.md` 가 있을 때만 `create-verify-skill/references/workflow-run.md` 를 읽는다. 바뀐 파일을 기능 파일의 근거 경로와 대조해 기능 1개를 고르고 조작한다. 결과는 통과 / 실패(수정 한도를 같이 쓴다) / 지도 갱신 필요 / 미검증 / 해당 기능 없음이다. verify 스킬이 없으면 파일 찾기 1회만 더한다.
- 띄우기 전 확인: verify 스킬이 `초안` 이면, 다른 worktree 의 스킬이면, 바뀐 파일이 연결 표의 근거 폴더 아래에 있으면, 수용 예외에 "외부 서비스 연동 변경" 이 있으면 앱을 띄우지 않는다.
- 쓰기: `- 조작하지 않음:` 줄의 하위 기능과, 로컬·일회용이라고 적지 않은 쓰기 명령은 실행하지 않는다. verify 스킬·기능 지도·마이그레이션을 건드리지 않는다.
- 구조 검사 `verify_map.py` 규칙 7: `검증 상태` 가 `실행 확인` 이면 `- 실행하지 않음` 줄이 없는 기능 파일이 1개 이상이어야 한다.
- `start-workflow`·`e2e-test`·be·fe·minmos·hyeondongs 는 바꾸지 않았다.
- 실제 프로젝트에서 실행한 결과는 PR 에 기록한다.
- 근거: pstack 의 `maintain-verification-skill` (기능 단위의 소스 대조 + 실제 조작 + 증명된 수정만) 을 따랐다. 다른 점: 기능마다 읽기 전용 에이전트를 띄우지 않는다. 바뀐 기능만 메인 세션이 다시 읽는다 (비용).
- 남은 한계: 비용·품질의 효과를 재지 않았다. 기능 파일의 근거 경로에 없는 파일(예: usecase)만 바꾼 변경은 `해당 기능 없음` 이 된다. 근거에 없는 새 파일이 여는 새 외부 연결은 기동 뒤의 나가는 연결 확인만 잡는다. 기능 파일을 자동으로 더하지 않는다.

## 2026-12-02 실행 검증 스킬 생성기 create-verify-skill

common 0.27.0. 프로젝트마다 다시 실행할 수 있는 검증 절차와 기능 지도를 만드는 스킬을 추가했다.

- `/common:create-verify-skill [앱 이름]`: 프로젝트의 `.claude/skills/verify-{app}/` 에 띄우기·점검·조작·증거·정리 스킬과 `features/` 기능 지도(색인 + 기능 파일 3~5개)를 만든다. 만든 스킬을 1번 끝까지 실행하고 결과를 `검증 상태` 줄에 적는다. 직접 입력할 때만 동작한다. 커밋하지 않는다.
- 안전: 앱이 여는 외부 연결마다 처리(로컬·일회용 / 끔 / 스텁 / 원격 읽기 전용)를 근거와 함께 정한다. 정할 수 없으면 `BLOCKED:VERIFY_TARGET_UNSAFE`. profile 포트를 쓰지 않고 리슨 PID 를 확인한다. 증거에 토큰·env 값을 저장하지 않는다.
- 구조 검사 `verify_map.py check --dir`: frontmatter, 절 순서, `검증 상태` 줄, 기능 지도 링크와 파일의 1:1, 기능 파일의 H2, 남은 `{{FILL:` 자리. 내용의 옳고 그름은 실행이 확인한다.
- 증거 폴더: `harness_store.py resolve` 의 `base` 와 `project` 로 `{base}/verify/{project}/{날짜-시각}/`.
- 첫 실제 실행의 결과는 PR 에 기록한다.
- 근거: pstack 의 `create-verification-skill` 구조(실행 절차 5절 + 사용자 관점의 기능 지도 + 1회 실행 증명)를 따랐다. 기존 E2E 는 이번 diff 의 엔드포인트만 조작하고 기능 목록을 저장하지 않는다. `lite-workflow`·`fix-workflow` 는 E2E 를 실행하지 않는다.
- 남은 한계: 비용·품질의 효과를 재지 않았다. 지도가 낡았는지 점검하는 유지 스킬이 없다. 워크플로우(`start-workflow`·`e2e-test`·`lite-workflow`·`fix-workflow`)가 기능 지도를 읽지 않는다. `.claude/` 를 ignore 하는 저장소에서는 worktree 마다 따로 생긴다.

## 2026-12-02 근거 있는 지적만 수정, convention lint, fix-workflow

BE 1.18.0 / FE 1.17.0 / common 0.26.0 / minmos 2.9.0. 품질 루프의 에이전트 호출과 반복을 줄였고, 버그 수정용 가벼운 경로를 추가했다.

- 실행 원칙(`execution-policy.md`)에 규칙 3개: 가장 작은 변경, 위임받은 에이전트는 기준을 더하지 않는다, 수정 단계는 근거가 있는 지적만 고친다. 근거는 실패한 명령의 출력, 결정적 스크립트의 finding, 추적 ID·계약 위반, 기준 문서의 조항 인용, 리뷰어가 file:line 과 실패 경로를 제시한 결함이다. 근거가 없는 제안(단순화·구조·이름)은 보고에 남긴다.
- convention (BE 8.3 / FE 7.3 / 풀스택 ③): 에이전트 대신 Bash 가 `convention_facts.py`, `check_new_comments.py`, `conventionLintCommand` 를 실행한다. `COMMENT_STYLE`·`SQL_PATTERN`·`conventionLintCommand` 실패만 수정 단계로 간다. `NEW_DEPENDENCY`·`COMPONENT_PATH` 는 보고만 한다. `/convention-check --lint-only` 가 같은 절차를 실행한다.
- simplify (BE 8.2 / FE 7.2 / 풀스택): 루프가 끝난 뒤 1회 dry-run 으로 찾고 보고서의 `미적용 제안` 에만 적는다. standard 에서만 실행한다. 후보를 고치지 않는다.
- profile: 새 키 `conventionLintCommand`. 프로젝트 profile 에 이 키가 없으면 `~/.claude/{be|fe}-harness.local.md` 에서 이 키만 읽는다 (출처 `global`). `profile.py run` 의 출력에 `diagnostics` 가 있다.
- minmos: 구현 뒤 Codex 품질 리뷰의 입력에 컨벤션 문서를 더했다. 근거 있는 항목이 0건인 REJECT 는 CONCERN 으로 처리한다.
- `/common:fix-workflow`: 재현 케이스(`RC`) → 실패하는 재현 → 가장 작은 수정 → 같은 재현 통과 → 읽기 전용 리뷰 1회 → 로컬 커밋. 직접 입력할 때만 동작한다. 재현되지 않으면 `BLOCKED:NOT_REPRODUCED` 로 끝낸다.
- 워크플로우에서 없어진 검사 (LLM 이 판정하던 것): `[Assumption]` 태그 누락, SQL `IN`/`<=` 의미 판정, import alias, `[HOOKS_DEPS]`(react-hooks lint 가 없을 때), `[PREV_SESSION]`, atomic 분류, 산문 컨벤션(`default-conventions`, `CLAUDE.md`). 남는 곳: 단독 `/convention-check`, BE Verify V4, minmos Codex 품질 리뷰.
- 근거: 2026-11 실측에서 `start-workflow` 의 비용은 플러그인 없는 조건의 8.8배였고 기능 통과 수는 차이가 없었다. Cursor 의 pstack 플러그인과 구조를 비교했다: 증명된 지적만 수정, 작업 종류별 짧은 경로, 가장 작은 변경, 워커가 기준을 더하지 않음. pstack 의 효과를 잰 공개 자료는 없다.
- 남은 한계: 비용과 품질의 변화를 재지 않았다. 2026-11 실측에서 하네스의 리뷰 점수가 높았던 항목은 "구조"와 "일관성"이고, 이번 변경은 그 종류의 지적을 고치지 않는다. 점수가 내려갈 수 있다. 예전 동작과 비교하는 방법은 `docs/workflow-ablation.md` 4절이다. `fix-workflow` 의 eval 사례는 1회 실행했다 (grader 3개 통과, 플러그인 없는 조건과 비교하지 않았다).

## 2026-11-30 Read-back 의 Plan 타입과 Scope Review 순서 (#52)

BE 1.17.0 / FE 1.16.0 / common 0.25.4. Read-back 에이전트의 시작 컨텍스트를 줄였고, Scope Review 가 검사 결과를 기다리지 않아 다시 실행되던 문제를 고쳤다.

- Read-back(BE 8.8 / FE 7.7 / 풀스택 8.1 계약 복원 2개): 내장 `Plan` 타입으로 실행한다. 타입 규칙의 정본은 `codex-mode.md` §6 이다. 호스트가 이 타입을 거부하면 `general-purpose` 로 바꾼다.
- 사망 재시도: `Plan` 타입 에이전트가 사망 규약에 걸리면 재시도는 타입만 `general-purpose` 로 바꿔 실행한다. Plan 리뷰 패널에도 적용된다.
- BE 품질 루프의 순서: 8.1(빌드·lint·테스트, 회귀 대조)을 먼저 실행하고, 그 뒤 8.2+8.3 스캐너와 8.4 Scope Review 를 한 메시지에서 호출한다. 8.1 이 실패해도 호출한다. `pending_8.1` 근거 값과 "8.1 이 실행 중이어도 시작할 수 있다"를 없앴다.
- 근거: 첫 요청의 컨텍스트는 `general-purpose` 약 112k, `Plan` 약 27k 였다 (이 기기). 실행 1개의 세션 로그에서 8.4 가 8.1 결과보다 2분 먼저 시작했고 같은 에이전트가 4번 실행됐다. 코드 불일치는 0건이었다.
- 사전 확인 (`Plan` 타입, sonnet, 1회): Read-back 프롬프트가 정한 형식대로 출력했다.
- 넣지 않은 것: 8.2+8.3 품질 스캔의 `Plan` 타입. 확인 실행 3개 중 1개가 임시 파일을 만들었고, 1개가 Skill 도구 대신 플러그인 캐시의 옛 버전 스킬 파일을 읽고 테스트를 실행했다. minmos 의 구현 뒤 품질 리뷰도 넣지 않았다 (오버레이 문서 3곳이 타입을 적는다).
- 남은 한계: 비용·시간·품질의 변화는 재지 않았다. 8.1 과 스캐너가 겹쳐 실행되지 않으므로 품질 루프의 시간이 8.1 만큼 늘 수 있다. haiku·opus 의 `Plan` 타입 출력 형식은 확인하지 않았다. 플러그인 에이전트의 시작 컨텍스트(약 77k)는 줄지 않는다.

## 2026-11-30 light 의 Plan 보강 생략과 루프 상한

BE 1.17.0 / FE 1.16.0. Plan 깊이 light 가 standard 보다 리뷰 에이전트를 더 쓰던 문제를 고쳤다.

- Plan 보강(BE 4.2 / FE 3.2): 리뷰어가 Claude 패널(`REVIEW` 의 `plan` 이 `claude`)이면 light 도 건너뛴다 (`SKIPPED:PLAN_PANEL`). light 의 패널에는 "기존 코드 영향" 관점만 더한다. 금지 조건이 있으면 standard 와 같게 더한다.
- light 의 Plan 검증 루프 상한: 2회 → 3회 (리뷰어와 무관). 보강을 빼도 승격 ① 전의 리뷰 횟수가 그대로다.
- 근거: 같은 과제의 실행 2개(리뷰어 = Claude 패널)에서 standard 는 보강 0개 + 2회 × 3개 = 6개, light 는 보강 1개 + 3회 × 3개 = 10개였다. 집계는 `scripts/phase_cost.py`.
- 넣지 않은 것: 2회차부터 리뷰어를 1개로 줄이는 안. 이 기기의 실행 15개에서 2회차 이후에 지적이 나온 회차는 19개였고, 그중 16개에 Critical·Major·High 지적이 있었다.
- 남은 한계: 비용과 리뷰 품질의 변화는 재지 않았다. 리뷰어가 Codex·Gemini 인 light 는 보강을 그대로 실행하므로 루프가 최대 1회 늘 수 있다.

## 2026-11-30 티어 자동 판정: 질문 제거, 조건 완화, 판정 기록

BE 1.16.0 / FE 1.15.0 / common 0.25.3. `start-workflow` 가 난이도를 묻지 않고 자동 판정한다. 자동 판정이 standard 를 덜 내도록 조건을 완화했고, 판정의 원인과 결과를 보고서에 남긴다.

- 시작 질문 제거: 선언(`--tier`, `작업 난이도: 하|중|상`)이 없으면 묻지 않고 Plan 초안의 사실로 판정한다. 자연어 선언끼리 값이 다르면 높은 쪽을 쓴다.
- 구조·범위 요소(파일 수, 레이어·컴포넌트 수, 엣지 케이스, 기존 동작 변경 범위): '높음'이 이 요소뿐이면 light 다. 기존 동작 변경의 '높음'은 변경 영역에 단위와 E2E 테스트가 모두 있을 때만 허용한다(테스트 쪽 티어). 구현 중 소스 수가 승인한 수의 2배를 넘으면 허용을 끈다. quick 조건은 그대로다.
- 금지 조건 정의: "외부 서비스 연동 변경"에서 기존 클라이언트의 읽기 전용 호출·응답 필드 추가를 뺐다. 상태를 바꾸는 호출은 금지 조건이다. "개인정보 처리"는 새 수집·저장, 새 대상 노출, 마스킹 해제·로그·캐시·내보내기·외부 전송이고, 제외하려면 근거(파일:줄)가 필요하다.
- Plan 깊이: 금지 조건이 1개이면 그 조건의 대응 요소와 구조·범위 요소의 '높음'을 빼고 판정한다(light 가능, quick 불가). 2개 이상이면 standard 다. 이때 Plan 보강에 데이터 정합성 · 보안(FE: 상태 정합성 · 접근성) 관점을 더한다. 테스트 쪽 티어는 금지 조건이 있으면 standard 그대로다.
- 판정 기록: Workflow Report 에 `티어 판정 기록` 1줄(규칙 버전, 원인, 적용된 완화, Plan 리뷰 회차, 승격, 구현 뒤 수정 건수)을 남긴다. `scripts/tier_review.py` 가 원인별·완화별로 모은다.
- 근거: 과거 판정 24개에서 자동 계산 티어는 standard 23개, quick 1개, light 0개였다. 원인은 금지 조건 16개, 요소의 '높음' 7개였다. 프로덕션 +161줄 실행이 파일 9개·레이어 4개·기존 동작 변경으로 standard 가 됐고, 그 실행에서 Plan 리뷰는 큰 지적 4건을 냈지만 E2E·Read-back·품질 루프의 제품 결함은 0건이었다.
- 남은 한계: 새 규칙으로 실행한 워크플로우의 비용과 품질은 재지 않았다. "읽기 전용 호출"·"새 대상"의 판정과 `티어 판정 기록` 줄은 모델이 쓰는 값이다. 종합 난이도(에이전트 등급표의 입력)와 풀스택 경로, `lite-workflow` 의 중단 조건은 바꾸지 않았다. 전역 지침에 "착수 질문" 문구가 있으면 사용자가 직접 고친다.

## 2026-11-30 에이전트 model·effort 전달과 Phase 추적 (#41, #45, #46)

BE 1.15.1 / FE 1.14.1 / common 0.25.2. `start-workflow` 의 등급표가 실제로 적용되게 하고, 진행 표시의 Phase 를 Agent 호출에서 읽는다.

- Model / Effort 선택 규칙(BE·FE·풀스택): 배정한 `model`·`effort` 를 Agent 도구의 인자로 전달한다. `model` 인자는 생략하지 않는다. 등급표의 값은 그대로다.
- `scripts/phase_cost.py` 표 1에 `배정`·`실행` 칸을 더했다. 배정은 Agent 호출의 인자, 실행은 에이전트 로그의 값이다. main 의 실행 값은 "합계와 한계"에 나온다.
- common 진행 표시: main 의 `Agent`·`Task`·`mcp__codex__codex` 호출에서 현재 Phase 를 읽는다. 상태 파일의 `Current Phase` 가 바뀌면 파일 값이 이긴다. band·status line·사용량 기록의 Phase 가 함께 맞게 된다 (#45).
- 근거: 실제 BE 실행 3개의 Agent 호출 63개 중 `effort` 인자를 넣은 것은 0개, `model` 을 넣지 않은 것은 10개였다. opus 는 모두 medium 으로, sonnet 은 요청 274개 중 187개가 high 로 실행됐다. 상태 파일의 `Current Phase` 는 만들 때 1번만 쓰였다.
- 남은 한계: 모델이 바뀐 문장대로 `effort` 인자를 넣는지와 비용·품질 변화는 재지 않았다. effort 가 적용되면 opus 에이전트는 medium 에서 high·xhigh 로 올라 비용이 늘 수 있다. main 이 직접 실행하는 Phase 와 Phase 표시가 없는 호출은 추적되지 않는다. 측정 결과로 배정을 바꾸는 일(#41)과 Gate·상태 기록을 hook 으로 옮기는 일(#46)은 하지 않았다.

## 2026-11-30 Plan 리뷰 비용 줄이기

BE 1.15.0 / FE 1.14.0 / common 0.25.1 / minmos 2.8.2. `start-workflow` 의 Plan 리뷰 에이전트 수와 시작 컨텍스트를 줄였다.

- Plan 보강(BE 4.2 / FE 3.2): Plan 깊이가 standard 이고 리뷰어가 Claude 패널(`REVIEW` 의 `plan` 이 `claude`)이면 건너뛴다 (`SKIPPED:PLAN_PANEL`). 그 외의 standard 는 6개(3개 × 2배치) 대신 3개로 실행한다. light 와 quick 은 그대로다.
- 건너뛴 실행은 검증 루프 패널의 3관점에 보강의 관점을 더한다. 정합성·보안(FE: 상태 정합성·접근성) 슬롯은 `Complex` 등급 이상이다.
- Plan 리뷰 에이전트는 내장 `Plan` 타입으로 실행한다 (`codex-mode.md` §6). 호스트가 이 타입을 거부하면 `general-purpose` 로 바꾼다. 풀스택의 Plan 검증 루프 패널에도 적용된다.
- 프로젝트 오버라이드가 검증 루프를 끄거나 보강에 리뷰 규칙을 더했으면 건너뛰지 않는다.
- 근거: 실제 BE 실행 3개(standard, 리뷰어 = Claude 패널)에서 보강은 비용의 13.1%, 검증 루프 패널은 10.4%였다. 첫 요청의 컨텍스트는 `general-purpose` 약 112k 토큰, `Plan` 타입 약 28k 토큰이었다. 집계는 `scripts/phase_cost.py`.
- 남은 한계: 비용이 실제로 줄었는지와 리뷰 품질이 바뀌었는지는 재지 않았다. 보강을 빼면 검증 루프의 반복이 늘 수 있다. FE·Codex·Gemini 경로는 표본이 없다.

## 2026-11-30 lite-workflow (직접 호출 전용)

common 0.25.0. 작은 변경과 새 시제품용 가벼운 경로를 추가했다.

- `/common:lite-workflow`: 수용 기준(`AC`/`EC`) → 구현+테스트 → 읽기 전용 리뷰 1회 → 로컬 커밋. 상태 파일·RUN 폴더·evidence·Plan 루프·PR gate·티어가 없다.
- 직접 입력할 때만 동작한다 (`disable-model-invocation: true`). `start-workflow` 는 이 스킬로 보내지 않는다. 다른 스킬·override·규칙 파일에서 부를 수 없다.
- 중단 조건(스키마·데이터 마이그레이션, 인증·인가·개인정보, 결제, 공유 미들웨어·DI·디자인 시스템, Breaking change, 외부 연동): 대화형은 1회 묻고, 비대화형은 `BLOCKED:LITE_FORBIDDEN` 으로 끝낸다.
- 근거: 2026-11 실측에서 `start-workflow` 의 비용은 플러그인 없는 조건의 8.8배였고 quick 티어도 7.6배였다. 기능 정확도의 차이는 확인하지 못했다.
- eval: `common/evals/lite-workflow/` 에 명세와 행동 사례 1개(교차 EC). `trigger` 사례는 없다 (모델이 부르지 않는 스킬이다).
- 남은 한계: lite 의 비용과 품질은 재지 않았다. 측정 절차는 `docs/workflow-ablation.md` 6절.

## 2026-11-30 교차 EC 규칙

BE 1.14.2 / FE 1.13.2 / common 0.24.1. 기존 상태 제약과 새 동작이 만나는 경우를 Spec 에 적게 했다.

- 규칙: 기존 대상에 새 동작을 더하면 새 동작마다 교차 EC 1행을 적는다. 그 대상의 기존 상태 제약(취소 불가·잠김·만료·권한 없음 등) 중 새 동작과 만나는 것마다 진입점과 실행 결과를 적는다. 요청 원문이 부분 적용을 정하면 진입점을 남긴다.
- 위치: `execution-policy.md` "검증과 종료" (be 정본, fe·common 사본). `start-workflow`·`request`·`ready-for-impl`·풀스택 Phase 1 이 모두 이 문서를 읽는다. 풀스택은 `contract-templates.md` 에 `F-nn` 행 반영 문장 1개를 더했다.
- 근거: 2026-11 실측의 체크리스트 항목 W-07. 화면이 취소할 수 없는 예약의 취소 버튼을 숨겨서 새 동작(시리즈 취소)의 진입점이 없어졌다. 계약·테스트·리뷰를 거친 실행 4개에서 같은 실패가 났다.
- 새 Phase·에이전트·검사는 없다. EC 수가 늘어 티어가 오르지 않게 "새 동작마다 1행"으로 정했다.
- 남은 한계: 이 규칙이 실제로 실패를 줄이는지는 재지 않았다. 측정 절차는 `docs/workflow-ablation.md`.

## 2026-11-25 스킬 description 예산·페이퍼컷·eval 파일럿

BE 1.14.1 / FE 1.13.1 / common 0.24.0 / minmos 2.8.1 / hyeondongs 3.1.1 / work-log 0.7.1 스킬을 늘리는 대신 줄이고 평가하는 장치를 넣었다 (Uber 의 스킬 평가 글을 참고했다). 정본 문서는 [docs/skill-evals.md](docs/skill-evals.md).

- description 예산: 스킬 53개의 `description` 을 기능 1문장 + 트리거 2개 기준으로 줄였다 (합계 7,808자 → 4,598자). `scripts/check_contracts.py` 가 120자 상한을 검사한다. `claude plugin details` 기준으로 항상 로드되는 토큰은 6개 플러그인 합계 약 8,200 → 약 5,500 이다.
- 페이퍼컷: common mod 가 `harnessPapercut` 컨텍스트 블록을 넣는다. 에이전트는 스킬 실행 중 마찰(틀린 지시, 설명과 다른 명령 결과, 우회)을 `common/hooks/papercut.py record` 로 기록한다. 저장소 밖 로컬 JSONL 이며 자동으로 외부에 보내지 않는다. `/common:submit-feedback --papercuts` 가 기록을 제출 항목으로 바꾼다.
- eval 파일럿: `{plugin}/evals/{skill}/` 에 명세(`spec.md`)와 `claude plugin eval` 사례를 둔다. common 은 트리거 10개·행동 2개, be-harness 는 트리거 4개·행동 1개다. CI 에는 넣지 않는다 (모델 실행 비용).
- 본문: be/fe `start-workflow` 의 `흐름 요약`(Phase 본문과 중복)을 지웠다. `## Language Rule` 섹션 25곳을 `**Language**:` 한 줄로 바꿨다. `ready-for-impl` 에서 AskUserQuestion 도구 제약을 다시 쓴 구절을 지웠다.
- 작성 규칙: `docs/skill-authoring.md` 에 description 상한, "모델이 이미 아는 내용을 쓰지 않는다", 평가·폐기 절(12절)을 추가했다.
- 검증: 고치기 전과 후에 같은 사례 17개를 실행했고 두 번 모두 17개를 통과했다 (트리거 14, 행동 3). 행동 사례의 스킬 on/off 점수는 전후가 같다 (on 1.00, off 0~0.33).
- 남은 한계: 본문은 근거가 있는 중복만 지웠다. 큰 스킬(`start-workflow`, `sync-base`, `after-meeting`, `ready-for-impl`)의 문장 단위 축소는 scaffold 가 필요한 행동 사례가 생긴 뒤에 한다. fe/minmos/hyeondongs/work-log 는 eval 사례가 없다. 페이퍼컷 블록은 Claude Code mod 전용이고, 실제 세션에서 에이전트가 기록하는 빈도는 확인 전이다. 에이전트 14개의 `description` 과 참조 문서 스킬의 `disable-model-invocation` 전환은 하지 않았다.
## 2026-11-25 harness-plugin 공통 폴더 (#38)

BE 1.14.0 / FE 1.13.0 / common 0.23.0 / minmos 2.8.0 / hyeondongs 3.1.0 / work-log 0.7.0. 문서·run 폴더·e2e 공통 스크립트의 위치를 SKILL 지시문이 아니라 helper 코드가 환경변수로 정한다. 설정이 없으면 `~/.harness-plugin/` 아래를 쓴다.

- 경로 규칙: base = `$HARNESS_PLUGIN_HOME` → `~/.harness-plugin`, doc root = `$WORK_LOG_ROOT` → `<base>/work-log/docs`, function root = `$HARNESS_FUNCTION_DIR` → `<base>/function`. env는 trim 후 절대경로일 때만 쓰고, 무시한 env는 `warnings`로 알린다(Windows는 `C:\x`·`C:/x`·UNC만 절대경로).
- `harness_store.py`(be 정본, fe·common·minmos 사본): `resolve [--ensure]`·`report-dir`·`save-doc [--prefer]`·`find-docs`. 문서는 `<doc root>/<project>/`에 덮어쓰지 않고(`-2` 접미사) 저장한다. `<project>`는 `remote.origin.url` 마지막 부분 → git common-dir 이름 → (git 아님) 폴더 이름이다.
- run 폴더: `workflow_run.py create`가 `--mode`로 profile `reportDir`를 직접 읽는다. 비었으면 RUN_DIR = `<doc root>/.harness-runs/<project>/…`, REPORT_DIR = `<doc root>/<project>/`. 값이 있으면 RUN_DIR = 시스템 temp, REPORT_DIR = 그 값. 오류는 `BLOCKED:STORE_CONFIG`. resume은 `run.json`에 기록된 REPORT_DIR을 쓴다.
- `e2e_functions.py`(be 정본, fe 사본): `list`·`run`·`add`. e2e-test Step 1.5가 `<function root>/_shared/`·`<project>/`의 manifest 스크립트를 찾아 인증·시드 준비에 `shell` 없이 실행하고, 재사용 후보는 승인 후 저장한다.
- work-log: 설정이 없으면 `<base>/work-log`를 쓴다(`configSource: default:harness-plugin`). 조회는 `pending`만 보고하고 첫 `wiki_write`·`wiki_sync`가 폴더를 만든다. `.harness-runs`는 `excludes` 설정과 관계없이 항상 제외한다. MCP manifest가 `HARNESS_PLUGIN_HOME`을 전달한다.
- ready-for-impl은 `save-doc`, doc-gen은 `resolve --ensure`의 `docDir`, api-share-note는 `wiki_resolve` + `find-docs` 후 `save-doc`, submit-feedback은 `feedback.py prepare --cwd`로 저장 위치를 helper에 맡긴다.
- Breaking: profile `reportDir` 값이 비었거나 키가 없는 프로젝트만 리포트·run 상태 위치가 저장소 안 `.claude/harness-reports`에서 `<doc root>/<project>/`·`<doc root>/.harness-runs/<project>/`로 바뀐다. 값이 적힌 프로젝트는 그대로다. 진행 중 run은 옮기지 않고 legacy 위치로 재개한다. 새 위치에는 과거 리포트가 없어 `risk_facts` 리포트 이력(티어 B축)이 0부터 시작한다.
- Breaking: doc-gen 결과가 `<프로젝트>/docs`가 아니라 `<doc root>/<project>/`에 생긴다.
- Breaking: work-log 설정이 없던 사용자는 `needsInit` 대신 `<base>/work-log` fallback을 쓴다(첫 쓰기 때 생성).
- Breaking: ready-for-impl은 Spec 저장을 `work-log:edit`에 위임하지 않는다. `--out`·`specDir` 오류 때만 경로를 묻는다.
- 주의: doc root는 `WORK_LOG_ROOT`만 본다. `.work-log.json`·XDG 설정만 쓰는 사용자는 하네스 문서가 MCP vault 밖에 저장된다. 같이 쓰려면 `WORK_LOG_ROOT`를 지정한다.
- 주의: `<project>`에 해시가 없어 이름이 같은 저장소는 같은 폴더를 함께 쓴다. `.harness-runs`는 자동으로 정리되지 않는다.
- 주의: vault가 동기화 폴더면 run 상태·리포트도 동기화된다. 비밀값을 가리지 않으므로(폴더 0700·파일 0600만) 동기화 범위를 확인한다. vault가 저장소 working tree 안이면 리포트가 untracked 파일을 만든다(`warnings`로 알림, RUN_DIR은 temp로 대체).
- 주의: Windows는 run 폴더 경로가 길어 260자를 넘을 수 있다. `LongPathsEnabled`를 켠다.

## 2026-11-25 주석 이유 판정을 Why: 접두사로 고정

BE 1.13.0 / FE 1.12.0 / common 0.22.1. 11-24 주석 규칙의 남은 한계("코드를 되풀이하는 주석" 판정은 LLM이 한다)를 결정적 검사로 바꿨다.

- 규칙 3: 새 주석 단위의 첫 본문은 `Why:` 또는 `[Assumption]`으로 시작한다. 단위는 `/* */` 하나, 연속된 `//` 줄 묶음, 줄 끝 주석이다. 단위당 1건, 첫 새 줄에 `[COMMENT_STYLE]`로 보고한다.
- 예외: 도구 지시문(`//go:`, `//nolint`, `eslint-disable`, `@type`, `#nosec` 등). Go exported 선언 바로 위에서 그 이름으로 시작하는 문서 주석(`// Load ...`)은 Go lint 관례와 충돌하지 않게 허용한다.
- convention-check의 LLM 되풀이 판정 WARN을 없앴다. 스크립트 실패(exit 2) 때만 LLM이 같은 세 규칙을 적용한다.
- Assumption 정리(`resolve-assumption`, `commit-push` Step 3.3): 코드로 알 수 없는 이유가 남으면 태그를 `Why:`로 바꾸고, 아니면 주석을 지운다. `Why:`는 확정 마커가 아니다.
- 남은 한계: init으로 이미 복사한 `.github/scripts/check_new_comments.py`는 덮어쓰지 않으므로 규칙 3이 적용되지 않는다. 기존 줄 끝 주석이 있는 코드 줄을 고치면 그 주석도 새 주석으로 본다.

## 2026-11-25 Plan 후 API 계약 확정 (#35)

BE 1.12.0 / FE 1.11.1 / common 0.22.0. 순서: Plan → API 계약 승인 → (FE 이슈) → Red 테스트 → 구현 → 빌드 체크 → 품질 루프·테스트. 4.5 뒤의 절차는 바뀌지 않는다.

- API 작업이면 Plan에 `## API Contract` 표(endpoint·auth·req/res·에러·호환성·근거 AC/EC)를 넣는다. Phase 4.4 승인 화면(ExitPlanMode 전)에서 이 표를 별도 항목으로 먼저 승인받는다. 같은 승인 절차라 두 번 묻지 않는다.
- 신규 Phase 4.5: 외부 계약 변경(신규·삭제·필드·타입·status·에러 코드 변경)이 있으면 FE 이슈 초안을 보여 준다. 승인하면 profile `frontendRepo`(owner/repo)에 `gh issue create`로 등록한다. 초안·URL은 `{RUN_DIR}/fe-issue.md`에 바로 기록하고, 같은 제목의 열린 이슈가 있으면 새로 만들지 않는다. 빈 값·거절·`gh` 실패는 `SKIPPED:*`로 기록하고 계속한다. API 작업이 아니면 `SKIPPED:NO_API_CHANGE`.
- 이슈 URL은 상태 파일 `## API Contract`, PR 본문, 최종 보고에 남는다. 등록하지 못하면 보고서가 초안 경로와 수동 등록을 안내한다.
- profile 키 `frontendRepo`(BE)를 추가했다. `profile.py`는 BE/FE 공용 사본이라 FE는 patch 범프만 했다.
- common FS: Phase 4.4 승인 화면에서 Integration Contract를 별도 항목으로 먼저 승인받는다. 수정이면 Phase 2 → 3 → 4.1~4.4를 다시 거친다. FE를 같은 실행에서 구현하므로 FE 이슈는 만들지 않는다.
- 남은 한계: 계약 표와 코드의 일치는 기존 Read-back(8.8)·E2E가 간접으로만 확인한다. doctor는 `frontendRepo` 접근 권한을 점검하지 않는다.

## 2026-11-24 ready-for-impl 인터뷰 보강 (#31)

common 0.21.0. [mattpocock/skills](https://github.com/mattpocock/skills)의 `grill-me`(본체 `grilling`) 인터뷰 방식에서 장점을 `ready-for-impl`로 옮겼다.

- 주제 라운드(R1~R6)는 유지한다. 한 번에 묻는 질문끼리는 서로 의존하지 않는다. 아직 답이 없는 질문에 기대는 질문은 다음 호출로 미룬다.
- 인터뷰 중 필요한 사실의 탐색 범위가 넓으면 background로 찾는다. 그 사실에 의존하는 질문만 기다리고 나머지는 먼저 묻는다.
- 결정을 바꿀 수 없는 미결(`모름`·`프로토타입 필요`)만 남으면 더 묻지 않고 `초안`으로 끝낸다. 주제 라운드 1개는 질문 호출 2회까지다.
- "모름"은 정식 답으로 받아 미결로 둔다. 결과물을 봐야 정할 수 있는 질문은 반복해 묻지 않고 `프로토타입 필요` 미결로 둔다.
- 권장안만 연속으로 수락하면 가장 큰 결정 1건을 한 번 더 확인한다. 범위가 크면 인터뷰 전에 묶음 분할을 먼저 묻는다.
- 질문 상한은 8회에서 12회로 올렸다. stateless 동작과 상한 없음은 가져오지 않았다. Spec 산출물과 종료 보장이 필요하기 때문이다.

## 2026-11-24 주석 규칙을 검사로 고정

BE 1.11.0 / FE 1.11.0. 에이전트는 기존 코드의 주석을 따라 쓴다. 그래서 주석 규칙을 글이 아니라 결정적 검사로 먼저 고정했다.

- 규칙: 주석은 코드·테스트·lint로 표현할 수 없는 이유만 남긴다. 새 주석 블록은 2줄 이하다. Spec 추적 ID(`AC`/`EC`/`RC`)는 주석에 쓰지 않는다.
- `check_new_comments.py`(BE/FE 동일): 새로 추가한 줄만 검사한다. Go·TS·JS의 `//`·`/* */`를 본다. 테스트·생성 파일은 제외한다. 블록 상한은 `COMMENT_MAX_BLOCK_LINES`(기본 2).
- convention-check가 이 스크립트를 실행해 `[COMMENT_STYLE]`로 보고한다. 스크립트가 실패하면 LLM이 같은 규칙을 적용한다.
- init: 스크립트·`lint-comments`(Makefile) 또는 `lint:comments`(package.json)·CI step 설치를 묻는다. 사용자가 고를 때만 바꾼다.
- 프롬프트: workflow-implementer와 default-conventions에서 새 주석은 이 규칙이 기존 관례보다 우선한다. 문서 주석은 의무가 아니다.
- unit-test: 대응 ID를 주석이 아니라 테스트 이름에 넣는다 (`TestX_AC01_…`, `it('AC-01 …')`). Test Map은 에이전트 보고 표로 만들므로 이 변경에 영향을 받지 않는다.
- 남은 한계: "코드를 되풀이하는 주석" 판정은 여전히 LLM이 한다. 문자열·정규식 리터럴 안의 `//`는 간단한 토크나이저로 구분하므로 드물게 오판할 수 있다.

## 2026-11-24 커밋 단위 사용량 측정 (#29)

common 0.20.0. 변경(git 커밋)과 Claude 사용 데이터를 연결해 기록한다. 목적: 어떤 방식을 적용하기 전과 후를 숫자로 비교한다.

- common mod 가 토큰(main/subagent·모델별)·추정 비용·활동 시간·프롬프트 패턴·후속 프롬프트·중단·거부·리뷰 호출 수를 센다.
- 커밋이 들어간 main turn 이 끝나면 `hooks/metrics.py` 가 git 정보(sha·제목·변경 줄 수)를 붙여 repo 밖 `~/.claude/harness-metrics/` 에 JSONL 로 저장한다.
- `/harness-metrics` pane 에서 label 별 커밋당 평균을 비교한다. `/harness-metrics-label <이름>` 으로 전후 구간을 나눈다. label 이 없으면 플러그인 버전으로 묶는다.
- 남은 한계: 중단 turn 은 토큰이 없다. Claude 밖 커밋은 기록하지 않는다. "수정 요청"은 대리 지표다. 실제 세션에서의 표시는 수동 확인 전이다.

## 2026-11-24 mods 전체 적용 (#27)

BE 1.10.0 / FE 1.10.0 / common 0.19.0 / minmos 2.7.0 / work-log 0.6.0 / harness-settings 0.2.0. Claude Code mod(hooks 모듈)를 각 플러그인에 넣었다. 스킬 동작은 바뀌지 않는다.

- common·work-log: SessionStart `printf` command hook 을 mod 로 교체했다. 같은 `harnessLanguage` 블록이라 둘 다 설치해도 한 번만 들어간다.
- common: 워크플로우 진행 표시. band `▶ BE · Phase 8 - 품질 루프`, status line, `/harness-progress` pane(Phase 표). `workflow_run.py` 출력과 상태 파일을 읽는다.
- be/fe: `/be-harness-profile`·`/fe-harness-profile` pane 에서 profile 주요 키 편집 (`profile.py` preview → apply).
- harness-settings: pane 에 설치된 하네스의 프로필 편집 버튼.
- minmos: env·파일·MCP 가벼운 점검을 status line·toast 로, `/minmos-status` pane.
- work-log: `/work-log-status` pane(인덱스 상태·동기화 버튼), 오래된 인덱스 toast.
- CodeAct(Code Mode) 는 검토만 했다: [docs/codeact-review.md](docs/codeact-review.md). mod 작성 규칙: `docs/skill-authoring.md` §11.
- 남은 한계: mod 는 Claude Code 전용이다 (Codex 클라이언트에는 규칙 주입도 없다). `profile.py` 가 POSIX 전용이라 Windows 기본 Python 에서는 프로필 pane 이 편집하지 못하고 원인만 표시한다. Code Mode 스크립트 안에서 만든 실행은 band 에 표시되지 않는다. 실제 세션에서의 표시는 수동 확인 전이다.

## 2026-11-24 공통 설정 파일과 설정 mod (#23)

BE 1.9.0 / FE 1.9.0 / common 0.18.0 / minmos 2.6.4 / harness-settings 0.1.0. be/fe/common이 함께 읽는 설정 파일 `.claude/harness.config.json`을 추가했다.

- 타 모델 리뷰 on/off: 전체(`review.enabled`)와 지점별(`review.points.plan`·`quality`). off는 리뷰를 건너뛰지 않고 Claude 패널이 리뷰한다.
- 리뷰 엔진 `review.engine` = `codex | gemini | claude`. gemini는 gemini CLI를 읽기 전용(`--approval-mode plan`)으로 직접 호출한다. 실패하면 Claude 패널로 폴백한다 (`SKIPPED:GEMINI_*`).
- 단계 토글 `steps.ocr`·`e2e`·`simplifyLoop`·`reflect`. off 단계는 `SKIPPED:CONFIG`로 기록한다.
- 우선순위 = CLI 플래그 > 공통 설정 > profile > 기본값. resolver `harness_config.py`(be/fe/common 동일)가 `REVIEW`·`STEPS`를 상태 파일에 고정한다.
- `harness-settings` mod: `/harness-settings` pane에서 토글하고 파일에 저장한다. 모르는 키는 보존하고, 파싱할 수 없는 파일은 덮어쓰지 않는다.
- doctor가 설정 파일 키와 gemini 실행 파일 존재를 점검한다.
- 남은 한계: gemini CLI의 `-o json` 응답 형식(`response` 필드)은 인증된 환경에서 실측하지 않았다. `codexMode: max`의 explore·judge·write 위임은 이 파일이 아니라 profile이 정한다.

## 2026-11-18 품질 루프 결정적 검사 전환

BE 1.8.0 / FE 1.8.0 / common 0.17.3. 품질 루프에서 lint·스크립트가 판정할 수 있는 일을 LLM에서 떼어냈다. 원칙: 결정적 도구를 먼저 쓰고, LLM은 의미 판단에만 쓴다.

- FE 7.6 lint는 에이전트 없이 Bash로 직접 실행한다. 실패할 때만 수정 에이전트를 띄운다. 7.1과 겹치던 타입 검사를 다시 실행하지 않는다. 오케스트레이터가 `kind:lint` 결과를 기록한다.
- BE 8.1이 `lintCommand`를 실행한다. lint 실패는 8.5가 변경 범위 안에서만 수정한다. Phase 7 빌드 게이트와 루프 종료 조건은 그대로다.
- convention-check에 결정적 사전 검사 `convention_facts.py`(BE/FE 동일)를 추가했다. `[NEW_DEPENDENCY]`(go.mod·package.json), `[SQL_PATTERN]` 단일 리터럴 `IN`, `[COMPONENT_PATH]`를 스크립트가 판정한다. 스크립트가 실패하면 기존 LLM 절차로 폴백한다.
- FE `[HOOKS_DEPS]` LLM 검사는 `eslint-plugin-react-hooks`가 선언된 프로젝트에서 건너뛴다.
- 성찰은 보완점마다 강제 수단(lint → script·hook → 문서)을 판정한다. `lint` 항목은 규칙 초안을 내고, 승인하면 마감 뒤 프로젝트 lint 설정에 직접 반영한다 (미커밋, 실패 시 되돌리기 선택).
- 남은 한계: `IN (?)` 단일 값 여부와 범위·열거 판단은 여전히 LLM이 한다. react-hooks 판정은 플러그인 선언만 보고 ESLint 설정 활성화는 보지 않는다.

## 2026-11-17 PR 본문 접기와 남은 한계

common 0.17.2. `/common:commit-pr`의 PR 본문을 항상 보이는 부분과 접는 부분(`<details>`)으로 나눴다.

- 항상 보이는 부분은 결론 → 리뷰어가 할 일 → 주요 변경 → 남은 한계다. 합계 45줄 안팎이다.
- 「검증」과 「확정된 결정」은 접는다. 용어·문제·변경 상세·변경하지 않은 것은 필요할 때만 접어서 넣는다.
- 접은 블록의 `<summary>`에는 제목과 짧은 설명을 함께 쓴다.
- 리뷰어가 놓치면 안 되는 내용은 접지 않는다. 미검증 항목은 「결론」에 굵게 쓴다. 해결하지 않은 문제는 「남은 한계」에 쓴다.
- 아래 항목의 섹션 순서 설명은 이 변경으로 대체됐다. 문체 규칙 10개는 그대로다.

## 2026-11-17 PR 본문 작성 규칙

common 0.17.1. `/common:commit-pr`이 쓰는 PR 본문의 형식을 정했다. 독자는 주의가 쉽게 흩어지는 리뷰어(ADHD 포함)다.

- 섹션 순서는 결론 → 리뷰어가 할 일 → 주요 변경 → 검증 → 확정된 결정이다.
- 결론은 1~2문장이다. 리뷰어의 행동은 「리뷰어가 할 일」 체크박스에만 모은다.
- 문체는 ASD-STE100 Simplified Technical 원칙을 한국어에 적용한다: 짧은 능동문, 한 문장에 한 가지 내용, 한 단어에 한 가지 뜻, 모호한 말 대신 정확한 값.
- 항목이 3개 이상이면 목록이나 표로 나눈다.
- 미검증 항목은 「검증」 표에 사유와 함께 쓴다.
- 풀스택 PR(Phase 9)은 섹션 구성을 유지하고 같은 문체 규칙을 쓴다. BE/FE `workflow-pr`은 `commit-pr`에 위임하므로 같은 규칙이 적용된다.

## 2026-11-12 work-log 사람용 요약 형식

work-log 0.5.1. `after-meeting` 의 사람용 요약(`…-요약.md`) 형식을 바꿨다.

- 사람용 요약은 사내 공유용 짧은 글(600~1,300자)이다: 내용이 드러나는 제목 → 핵심 번호 목록 → 액션 아이템 → (확인 필요) 항목.
- 사람용 요약에는 표·헤더·건수 통계·발언 시각을 넣지 않는다. 메신저와 게시판에 그대로 붙여 넣을 수 있다.
- 아젠다별 상세 내용(결정·근거 시각·확신도)은 AI용 요약(`…-요약-ai.md`)에만 둔다. AI용 요약의 형식은 바뀌지 않았다.
- 아래 2026-11-11 항목의 사람용 요약 설명(아젠다별 작성, 문체 규칙)은 이 변경으로 대체됐다.

## 2026-11-11 work-log after-meeting

work-log 0.5.0. 스킬 `stt-fix` 의 이름을 `after-meeting` 으로 바꿨다. 옛 이름은 더 이상 없다. 호출은 `/work-log:after-meeting <원본 .txt>` 이다.

- 산출물은 문서 3개다: 전체 보정본(`…-보정.md`), 사람용 요약(`…-요약.md`), AI용 요약(`…-요약-ai.md`). 원본 `.txt` 는 수정하지 않는다.
- 요약 2개는 최종 보정 본문을 아젠다별로 나눠서 쓴다. 전체 보정본의 본문 형식은 바뀌지 않았다.
- 사람용 요약은 세션 시작 hook 의 두 규칙(Simplified Technical Korean, ADHD)을 문체 규칙으로 쓴다. AI용 요약은 안정 ID·근거 시각·확신도를 쓴다.
- 정리본(`… 보정.txt`)과 `--no-txt` 플래그를 삭제했다. 예전에 만든 정리본 파일은 그대로 남는다.

## 2026-11-11 세션 시작 커뮤니케이션 규칙

common 0.17.0 / work-log 0.4.0. common과 work-log에 같은 SessionStart hook(`hooks/hooks.json`)을 추가했다. 세션이 시작될 때마다 다음 두 규칙을 컨텍스트에 넣는다.

- Always talk in ASD-STE100 Simplified Technical Korean.
- Always talk to me like I have ADHD.

common이나 work-log를 설치한 모든 Claude Code 세션에 적용된다. 둘 다 설치하면 같은 규칙이 두 번 들어간다. work-log의 Codex 클라이언트와 다른 하네스는 바뀌지 않았다.

## 2026-11-06 프롬프트 계약 정합화

BE 1.7.4 / FE 1.7.1 / minmos 2.6.3. 구현·문서 동기화·빌드 수정의 커밋 예시를 common:commit 정본의 명시 파일 절차로 맞췄다. 기존 부분 스테이징과 같은 파일의 무관한 hunk를 보존하며 새 커밋의 실제 범위를 확인한다. FE 구현자는 profile의 `commitPrefixes`와 `commitCoAuthor`를 따르고 빈 co-author는 생략한다. minmos의 Client/Bidirectional Streaming SKIP은 grpcurl의 기능 부재가 아니라 하네스 기본 시나리오 범위임을 명확히 했다.

## 2026-11-02 FE 큰 묶음 실행 시간 단축

FE 1.7.0 / BE 1.7.3 / common 0.16.1 (minmos·hyeondongs 변경 없음). 화면이 많은 FE 묶음에서 반복되던 대기 시간을 줄였다. Plan 검증 리뷰는 지적마다 `[High|Medium|Low]`를 달고(태그 없음 = High), High·Medium이 남지 않으면 Low만으로 다음 iteration을 열지 않는다. 같은 Spec을 나눈 두 번째 이후 묶음이 선행 Plan과 같은 구조면 Plan 깊이 상한을 light로 둔다. Plan에 이름 계약과 Red 영역 표가 있으면 Red를 영역별로 병렬 작성하고 오케스트레이터가 배리어에서 한 번 실행·분류한다. 구현은 커밋 단위 표의 위임 묶음대로 작은 커밋 2~3개를 에이전트 1개에 맡기고, 커밋마다 `test_failures.py --expect`로 누적 기대를 대조하며 `Workflow-Unit` trailer로 재개한다. 중간 E2E는 계약·BFF·전역 레이아웃·E2E 데이터 같은 전역 영향 경로를 바꾼 위임 뒤에만 돌고, test-loop은 runner fallback E2E에서 전역 영향이 없는 재실행을 실패 spec·관련 spec으로 줄이되 탈출 직전에 full로 확인한다. FE profile에 `e2eResetCommand`(매 E2E 직전 멱등 기동·초기화, 540초 상한)와 `e2eIsolatedWorktree`(중간 E2E를 커밋된 SHA의 worktree에서 병행, opt-in)를 추가했고 `profile.py run`에 `--timeout`·`--exec-cwd`가 생겼다. `test_failures.py`는 Playwright list·JSON 리포터, 메시지 없는 throw의 첫 stack frame 시그니처, ID별 관측 상태(중복·skip은 PASS 증거 아님), baseline 실패 소멸 검출, UTF-8 입출력(Windows cp949 콘솔)을 지원한다. `workflow_archive.py`는 `fcntl`이 없으면 `msvcrt`로 잠그고 둘 다 없으면 쓰지 않고 실패한다. Red 테스트 파일만 도는 반복 실행은 setup에 `RED_MODE` 분기가 있을 때만 쓰고, 다른 테스트 실행은 `unset RED_MODE`로 시작한다. request·ready-for-impl은 화면 7개 이상 등 큰 묶음에 PR 분할 권장 1줄을 둔다. BE 하네스 정책은 바뀌지 않았고 BE·common에는 공유 스크립트 사본만 동기화했다. 풀스택의 test-loop 호출은 전역 영향 섹션이 없어 재실행 축소·E2E 자동 분류를 적용하지 않는다.

## 2026-10-19 컨벤션 설정 파일명 변경과 OCR 인계 반영

BE 1.7.2 / FE 1.6.2 / minmos 2.6.2. convention-check 설정 파일을 `.convention-check.json`에서 `.conventions.json`으로 바꿨다. 기존 `.convention-check.json`은 더 이상 읽지 않으므로 파일명을 바꾸거나 `--init`으로 다시 만든다. `be-harness:default-conventions`는 사내 공통이 아닌 메인테이너 개인 컨벤션으로 표기를 정정했다(동작 변화 없음). 2026-10-07 OCR delegation 리뷰 보조 입력도 이 버전부터 BE/FE 설치본에 포함된다.

## 2026-10-16 구현 전 요구사항 인터뷰 (ready-for-impl)

common 0.16.0. `/common:ready-for-impl`을 추가했다. `start-workflow`에 주듯 기능 설명을 받되 구현하지 않고, 코드·문서로 확정되는 항목은 근거와 함께 건너뛰면서 미결 사항만 주제별 라운드(최대 8회, 라운드당 1~4문항)로 묻는다. 답변은 결정 원장(확정/추론/미결)에 쌓이고, 나중 답이 이전 결정을 바꾸면 의존 항목을 다시 점검한다. 준비도 기준(작업 계약·관측 가능한 AC·권한 조건·RC 기대값·FE 레이아웃·풀스택 Feature Matrix)을 통과하면 `구현 준비 완료`, 아니면 `초안`으로 Spec md를 저장한다. 저장은 `--out` → override `specDir` → `work-log:edit` 위임 → 경로 질문 순이며 기존 파일을 덮어쓰지 않는다. 결과 Spec은 `start-workflow` Phase 1의 "이미 상세 Spec이 제공된 경우" 분기로 인계한다.

## 2026-10-07 OCR delegation 리뷰 보조 입력

OpenCodeReview(OCR)의 delegation으로 파일별 리뷰 규칙을 수집하여 기존 BE/FE/common 품질 판단자와 minmos 추가 품질 리뷰에 전달한다. 기존 리뷰어가 실제 finding·판정을 담당하며 새 LLM 리뷰·API key·provider 설정·Phase를 추가하지 않는다. hyeondongs는 FE 변경을 상속한다. OCR 제외·누락은 기존 scope·두 diff 검토를 줄이지 않고, 미설치·수집 실패는 진단을 남긴 뒤 기존 리뷰로 진행한다. quick에서 생략된 품질 리뷰·OCR 수집을 추가하지 않으며 Plan·Spec-only scope·a11y·격리 Read-back 역할도 확대하지 않는다.

OCR이 PATH에 설치되어 있으면 해당 단계에서 `workflow_scope.py --ocr`로 보조 입력을 수집한다(v1.12.12 delegation 계약 기준). 설치는 자동 실행하지 않으며 [공식 설치 안내](https://github.com/alibaba/open-code-review/blob/v1.12.12/pages/src/content/docs/en/installation.md)를 따른다. `.opencodereview/rule.json`의 프로젝트 규칙은 OCR의 기존 우선순위에 따라 사용된다. doctor는 OCR 실행 파일 존재만 비필수로 진단하고 delegation 성공 여부는 실제 단계에서 확인한다. 상세 인계·실패 계약은 [ocr-review.md](be-harness/skills/start-workflow/references/ocr-review.md)에 있다.

## 2026-10-06 quick 고정비 절감과 결과 기록 명령

BE 1.7.1 / FE 1.6.1 / common 0.15.2. quick 실행에서 반복되던 고정 비용을 줄였다. `workflow_results.py record`가 events 추가와 루트 `tested_tree`·`terminal_state` 갱신을 한 번에 검증한 뒤 원자 교체하므로, 오케스트레이터가 결과 JSON을 직접 편집하거나 임시 헬퍼를 만들지 않는다(exit 0은 기록 성공일 뿐 검증 통과가 아니다). BE quick의 6.2 구현자는 신규 테스트와 변경한 패키지 테스트만 baseline과 대조하고, 저장소 전체 대조는 8.1·8.7이, Spec 대응 확인은 8.4가 맡는다. 구현 프롬프트에는 상태 파일의 Plan 코드를 다시 적지 않는다. `test_failures.py`는 Go 1.22+ `-cover`가 테스트 없는 패키지에 내는 coverage 한 줄을 테스트 0건 패키지로 처리해 러너 완주를 잘못 판정하지 않는다. SKILL.md에는 서브에이전트 effort가 세션 값을 상속하는 조건을 적었다.

## 2026-09-29 Plan 깊이 분리와 착수 난이도 선언

BE 1.7.0 / FE 1.6.0 / common 0.15.1 / minmos 2.6.1. 간단한 Request/Response 인자 추가가 테스트 쪽 요인(엣지 케이스 개수·E2E 필요·기존 테스트 유무) 때문에 Plan 보강과 검증 루프를 standard로 돌지 않도록 Plan 깊이 P를 검증 티어 T에서 분리했다. P는 같은 Plan 사실 중 설계 요인만으로 판정하고(금지 조건·BE `parallel-slices`면 standard), 선언은 상한이라 P = min(T, 설계 판정)이다. P는 Plan 보강(BE 4.2·FE 3.2)·검증 루프 상한 `{PLAN_MAX}`·승격 ①⑤의 트리거만 정하며, 테스트 단계는 계속 T를 따른다. P가 quick이면 보강·루프를 `SKIPPED:PLAN_QUICK`으로 건너뛴다. 난이도는 `--tier`·티어 이름 지시 외에 자연어 `작업 난이도: 하|중|상`(하 = quick · 중 = light · 상 = standard)으로도 선언한다. 선언이 없으면 Pre-flight에서 Codex 모드 질문과 함께 1회 묻고(자동 판정 권장), 재개·비대화형·풀스택에서는 묻지 않는다. minmos 오버레이를 프로젝트에 복사(경로 B)했다면 `/minmos-harness:init`으로 갱신한다.

## 2026-09-29 난이도 기반 작업 깊이 (quick 티어)

BE 1.6.0 / FE 1.5.0 / common 0.15.0 / minmos 2.6.0 / hyeondongs 3.0.3. 쿼리 파라미터 추가 같은 가벼운 작업이 전체 절차를 밟지 않도록 검증 티어를 quick/light/standard 3단계로 나눴다. 티어는 `--tier` 또는 티어 이름을 지목한 지시로 선언하거나, Plan 초안 직후 A/B 점수·금지 조건·quick 조건으로 자동 판정한다(light 게이트는 '높음 요소 0건'으로 완화, BE 레이어 2~3개 = 중간). quick은 Plan 리뷰·Codex Plan 루프·별도 Red·E2E·simplify·Read-back·minmos Codex 리뷰를 생략하고, 구현과 같은 dispatch에서 Spec 추적 ID의 신규 테스트를 작성해 `## Quick Test Evidence`의 PASS 증거·scope 대응 확인을 통과해야 한다. 빌드·단위/통합 테스트 회귀 대조·scope 1회·문서 동기화·PR은 유지한다. 선언이 금지 조건과 충돌하면 승인 전에 사용자가 고르고, 승인 후에는 승인 기준선(R0) 대비 새 사실로만 단조 승격한다. `--tier` 값은 진입 gate가 검증한다(허용 밖 값·플래그형 값·상충 중복은 exit 2). minmos quick은 Apidog 동기화를 최종 보고의 대화형 결정으로 이연한다. minmos 오버레이를 프로젝트에 복사(경로 B)했다면 `/minmos-harness:init`으로 갱신한다.

## 2026-09-28 프롬프트 감사 반영

BE 1.5.9 / FE 1.4.8 / common 0.14.6 / minmos 2.5.4 / hyeondongs 3.0.2 / work-log 0.3.1. 최신 모델 기준 프롬프트 감사에서 나온 낡은 문구와 파일 간 불일치 73건을 정리하고, 정본이 분명한 모순 12건(Spec 외 변경 처리, sync-base·commit-pr의 base·버전 규칙, E2E 락 해제 판정, 사망 규약 정의 등)을 한쪽 기준에 맞췄다. 제품·설계 결정이 필요한 항목은 바꾸지 않고 보류했다.

## 2026-09-17 단순화 반론 검증

BE 1.5.8 / FE 1.4.7. 3/4 찬성의 즉시 적용을 없애고 실제 소수 반론을 독립 Arbiter가 검토한다. 만장일치는 기존 DA를 유지하며, 모든 승인은 반론 해소 여부와 코드·테스트 근거를 요구한다. 미해소·근거 부족은 보류하고 잘못된 결과는 기존 재시도 상한을 따른다. 단일 writer·루프 상한·최종 검증 계약은 유지한다.

## 2026-09-16 리뷰 근거 보강

BE 1.5.7 / common 0.14.5 / FE 공통 자산 1.4.6 / minmos 2.5.3. 읽기 전용 scope 리뷰에 실제 diff와 검사 로그를 전달하고, 근거 미완료·staged 내용 변경·artifact 손상은 마감에서 검사한다. 최초/보완 결과와 지적의 반영·보류·범위 제외를 구분해 남긴다. FE 필수 리뷰 단계는 변경하지 않고 공통 자산만 동기화했다. 상세 계약은 [review-evidence.md](be-harness/skills/start-workflow/references/review-evidence.md)에 있다.

## 구조

**베이스 2개 + 오버레이 N개**의 2층 구조다.

```
            /common:start-workflow          ← 유일한 진입점 (도메인 판정)
                     │
        ┌────────────┼────────────┐
        ▼            ▼            ▼
    be-harness   fe-harness    풀스택 (common 이 직접 오케스트레이션)
        ▲            ▲
        │ overlay    │ overlay
   minmos-harness  hyeondongs-harness
```

- **절차는 베이스(be/fe)에만 있다.** 특화 하네스는 절차를 복제하지 않고 델타만 얹는다.
- 오버레이는 베이스의 Phase **번호가 아니라 제목(앵커)** 으로 위치를 지정하므로, 베이스가 Phase를 추가해도 깨지지 않는다. 규약: [`docs/overlay.md`](./docs/overlay.md).

## 호스트 지원 범위

| 실행 환경 | 이 저장소에서 제공하는 경계 | 실행 전 확인 |
|---|---|---|
| Claude Code plugin | common/BE/FE/overlay 스킬과 `agents/`, work-log MCP | `.claude-plugin` 설치, 실제 scoped agent/skill 이름과 도구 목록 |
| Codex native harness | `harness@harness-plugins`의 `$harness:start-workflow`, 도메인 스킬, 푸시 훅 | `dist/codex`에서 설치 후 새 세션에서 스킬·훅 신뢰 상태 확인. 역할 TOML은 프로젝트별 선택 설치 |
| Codex native work-log | `work-log/.codex-plugin/plugin.json`, skills와 stdio MCP | 세션의 work-log 스킬·MCP 도구 발견, Node/Python과 vault 설정 |
| Codex에 별도 설치한 harness skills | 이 저장소의 Claude agent frontmatter가 Codex 권한을 설정하지는 않음 | 세션에 제공된 실제 스킬명·도구·host adapter를 확인. 없는 실행 기능은 BLOCKED |
| Claude workflow에서 Codex CLI 위임 | `codexMode` 및 슬롯 설정을 따른 별도 프로세스 | 활성 모드에서만 CLI/provider/model 확인, writer 격리·종료 확인 계약 적용 |

Codex의 스킬/MCP 패키징은 [공식 OpenAI plugin 문서](https://learn.chatgpt.com/docs/plugins)와 [skill 문서](https://learn.chatgpt.com/docs/build-skills)를 따른다. 별도 배포판의 이름을 이 저장소 이름으로 바꿔 호출하지 않는다. 사용법은 현재 세션 metadata에서 수집한다.

Claude agent는 스킬의 `allowed-tools`와 달리 `tools`/`disallowedTools`를 사용한다. 읽기 전용 리뷰어는 Read/Glob/Grep만 허용한다. Bash를 가진 구현·PR agent는 파일 쓰기도 가능하며 읽기 전용으로 분류하지 않는다. [Claude subagent 계약](https://code.claude.com/docs/en/sub-agents#supported-frontmatter-fields)

검증한 호스트 버전, 실제 로드된 도구, 재현 절차와 한계는 [호스트 검증 계약](docs/host-contract.md)에 기록한다. doctor는 활성 framework/runner/codexMode의 의존성만 검사하며 진단 중 설치·다운로드하지 않는다. 설치가 필요한 경우 누락 상태와 별도 설치 명령을 보고한다.

## 설치

```bash
# 마켓플레이스 등록
/plugin marketplace add kangmomin/harness-plugins

# 공용 진입점 (다른 하네스보다 먼저 설치)
/plugin install common@harness-plugins

# 베이스 하네스 — 필요한 도메인만
/plugin install be-harness@harness-plugins
/plugin install fe-harness@harness-plugins
```

프로젝트 특화 오버레이가 필요하면 **베이스를 먼저 설치한 뒤** 추가한다.

```bash
/plugin install minmos-harness@harness-plugins      # be-harness 필요
/plugin install hyeondongs-harness@harness-plugins  # fe-harness 필요
```

Claude Code marketplace 정의는 `.claude-plugin/marketplace.json` 에 있다.

## 플러그인 목록

| 플러그인 | 유형 | 설명 |
|---------|------|------|
| **common** | 진입점 | 워크플로우 단일 진입점(`start-workflow` — 도메인 판정 + 풀스택 오케스트레이션), 커밋/Push/PR(`commit`, `commit-push`, `commit-pr`, `merge`), base 최신화 + 버전 범프(`sync-base`), 구현 전 요구사항 인터뷰(`ready-for-impl`), 가벼운 구현 경로(`lite-workflow` — 직접 호출 전용), 버그 수정 경로(`fix-workflow` — 직접 호출 전용), 실행 검증 스킬 생성(`create-verify-skill` — 직접 호출 전용), 문서 생성(`doc-gen`) |
| **be-harness** | 베이스 | 범용 백엔드. Go/Node 프리셋과 project profile 기반의 Spec→Plan→Red→Green→품질 루프→PR |
| **fe-harness** | 베이스 | 범용 프론트엔드. React/Next.js 중심 lint/a11y, 단위/E2E 테스트, PR |
| **minmos-harness** | be 오버레이 | Post-Math 백엔드 — Apidog 문서 동기화, gRPC/PubSub E2E, PostgreSQL MCP DB 안전 규칙, Post-Math 컨벤션 |
| **hyeondongs-harness** | fe 오버레이 | hyeondongs 환경 세팅/진단(`.hyeondong-config.json`), 풀스택 전환 시 minmos 백엔드 연계 |
| **harness-settings** | 설정 mod | 공통 설정 `.claude/harness.config.json`을 `/harness-settings` pane에서 편집 — 타 모델 리뷰 on/off·리뷰 엔진(codex/gemini/claude)·단계 토글 |
| **work-log** | 기록 관리 | [분류형 전역 vault](work-log/README.md)(권장): projects/<project>/{history,data,docs}, 공유·미분류 자료를 함께 검색하고 소유·분류별 작성. 회의 후 정리(`after-meeting` — STT 전사 오인식 보정·단어장 갱신 뒤 전체 보정본·사람용 요약·AI용 요약 생성). 독립 프로젝트 root·기존 flat·저장소 내 방식도 유지 |

분류형 전역 vault는 전체 root를 유지하고 선택적인 project/category 필터로 조회한다. 소유 프로젝트는
작업 범위와 기존 폴더로 확인하며 기존 이력의 자동 이동·Properties 일괄 변경은 하지 않는다.
별도 독립 프로젝트 root를 선택하면 worktree끼리 같은 저장소 key를 쓰지만 checkout마다 첫 init이
필요하고 다른 clone은 분리한다. `WORK_LOG_ROOT`는 선택한 최종 root이며 실제 설정과 MCP root를
비교하고 재시작 후 같은 root를 sync한다.

## 빠른 시작

워크플로우는 **`/common:start-workflow` 하나로 시작한다.** 요청 내용과 프로젝트 신호(`go.mod`, `package.json`, profile 파일)로 도메인을 판정하고, 확인을 거쳐 실행한다.

```bash
/common:start-workflow "주문 취소 기능 추가"   # 도메인 자동 판정 → 확인 → 실행
```

도메인을 미리 알면 플래그로 고정한다:

```bash
/common:start-workflow --be "정산 배치 API 추가"   # 백엔드
/common:start-workflow --fe "쿠폰 목록 화면"       # 프론트엔드
/common:start-workflow --fs "쿠폰 등록 화면과 API" # 풀스택 (be+fe 모두 설치 필요)
/common:start-workflow --mm "..."                 # 백엔드 + minmos 오버레이
/common:start-workflow --hd "..."                 # 프론트엔드 + hyeondongs 오버레이
```

오버레이 플러그인이 설치되어 있으면 플래그 없이도 자동 감지된다.

공통 플래그: `--tier quick|light|standard`(검증 티어 선언 — 자연어 `작업 난이도: 하|중|상`도 같은 선언이다. 선언이 없으면 묻지 않고 Plan 초안의 사실로 quick/light/standard 자동 판정, 금지 조건과 충돌하면 승인 전 선택), `--codex none|mix|max`(Codex 사용 모드 — profile `codexMode`에 저장, 기본 mix. `max`는 서브에이전트까지 Codex 슬롯 모델로 위임해 Claude 토큰 최소화), `--codex-models {슬롯}={provider}/{model}[@{effort}]`(슬롯 `review`·`explore`·`judge`·`write`별 위임 모델 — profile `codexModels` 저장. GLM·Kimi 등 Codex `[model_providers.<id>]`로 정의한 provider 사용 가능), `--hard`, `--no-tdd`. 워크플로우 종료 시 md Workflow Report가 `{REPORT_DIR}`에 아카이브된다. `{REPORT_DIR}`은 `workflow_run.py create`가 정한다: profile `reportDir` 값이 있으면 그 경로, 비었으면 `<doc root>/<project>/`(doc root = `$WORK_LOG_ROOT` → `~/.harness-plugin/work-log/docs`).

워크플로우 외 스킬은 하네스를 직접 호출한다:

```bash
/be-harness:init          /fe-harness:init          # profile 생성 (최초 1회)
/be-harness:config        /fe-harness:config        # profile 값 조회·수정
/be-harness:e2e-test-loop /fe-harness:test-loop
/minmos-harness:doctor    /hyeondongs-harness:doctor
```

## 디렉터리 구조

```text
.
├── common/                 # 워크플로우 진입점 + 커밋/PR/문서 (먼저 설치)
│   └── skills/start-workflow/references/   # 풀스택 오케스트레이션 절차
├── be-harness/             # 범용 백엔드 베이스
├── fe-harness/             # 범용 프론트엔드 베이스
├── minmos-harness/         # be-harness 오버레이 (Post-Math)
│   └── overlay/            # 앵커 기반 델타 + Post-Math 특화 references
├── hyeondongs-harness/     # fe-harness 오버레이 (hyeondongs)
│   └── overlay/
├── harness-settings/       # 공통 설정 편집 mod (hooks 모듈)
├── docs/                   # 저장소 차원 문서
└── .claude-plugin/         # Claude Code marketplace 정의
```

## 참고 문서

- `docs/skill-authoring.md`: 스킬 작성 표준 (모든 플러그인 SKILL.md의 기준)
- `docs/skill-evals.md`: 스킬 명세·eval 사례·페이퍼컷 기록·폐기 절차
- `docs/workflow-ablation.md`: `start-workflow` Phase 별 비용 집계(`scripts/phase_cost.py`), on/off 측정 절차, 티어 판정 기록 집계(`scripts/tier_review.py`)
- `docs/overlay.md`: 오버레이 규약 (앵커 기반 Phase 삽입, 두 적용 경로, 승격 기준)
- `docs/codeact-review.md`: CodeAct(Code Mode) 적용 검토와 mod 영향
- `common/README.md`: 진입점 + 공용 스킬
- `be-harness/README.md`: 범용 백엔드 베이스
- `fe-harness/README.md`: 범용 프론트엔드 베이스
- `minmos-harness/README.md`: Post-Math 오버레이 (v1.x 마이그레이션 표 포함)
- `hyeondongs-harness/README.md`: hyeondongs 오버레이 (v2.x 마이그레이션 표 포함)

## 저장소 검증

`bash scripts/verify.sh`는 구조·manifest/marketplace·agent 계약·활성 참조·Phase/override·사본 일치, Python 전체 테스트, work-log stdio/Node, 실제 Chromium 오프라인 문서, FE build/type/Vitest/Jest, loopback gRPC를 순서대로 검사한다. 필요한 의존성이 없으면 성공으로 skip하지 않는다. 준비 단계와 다운로드는 [.github/workflows/verify.yml](.github/workflows/verify.yml)의 한 `Required harness checks` job에 모았다. 검증 스크립트 자체는 설치하지 않는다.

로컬 실행 전 `tests/requirements.txt`, 두 npm lockfile, fixture Go module, PostgreSQL/Chromium runtime을 준비한다. PostgreSQL은 별도 임시 cluster/socket만 쓰며 업무 DB 설정을 읽지 않는다. 호스트 loader는 설치 버전에 따라 명시적으로 수행하는 별도 로컬 mock probe다.

구조 검사는 제품별 현재 manifest 버전을 기준으로 같은 제품의 package/Codex manifest만 대조한다. 제품 간 버전은 독립적이다. 과거 감사 문서와 community-feedback은 활성 지시 검증에서 제외하며, 두 migration 표는 이전 열만 제외하고 현재 호출 열은 검사한다. 템플릿 placeholder 링크 예외는 `scripts/check_contracts.py`에 파일과 값 단위로 명시한다. 구조 통과는 실행 fixture 통과와 함께 판단한다.

GitHub 보호 브랜치의 필수 check 설정은 별도 저장소 설정이다. 이 변경은 해당 설정을 원격 수정하지 않는다.
