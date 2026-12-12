> 이 문서는 `/common:start-workflow` 가 **도메인 판정 결과가 `fullstack`일 때** Read한다. 단독 실행 금지.
> 단일 도메인(`backend` / `frontend`)으로 판정되면 이 문서를 읽지 않고 해당 하네스 스킬에 위임한다.

# 풀스택 오케스트레이션 (Agile Fullstack)

프론트엔드와 백엔드를 하나의 큰 구현 덩어리로 취급하지 않는다.
먼저 **기능 단위와 통신 계약**을 고정하고, 그 다음 **프론트/백엔드 전용 에이전트**가 병렬로 구현한 뒤, 마지막에 통합 검증으로 닫는다.

**플레이스홀더 정의** (이 문서와 3개 reference 공통, 값 변경은 여기 한 곳만 수정):

- `{RUN_DIR}`·`{RUN_ID}` = `run-lifecycle.md`의 생성·재개 검증 결과
- `{STATE_FILE}` = `{RUN_DIR}/workflow-state.md` · `{IMPL_NOTES}` = `{RUN_DIR}/implementation-notes.md`
- `{WORK_REPORT}` = `{RUN_DIR}/workflow-report.md`
- `{CWD}` = 현재 작업 디렉토리 (프로젝트 루트)

## 전제 조건

- **be-harness와 fe-harness가 모두 설치**되어 있어야 한다 (request, workflow-implementer, scope-reviewer, component-reviewer, a11y-reviewer, workflow-reflection 사용).
- 한쪽 하네스가 없으면 이 경로로 억지로 진행하지 않는다. 설치된 쪽의 단일 도메인 워크플로우로 안내 후 종료한다:
  > "풀스택 작업이지만 `{누락 플러그인}` 이 설치되어 있지 않습니다. `/plugin install {누락 플러그인}@harness-plugins` 로 설치하거나, `{설치된 하네스}` 단일 도메인으로 진행하세요."
- 특화 하네스가 설치되어 있거나 프로젝트 복사본이 있으면 `fullstack-overlays.md`의 hook handoff를 적용한다. 전체 위임 워크플로우를 호출하지 않는다.

## Flags

| 플래그 | 단축 | 효과 |
|--------|------|------|
| `--resume {STATE_FILE}` | | 절대 상태 경로를 검증하고 미완료 실행을 재개 (`run-lifecycle.md`). |
| `--hard` | `-h` | feature 브랜치·push·PR 생략. 현재 브랜치의 로컬 commit만 수행한다. PUBLISH_POLICY=local은 재개·최종 수정·단일 도메인 전환에서도 유지한다. |
| `--no-tdd` | | Phase 6.1(계약 테스트 우선)을 건너뛰고 곧바로 구현한다. 회귀 baseline도 수집하지 않는다. |
| `--reflect` | | Phase 10(회고)을 실행한다. 미지정 시 Phase 10은 `SKIPPED:REFLECT_NOT_REQUESTED` (기본 off). |
| `--codex {none\|mix\|max}` | | Codex 사용 모드. 이 오케스트레이터가 소비해 be·fe profile `codexMode` 양쪽에 저장한다 (Pre-flight). 정의·호출 계약·실패 정책: `codex-mode.md` |
| `--codex-models {슬롯}={provider}/{model}[@{effort}] \| default[,…]` | | Codex 위임 모델 슬롯(`review`·`explore`·`judge`·`write`). `codexMode` 확정 직후 이 오케스트레이터가 소비해 존재하는 writable be·fe profile `codexModels`에 병합 저장한다 (`none`이면 N/A). 문법·병합·검증: `codex-mode.md` §2.1 |

`HARD_MODE`와 `PUBLISH_POLICY`는 진입 gate의 유효값을 사용한다. `$ARGUMENTS`에 `--no-tdd`가 있으면 `$TDD = false` (기본값 `true`), `--reflect`가 있으면 `$REFLECT = true` (기본값 = 공통 설정 `STEPS` reflect, 없으면 `false`).
`--reflect`는 이 오케스트레이터가 **소비**한다 — 하위 도메인 에이전트에 전달하지 않는다 (풀스택은 하위 워크플로우를 중첩 실행하지 않으므로 회고는 Phase 10 한 곳뿐). `--tier {quick|light|standard}`(진입 gate의 값 검증 뒤)·티어 이름 지시·`작업 난이도: 하|중|상`은 무시하고 상태에 `무시됨(FS)`으로 남긴다 — 풀스택은 계약 변경 자체가 리스크 높음이므로 검증 티어가 항상 `standard`(축소 없음)이며, 도메인 hook에도 standard를 전달한다.

**재개 규칙**: `run-lifecycle.md`의 명시적 재개 검증 성공 후에만 적용한다. 컨텍스트 요약·세션 재개 등으로 CLI 인자를 잃은 뒤 이어갈 때는 `{STATE_FILE}`의 `## Flags`가 **유일한 기준**이다 (`MODE: fs`면 이 문서의 절차를 이어간다). CLI 인자와 충돌하면 기록값이 우선하며 한 줄로 고지한다.

## Language Rule

유저와의 모든 대화는 profile의 `language` 값(기본 `ko`, 한국어)을 따른다.

## 호출 방식 규칙

| 대상 | 방식 |
|------|------|
| be/fe의 `request` (Phase 1) | **Skill tool**로 `/be-harness:request`, `/fe-harness:request` 순차 호출 (대화형이므로 병렬 불가) |
| be/fe의 `workflow-implementer` (Phase 6) | **Agent tool**로 `subagent_type: be-harness:workflow-implementer` / `fe-harness:workflow-implementer` 병렬 호출 |
| be/fe의 품질 스킬 (Phase 7) | **Agent tool**(general-purpose)을 만들고 그 안에서 Skill tool로 해당 스킬 호출. 예외: `convention-check --lint-only`는 오케스트레이터가 Skill tool로 직접 호출한다 (에이전트를 만들지 않는다) |
| 리뷰어 (Phase 3, 8) | **Agent tool**로 읽기 전용 호출 |

**특화 하네스 오버레이**: `fullstack-overlays.md`와 `assets/fullstack_overlays.json`을 먼저 Read해 hook별 실제 파일·실행 point·조건·capability·owner를 확정한다. 해당 point 직전에 자료를 도메인 owner에게 전달하고 결과를 기록한다. 요약 문장만 넘기거나 단일 도메인 Phase 번호로 실행하지 않는다.

## Advisor / Executor 원칙

- 구현을 수정하는 에이전트는 **백엔드 구현 에이전트**와 **프론트엔드 구현 에이전트**뿐이다.
- 리뷰 에이전트는 모두 **읽기 전용 advisor**다.
- 프론트는 프론트 파일만, 백엔드는 백엔드 파일만 수정한다.
- 공용 산출물(OpenAPI, generated client, shared DTO, mock schema)은 **한 명의 owner를 Plan에서 먼저 지정**한다.
- 계약이 얼어붙은 뒤 임의로 필드/에러/인증 규칙을 바꾸지 않는다.

## 핵심 원칙

1. **Feature First**: 먼저 기능을 사용자 흐름 단위로 정의한다.
2. **Contract First**: 구현 전에 통신 규약을 먼저 확정한다.
3. **Review Before Code**: 계약과 분업 계획을 리뷰한 뒤에만 구현한다.
4. **Split By Ownership**: 프론트와 백엔드는 파일 소유권이 명확해야 한다.
5. **No Silent Contract Drift**: 계약이 바뀌면 구현을 계속하지 말고 Phase 2(계약)로 되돌아간다.

## Phase 매핑

| Phase | 담당 | 목적 |
|-------|------|------|
| 1 | 오케스트레이터 + `/be-harness:request` + `/fe-harness:request` | 기능 정의 및 도메인 분리 |
| 2 | 오케스트레이터 | 통신 계약 초안 작성 |
| 3 | 읽기 전용 리뷰 에이전트 2개 이상 | 계약/분업 리뷰 |
| 4 | 오케스트레이터 | 프론트/백엔드 Plan 분리 + 검증 루프 |
| 5 | 오케스트레이터 | 브랜치 + 상태 파일 |
| 6.1 | BE/FE 에이전트 + 오케스트레이터 배리어 | 계약 기반 실패 테스트 선작성 (Red) |
| 6.2 | BE/FE workflow-implementer | 병렬 구현 (Green) |
| 7 | 각 도메인 품질 루프 | 영역별 안정화 |
| 8 | 읽기 전용 리뷰 에이전트 | 통합 검증 |
| 9 | 오케스트레이터 + PR 스킬 | 최종 커밋/PR |
| 10 | workflow-reflection | 회고 (조건부 — `--reflect` 시) |
| 11 | 오케스트레이터 | 최종 보고 + 정리 (항상) |

## 상태 추적

신규 실행의 Phase 5에서만 `{STATE_FILE}`을 만들고 (검증된 재개는 덮어쓰기 금지), Phase 진입/완료 때마다 갱신한다 (템플릿: `contract-templates.md`).
에이전트 생성 전 `IN_PROGRESS`, 완료 후 `DONE` / `SKIPPED:{사유}` / `BLOCKED:{사유}`와 결과를 기록한다.
모든 에이전트 프롬프트에 상태 파일 경로, 현재 Phase, 남은 Phase, 배정 model/effort를 포함한다.
Agent 호출의 `description`은 `Phase {번호}`로 시작한다 (예: `Phase 4.4 plan review`) — 진행 표시와 `scripts/phase_cost.py`가 이 값을 읽는다.

### Model / Effort 선택 규칙

| 등급 | 기준 | model | effort |
|------|------|-------|--------|
| Simple | 단일 도메인에 가까운 보조 작업, 문서/단순 리뷰 | sonnet | low |
| Standard | 일반 FE+BE 계약/구현/검증 | sonnet | medium |
| Complex | 다중 API, shared artifact, 상태/DB/권한 영향 | opus | high |
| Critical | 대규모 계약 변경, 보안/데이터 마이그레이션, 릴리즈 위험 | opus | xhigh |

이 스킬은 모든 Agent 호출에 위 등급표의 `model`과 `effort`를 요구한다(리뷰 패널·탐색 에이전트 포함). 등급은 아래 규칙으로 산정한 값으로 정하고, 그 행의 두 값을 Agent 도구의 `model`·`effort` 인자에 넣는다. 프롬프트 템플릿의 `[… 기준 선택]`·`[동일 기준]`·`난이도 기준`은 등급을 고르는 기준이고, 값은 표에서 가져온다. `model` 인자는 생략하지 않는다(생략하면 세션 모델을 상속한다). `effort` 인자는 호스트 Agent 도구에 그 인자가 없을 때만 생략한다 — 프롬프트의 `배정 model/effort` 줄은 인자를 대신하지 않는다. 생략하면 서브에이전트는 에이전트 frontmatter의 `effort:`, 없으면 세션 effort를 상속한다.
FE/BE 구현 에이전트는 각 도메인의 작업량으로 등급을 따로 산정한다.
통합 계약 리뷰와 contract drift 판정은 기본 `Complex` 이상.
등급표는 Claude 경로에만 적용한다 — `codexMode: max`의 실행 주체·모델(Codex 슬롯 — 기본 OpenAI luna·sol)과 리뷰어 effort는 `codex-mode.md`가 정의한다 (첫 리뷰어/위임 dispatch 직전 1회 Read).

## 자율 실행 규칙

- Phase 1~4: 유저와 기능/계약/Plan을 합의한다.
- **Phase 5 이후 ~ Phase 11 완료까지** 자동 실행한다.
- 멈춰야 하는 지점은 계약 불일치, 권한 부족, 테스트 불가, 또는 유저 승인 없이는 바꿀 수 없는 요구사항뿐이다.

### Spec 외 변경 금지 원칙

Spec 또는 계약에 없는 변경이 필요하면: ① 코드를 먼저 바꾸지 않는다 ② `{STATE_FILE}`의 `Assumptions` 섹션에 `[Assumption]`으로 기록한다 ③ 계약 리뷰를 다시 거친 뒤에만 반영한다.

---

## Pre-flight: Codex 모드 resolve

먼저 `entry-contract.md`의 FS 모드/원격 정책 gate를 통과한다. 미지원 모드는 여기서 종료한다. 다음 `run-lifecycle.md`의 경로 생성 또는 명시적 재개 검증을 완료하고, `fullstack-overlays.md`로 Pre-flight hook을 실행한다. 이후 Phase 1(`EnterPlanMode`) 직전에 1회 수행한다 (`codex-mode.md` §2·플러그인 매핑):
- 재개(run-lifecycle 검증 성공)면 `## Flags`의 `CODEX`가 기준 — `--codex`는 무시 + 고지.
- 신규면 `--codex` > be profile `codexMode` > fe profile `codexMode` > (대화형) 3지선다 질문 / (비대화형) `mix` ephemeral. 명시 입력(`--codex`·질문 응답)은 존재하는 writable `.claude/be-harness.local.md`·`.claude/fe-harness.local.md` **모두**에 동일 값으로 기록한다 (부재·기록 실패 대상은 ephemeral 경고 1줄). 양쪽 값이 다르고 명시 입력이 없으면 be 값을 **이번 실행만** 사용 + 고지. 값은 exact `none|mix|max`로 검증한다. 확정 직후 `--codex-models`도 동형으로 resolve한다 (`codex-mode.md` §2.1 풀스택 — 읽기 = `codexModels` 블록 단위 be → fe → 기본값, 플래그는 슬롯 단위 덮어쓰기, 기록 = writable be·fe 모두; 재개면 `CODEX_MODELS` 기준·플래그 무시, `none`이면 `N/A`; 결과는 `$CODEX_MODELS`).
- `none`이 아니면 도구 목록에 `mcp__codex__codex` 존재를 확인한다 — 없으면 `$CODEX_RUNTIME = fallback(global:mcp_missing)` + 고지(profile 불변). `max`이고 세션 모델이 opus/fable 계열이 아니면 1줄 고지한다.
- 이어서 `review-config.md`를 Read해 **공통 설정**(`.claude/harness.config.json`)을 resolve한다 (§1 — `--e2e-enabled`는 be profile 값, `REVIEW`·`STEPS`·`GEMINI_MODEL` → `## Flags`, `STEPS` off 단계 = `SKIPPED:CONFIG`, 재개면 `## Flags` 기준). `REVIEW` `quality`는 `mm.quality-review` hook의 실행 주체를 정한다.

## Phase 1: 기능 정의 + Feature Matrix (Plan 모드 진입)

> **Plan 모드 활성화**: Phase 1 시작 시 `EnterPlanMode`를 활성화한다.
> Spec(Feature Matrix), 통신 계약, BE/FE/공용 Plan은 모두 같은 Plan 모드 컨텍스트에서 발전하는 단일 산출물이며, `ExitPlanMode`는 Phase 4.4 검증 루프 종료 시 단 한 번만 호출한다.

상세 명세가 이미 충분하면 그 내용을 정리해서 시작한다. 어느 경로든 [작업 계약과 실행 원칙](execution-policy.md)의 대상·기준·범위·완료·승인·미결을 통합 Spec에 기록한다. 이미 확정된 요구는 재질문하지 않는다.
부족하면 `/be-harness:request`로 백엔드 관점 질문을, `/fe-harness:request`로 프론트엔드 관점 질문을 각각 수행한다. 내부 호출은 Spec 수집만 지시하며 검토·디버깅을 먼저 실행하지 않는다.

> Phase 1 진입 시 MUST: `contract-templates.md`를 Read하고 "Feature Matrix 템플릿"대로 표를 작성한다.

Spec 정리 직후 `mm.e2e-flow` 등 Phase 1 hook을 적용한다(request를 생략했어도 동일). 이 결과가 한쪽 도메인만 필요하면 `entry-contract.md`대로 원래 MODE/PUBLISH_POLICY를 인계해 gate를 다시 통과한 후 단일 도메인 스킬로 전환한다. FS local 정책을 BE/FE push로 확대하지 않는다.

## Phase 2: 통신 계약 정의

구현 전에 반드시 **Integration Contract**를 작성한다 (`contract-templates.md`의 "Integration Contract 템플릿" 준수 — 인증/페이지네이션/포맷/캐시/호환성 필수 항목 포함).

## Phase 3: 계약 리뷰

계약 초안이 나오면 읽기 전용 리뷰를 병렬로 수행한다 (출력 형식·REJECT 기준: `contract-templates.md`).

- **Batch 1 (병렬)**: 백엔드 advisor (데이터 정합성·비즈니스 규칙·에러 모델) + 프론트엔드 advisor (화면 상태·사용자 흐름·소비 가능성)
- **Batch 2 (병렬)**: 프론트가 계약을 소비하는 데 빠진 필드가 없는지 + 백엔드가 프론트 요구를 과도하게 책임지지 않는지 교차 리뷰

REJECT가 있으면 계약을 수정하고 재리뷰한다.

## Phase 4: 분리 Plan 작성

Spec(Feature Matrix)과 통신 계약 아래에 **BE/FE/공용 Plan을 추가**하여 단일 통합 산출물로 발전시킨다.

### Phase 4.1: 백엔드 Plan
변경 파일 / 핸들러·서비스·리포지토리 범위 / 테스트 전략 / 계약 산출물 owner 여부

### Phase 4.2: 프론트엔드 Plan
변경 파일 / 페이지·컴포넌트·훅 범위 / 화면 상태 처리 전략 / 타입·클라이언트 연동 전략

### Phase 4.3: 공용 Plan
feature 브랜치 전략 / shared artifact owner / 통합 테스트 순서 / 롤백 조건 / `[Assumption]` 목록

Plan 규칙:
- 한 파일의 owner는 한쪽만 가진다. 생성 코드나 shared schema도 owner를 지정한다.
- 프론트는 계약 확정 전 mock shape를 임의로 만들지 않는다.
- 백엔드는 프론트 화면 로직을 추측해서 응답 필드를 늘리지 않는다.

### Phase 4.4: Plan Verification Loop (최대 3회)

설치 overlay의 `phase4.review` hook을 적용하고 폴백 기록/상한을 동일 iteration에 반영한다.

통신 계약 + BE/FE/공용 Plan에 대해 검증 루프를 통과해야 확정된다. **리뷰어 = `REVIEW`의 `plan`** (`review-config.md` §2 — `codex`: Codex `review` 슬롯(`$CODEX_MODELS` — 기본 effort 티어링: Simple·Standard → xhigh / Complex·Critical → max), `gemini`: gemini CLI(§3), `claude`: Claude 3관점 패널(`codex-mode.md` §6)).

```
for iteration in 1..3:
  ① Plan 리뷰 (Architect 관점, 리뷰어 = REVIEW plan) — stateless 보완을 위해 매회 전달:
     Spec / 통신 계약 v최신 / BE·FE·공용 Plan v최신
     / (N≥2) 이전 iteration Diff 요약 + 기각 피드백·사유
     리뷰 관점: 계약-Plan 추적성, 파일 소유권 충돌, shared artifact owner 명확성,
               책임 전가 여부, 통합 테스트·롤백 조건 누락, 더 단순한 구현 경로
  ② 판정: APPROVE → 탈출 / CONCERN → 타당한 항목 반영(또는 기각 사유 기록) / REJECT → 수정
  ③ Iteration Diff Log를 상태 파일 `Plan Verification Log`에 append
     (Verdict / 반영 / 기각+사유 / 변경 요약)
```

| 종료 조건 | 결과 |
|----------|------|
| 리뷰어 `APPROVE` | **PROCEED** → 통신 계약·Plan 승인(아래) → ExitPlanMode로 Plan 확정 |
| 사용자가 명시적으로 루프 종료 지시 | **USER-INTERRUPTED** → 잔존 이슈 기록 후 진행 |
| Claude 패널 실패 (유효 verdict 3개 미달 — codex-mode.md §6) | **CODEX-UNAVAILABLE** → 사유 기록 후 진행. Codex 호출 실패 자체는 §7대로 패널 폴백이며 이 코드가 아니다 |
| 3회 도달, 미APPROVE | **BLOCKED:MAX_ITERATIONS** → 아래 선택지 제시 |

3회 도달 시 선택지:
> "Plan 검증 루프가 3회에 도달했습니다. 미해결 이슈: {요약}
> 1. 현재 Plan으로 진행 2. 중단"

안전장치: 변경 0건 iteration → 즉시 중단·보고.

루프 종료 후 `ExitPlanMode` 전의 승인 화면에서 **통신 계약을 별도 항목으로 먼저** 보여 준다: 최종 Integration Contract(`CT-nn` 표)의 승인 / 수정 / 중단을 받는다 (Plan 승인과 같은 절차 — 따로 한 번 더 묻지 않는다). 수정이면 No Silent Contract Drift대로 Phase 2(해당 조항만) → 3 → 4.1~4.3(영향받는 Plan) → 4.4 루프를 다시 거치고, 바뀐 조항만 재승인받는다. 이 재진입은 바뀐 조항에 대한 새 4.4 루프다 (상한 3회를 새로 센다). 승인 시각은 Plan과 함께 보관했다가 Phase 5에서 `Plan Verification Summary`에 기록한다. FE를 같은 실행에서 구현하므로 FE 레포 이슈는 만들지 않는다 (BE 단일 도메인 Phase 4.5와 다른 점).
이어서 완료 조건·티어·원격 효과를 포함한 Plan을 공유한다. 같은 Spec·Plan·대상·효과의 기존 승인을 재사용하고 미승인 변경만 구체적으로 승인받는다. `ExitPlanMode`로 Plan을 확정하며 호스트 필수 승인은 따른다. 상태 파일에 `Plan Verification Summary`(Total Iterations / Convergence / 잔존 이슈)를 기록한다.

## Phase 5: 브랜치 + 상태 파일

`PUBLISH_POLICY=pr`일 때만 feature 브랜치를 만든다: `git checkout -b feat/{작업-요약-kebab-case}`

> Phase 5 진입 시 MUST: `contract-templates.md`의 "상태 파일 템플릿"대로 `{STATE_FILE}`을 작성하고,
> `fullstack-tdd.md`의 "TDD 적용 판정"과 "Phase 5: 도메인별 회귀 Baseline 수집"을 수행한다.

Baseline 전에 `FS_OVERLAYS`에 진입 시 선택한 플러그인 이름을 쉼표로 연결해 기록한다. 선택하지 않았으면 `none`이다. [검증 설정](review-config.md) §6의 Test Plan은 BE·FE 각각의 플러그인 루트에서 standard로 산출하고 `## Test Plan`에 `be`와 `fe`를 키로 하는 단일 JSON 블록으로 보존한다. 재개할 때 설치 목록으로 이 값을 다시 결정하지 않는다.

상태 파일의 `## Flags`(`MODE: fs / HARD_MODE / TDD / REFLECT / TIER: standard(고정) / CODEX / CODEX_MODELS(`$CODEX_MODELS` 확정값) / RUN_ID / START_SHA`)·`## Codex Runtime`(`$CODEX_RUNTIME` 값 그대로 — `active`로 초기화하지 않음)·`## Plan Verification Log`(Phase 4.4 누적분 복사)는 **최초 작성 시 1회** 기록한다. `## Run`은 `run-lifecycle.md`대로 기록한다. `RUN_ID`는 Pre-flight 결과를 사용하고 `START_SHA`만 템플릿 명령으로 수집하며 이후 재생성·수정하지 않는다 (풀스택은 Test Baseline이 도메인별이라 `START_SHA`가 유일한 시작 커밋 기록이다).

여기가 **유저와 대화 가능한 마지막 지점**이다 — baseline 수집이 실패하면 자율 실행 진입 전에 선택지를 제시한다.
TDD 판정은 **도메인별로 따로** 한다. BE만 SKIP되고 FE는 활성일 수 있다.

## Phase 6: 계약 기반 TDD 구현 (Red → Green)

> Phase 6 진입 시 MUST: 같은 폴더의 `fullstack-tdd.md`와 `fullstack-agent-prompts.md`를 Read한다.

`$TDD = false`이거나 Phase 5에서 양 도메인 모두 `SKIPPED:*`면 **6.1을 건너뛰고 6.2만 실행한다**.

### Phase 6.1: 계약 테스트 우선 (Red) — 배리어 필수

`CT-nn`·`F-nn`·`EC-nn`을 근거로 실패하는 테스트를 먼저 작성한다. 근거 밖의 테스트는 작성하지 않는다.

| 테스트 종류 | owner |
|------------|-------|
| BE 로컬 / FE 로컬 | 각 도메인 에이전트 (`codexMode: max`: Codex `write` 슬롯(`workspace-write`), 실패 시 항상 이어서 — codex-mode.md §5) |
| **공용 계약 스키마** | **오케스트레이터** (도메인 에이전트는 수정 금지) |

**배리어**: 계약이 영향을 주는 **모든 도메인**이 유효 Red 또는 근거를 동반한 `N/A(영향 없음)`를 반환해야 6.2로 넘어간다.
한쪽만 Red인 상태로 Green을 시작하면, 먼저 구현된 쪽이 계약을 대체해버린다.

종료 판정과 후속 처리는 `fullstack-tdd.md`의 "Phase 6.1 종료 판정"을 따른다.
**계약 조항 자체가 모호해 테스트를 쓸 수 없으면 Phase 2로 복귀한다.**

### Phase 6.2: 병렬 구현 (Green)

> BE/FE 구현 에이전트를 `fullstack-agent-prompts.md`대로 **같은 메시지에서 병렬 호출**한다. `codexMode: max`면 두 호출 모두 Codex `write` 슬롯(`workspace-write`, 역할 파일 = 해당 프롬프트 절)으로 치환하고 §5 쓰기 안전(병렬 = 항상 이어서)을 적용한다.

병렬 모드에서는 `writer-safety.md`의 별도 checkout/allow_files/종료·scope 배리어를 적용한다. 구현 에이전트의 git index·커밋·공유 상태/노트 쓰기를 금지한다. 양쪽 완료 배리어 후 오케스트레이터만 결과를 기록하고 검증한 변경을 순차 stage/commit한다.
TDD 활성 시 **테스트 파일 수정 금지**와 `[TestConflict]` 보고 규칙을 프롬프트에 추가한다.
구현 중 계약 변경이 필요하면 즉시 Phase 2로 돌아간다 (No Silent Contract Drift).
`[TestConflict]`가 계약 조항과 연결되어 있으면 오케스트레이터가 임의 판정하지 않고 **Phase 2로 복귀**한다.

## Phase 7: 도메인별 품질 루프 (최대 3회)

`fullstack-overlays.md`의 convention/E2E/품질 리뷰/doc-sync hook을 각 BE 단계에 적용한다. minmos 선택 시 문서 동기화는 apiDocsPath 조건 없이 Apidog hook으로 치환한다. 리뷰어 수정 제안은 domain owner가 반영하고 오케스트레이터가 결과/tree를 갱신한다.

Phase 7 시작 전 `{STATE_FILE}`의 상태를 갱신한다. 각 도메인 루프의 서브 에이전트는 도메인별 실패 심각도에 맞는 model/effort를 Agent 도구 인자로 전달한다.

- **백엔드 루프**: ① build + `{lintCommand}` + `{testCommand}` (BE `quality-loop.md` Phase 8.1 — lint 실패는 범위 안 파일만 수정) ② simplify 스캔 — 루프 안에서 실행하지 않는다 (아래 "루프 뒤 simplify 스캔") ③ convention lint — `/be-harness:convention-check --lint-only` (아래) ④ `/be-harness:e2e-test-loop --max-iter 3` ⑤ API 계약 변경 + `apiDocsPath` 존재 시 문서 동기화
- **프론트엔드 루프**: ① build + type-check ② simplify 스캔 — 루프 안에서 실행하지 않는다 ③ convention lint — `/fe-harness:convention-check --lint-only` (아래) ④ `/fe-harness:test-loop --max-iter 3` ⑤ lint — FE `agent-prompts.md` Phase 7.6 절차의 lint 부분만 (Bash 직접 실행, 실패 시에만 수정 위임. 7.6 안의 "Convention lint (7.3)" 블록은 실행하지 않는다 — ③이 실행한다)

**③ convention lint (에이전트 아님)**: ③ 직전에 common 오케스트레이터가 writer 종료 후 자기 collector로 최신 scope를 수집한다 (`--ocr` 없음, `--out`으로 저장 — 그 scope.json의 절대 경로가 `{SCOPE_FILE}`이다). 그 다음 오케스트레이터가 Skill tool로 도메인 스킬을 `--lint-only --scope {SCOPE_FILE} --start-sha {START_SHA}` 인자와 함께 직접 부른다. LLM은 컨벤션을 판정하지 않는다. 반환된 수정 대상 finding을 그 도메인의 소유 경로로 거른 뒤 domain owner 수정에 넘기고, 그 도메인의 수정으로만 센다. 보고만·`pre_existing` 항목은 수정으로 세지 않는다.
**루프 뒤 simplify 스캔 (② — 1회, 보고 전용)**: 두 도메인 루프가 끝난 뒤 도메인마다 1회 `/be-harness:simplify-loop --dry-run`, `/fe-harness:simplify-loop --dry-run`을 실행한다. 후보는 고치지 않고 Workflow Report에만 남긴다. 탈출 조건의 "수정 0건"에 넣지 않는다.

`STEPS` off(`review-config.md` §5): `simplify=off` → 양쪽 ②(루프 뒤 스캔) = `SKIPPED:CONFIG` · `e2e=off` → BE ④ = `SKIPPED:CONFIG`, FE ④ = `test-loop --unit-only --max-iter 3` · `ocr=off` → 아래 OCR 수집 생략.
품질 루프도 공유 index를 사용하므로 BE → FE 순차 실행한다. 빌드/타입 체크는 명령별 exit code를 판정하며 로그 tail 사용 시 Bash `pipefail`을 적용한다.
MUST: [ocr-review.md](ocr-review.md)를 읽고 루프 뒤 Simplify 스캔 직전에 common 오케스트레이터가 writer 종료 후 자기 collector로 최신 scope를 `--ocr` 수집한다. 각 도메인 러너에는 해당 소유 파일·역할의 검증된 groups와 status/uncovered_paths/진단을 전달하고, 러너는 실제 중첩 스킬의 스캔 입력에 인계한다. 수정이 발생하면 다음 리뷰 전에 새 artifact를 수집한다. 적용 group_id·파일·역할 및 미적용 이유를 기존 Phase 근거에 반환·보존한다. 기존 순서·수정 권한·상한은 그대로이며 OCR 실패는 기존 리뷰로 fallback한다.
각 도메인의 테스트 실패는 해당 도메인 `## Test Baseline`과 대조해 `regression` / `pre_existing` / `new_red` / `flaky`로 분류한다 (`fullstack-tdd.md`의 "Phase 7: 도메인별 회귀 대조").
**공용 계약 테스트의 실패는 도메인 루프가 고치지 않는다** — 오케스트레이터가 원인 도메인을 판정해 배정하고, 계약 자체가 문제면 Phase 2로 복귀한다.

**도메인별 테스트 판정**: `PASS` = `regression` 0건 + `new_red` 0건 / `WARN` = `flaky`만 / `FAIL` = 그 외

| 규칙 | 내용 |
|------|------|
| 독립 반복 | 각 도메인은 자기 루프만 다시 돈다 |
| 계약 위협 | 한쪽 루프 결과가 계약을 흔들면 둘 다 멈추고 Phase 2로 복귀 |
| 탈출 | 해당 도메인 수정 0건 **AND** 필수 테스트 통과. TDD SKIP은 baseline 대조만 생략하며 실행한 검사의 실패와 미완료를 유지한다 |
| 상한 | 최대 3회. 실패하면 `BLOCKED:TEST_NOT_GREEN` 보존 → 가능한 Phase 8 진단 → Phase 9 BLOCKED → Phase 10/11 결정·보고. green/DONE으로 바꾸지 않음 |

## Phase 8: 통합 검증

### Phase 8.1: 계약 격리 Read-back

통합 검증에 들어가기 전에, **계약을 모르는 에이전트 2개**가 각각 백엔드·프론트엔드 구현만 읽고 "이 코드가 실제로 주고받는 계약"을 복원한다.
Phase 8.2는 frozen contract를 **보면서** 코드를 검증하므로 "대충 맞네"로 통과하기 쉽다. 계약을 가린 상태에서 복원한 뒤 대조해야 실제 이탈이 드러난다.

> **격리 규칙 (CRITICAL)**: 두 에이전트에게 `{STATE_FILE}` 경로와 frozen contract를 **전달하지 않고, 읽지 말라고 명시**한다. 다른 Phase와 달리 "상태 파일을 읽고 갱신하세요" 문구를 넣지 않으며, 상태 갱신은 오케스트레이터가 대신 수행한다.
> 이 규칙이 빠지면 에이전트가 계약을 읽고 그대로 옮겨 적어 **Diff가 항상 0건**이 되고, 이 단계는 요식 행위가 된다.

프롬프트: `fullstack-agent-prompts.md`의 "Phase 8.1" 섹션. 두 에이전트를 **병렬 실행**한다. `codexMode: max`면 8.1 복원은 Codex `explore` 슬롯, 8.2 리뷰어는 `judge` 슬롯(`read-only`)으로 위임한다 (`codex-mode.md` 매핑).

복원 결과를 받으면 **오케스트레이터가** frozen contract와 3방향 대조한다:

| 축 | 의미 |
|----|------|
| **BE ↔ contract** | 백엔드가 계약에서 이탈했는가 |
| **FE ↔ contract** | 프론트엔드가 계약에서 이탈했는가 |
| **BE ↔ FE** | 양쪽의 관측 사실이 서로 다른가. 양쪽이 명시 계약에서 같은 방향으로 이탈하면 이 축은 일치할 수 있고 위 두 축이 모두 FAIL |

정규화한 관측 사실을 `workflow_policy.py compare`에 `{contract:{사실ID:값},be:{…},fe:{…}}`로 전달해 3축 차이를 기록한다. 필드 존재/타입, method/path/status 등을 같은 키로 맞추고 원본 코드 위치를 별도 보존한다. 이는 수집한 사실의 정확한 비교이며 코드 전체·OpenAPI 동치 검증을 대신하지 않는다. 빈/미수집 사실은 PASS로 만들지 않는다.

불일치 항목은 Phase 8.2의 검증 대상 목록에 **우선 항목으로 추가**한다. Phase 8.1 자체는 코드를 수정하지 않는다.

### Phase 8.2: 통합 검증

frozen contract와 실제 코드를 다시 맞춘다. 반드시 검증할 항목:

Method/Path/Event Name · Request/Response 필드명과 타입 · 에러 코드와 프론트 fallback · loading/empty/retry/disabled 상태 · 인증/권한 · 페이지네이션/커서 · 캐시 무효화/재조회

Phase 8.1이 보고한 불일치를 먼저 확인한 뒤 위 항목을 점검한다.
MUST: [ocr-review.md](ocr-review.md)를 읽고 부모가 최신 `--ocr` scope의 검증된 그룹을 준비한다. domain별 소유 파일과 계약·동작 정합성 항목에만 제한하고 순수 코드 품질 규칙은 Phase 7 판단자가 담당한다. Spec-only scope-reviewer의 일반 품질 역할은 확대하지 않는다. UI component-reviewer에는 컴포넌트 관련 그룹·진단을 실제 프롬프트에 전달하고 적용·미적용을 보고받는다. a11y 전문 입력과 Phase 8.1 격리 입력에는 OCR 규칙·artifact를 전달하지 않는다. OCR 누락/제외는 계약·변경 검토 범위를 줄이지 않는다.

권장 리뷰 조합: 백엔드 `scope-reviewer` + 프론트엔드 `scope-reviewer` (+UI 변경 시 `component-reviewer`, 접근성 영향 시 `a11y-reviewer`).
계약 불일치 가능성이 있으면 `Complex` 이상 model/effort로 생성한다.

해결 가능한 diff는 domain owner 수정 → 관련 Phase 7 검증/overlay hook → Phase 8 재검증으로 처리한다. 계약 변경 결정이 필요하거나 상한에 도달하면 `BLOCKED:CONTRACT_DIFF`를 보존한다. 이 경우 Phase 9의 원격 작업은 금지하되 Phase 10/11의 결정·보고는 실행한다.

## Phase 9: 커밋/PR

반영 전 [실행 경로와 재개](run-lifecycle.md)의 `gate`로 각 도메인의 필수 검증을 별도로 확인한다. 그 결과만으로 통합 계약이나 hook 통과를 추론하지 않는다.

Phase 8 완료 후 `assets/workflow_policy.py fullstack`에 최신 `be/fe/contract/hooks` 판정, `fresh`(results check-current 통과), 유효 `publish_policy`, `reflect`를 전달한다. TDD 생략은 검증 PASS의 대체 근거가 아니다. 필수 hook의 미지원/실패도 hooks=PASS로 요약하지 않는다.

| 현재 근거 | Phase 9 | 다음 경로 |
|-----------|---------|-----------|
| 테스트/계약/필수 hook 실패 또는 stale | `BLOCKED:PREREQUISITES`, commit/push/PR 생략 | Phase 10(조건부) → **Phase 11 결정·보고**; 이전 실패와 미완료 보존 |
| 최신 검증 모두 PASS + PUBLISH_POLICY=pr | 소유 변경의 BE/FE 논리 커밋 → common:commit-pr의 base/VERSION/commit/Gate/push/기존 PR 절차 | Phase 10 → 11 |
| 최신 검증 모두 PASS + PUBLISH_POLICY=local | common:commit 절차로 **로컬 커밋만** | Phase 10 → 11; 원격 SHA 일치 요구 없음 |
| Assumption Gate 실패 | `BLOCKED:ASSUMPTION_UNRESOLVED`, push/PR 생략 | Phase 10 → 11 항목별 결정 |

명령 실행은 helper 출력의 계획을 보고 오케스트레이터가 수행한다. READY는 완료가 아니다. commit/검증·원격 반영 결과를 확인한 뒤에만 Phase를 DONE으로 기록한다. PR 본문은 `contract-templates.md`를 따르고 기존 완료 branch/VERSION/PR은 중복 실행하지 않는다.

## Phase 10: 회고 (조건부 — `--reflect` 시)

`$REFLECT = false`면 이 Phase 전체를 `SKIPPED:REFLECT_NOT_REQUESTED`로 기록하고 Phase 11로 간다 (보완점은 회고 산출물이므로 함께 생략). 회고는 매 작업이 아니라 주기적으로 `--reflect`를 붙여 실행하기를 권장한다.

1. `workflow-reflection`으로 회고를 남긴다 (변경량 기준 model/effort, 상태 파일 갱신).
2. 보완점은 **대상 도메인별로** 분류한다: BE → `.claude/be-harness/...`, FE → `.claude/fe-harness/...`, 풀스택 공통(계약·Feature Matrix 등) → `.claude/common/skills/start-workflow.md`. 플러그인 원본은 수정하지 않는다. `강제 수단: lint` 항목은 해당 도메인 `templates.md`의 "lint 설정 반영" 절차를 따른다 (Phase 11 마감 뒤 적용, 미커밋).
3. 보완점 반영 방식 질문:
   > "1. **로컬에만 저장** (기본값) — 각 도메인의 로컬 오버라이드 파일에 append.
   > 2. **로컬 저장 + 플러그인 레포 PR** — 도메인별 submit-feedback 호출.
   > 3. **건너뛰기**."
4. 옵션 2: 로컬 저장 먼저 → 도메인별(BE/FE) 후보 분리 → 각 도메인마다 `/common:submit-feedback`을 대상 플래그(`--be` / `--fe`)와 함께 **따로** 호출. 도메인별로 별도 PR이 생성된다. 각 호출은 독립적 — 한쪽이 `SKIPPED:*`/FAILED여도 다른 쪽은 계속 진행. PR URL과 SKIP 사유를 모두 수집해 최종 보고서에 병기. 풀스택 공통 항목은 로컬 저장만 하고 PR 대상에서 제외한다.

## Phase 11: 최종 보고 + 정리 (항상 실행)

`{REPORT_DIR}` = `run-lifecycle.md` create/resume 출력의 `REPORT_DIR` (helper가 `--mode fs`로 be profile `reportDir` → 비면 fe profile `reportDir` → 둘 다 비면 `<doc root>/<project>/` 순으로 정함). BE ④ `e2e-test-loop` 등 하위 스킬에 `{RUN_DIR}`과 함께 이 값을 전달한다.

1. **보고서 초안 Write**: `contract-templates.md`의 "최종 보고 형식"(📋 Task Report 머리글 1~6)대로 `{WORK_REPORT}`를 작성한다. `### 6. 회고`는 Phase 10이 `DONE`이면 보완점 항목(도메인 분류 · 반영 방식 결정 · submit-feedback PR URL / SKIP 사유, 없으면 `없음`)을, 그 외에는 `SKIPPED:REFLECT_NOT_REQUESTED` 한 줄을 적는다. 상태 파일의 표를 복제하지 않는다 — 상세는 아카이브 부록(상태 파일 전문)이 담는다.
2. **미해결 결정** (4.1 항목이 있을 때만, TDD 여부 무관): 결정을 받는 즉시 `{STATE_FILE}`의 `## Final Decisions`에 한 줄 append (항목 | 결정 | 시각). 재개 시 기록된 항목은 다시 묻지 않는다.
3. **재검증·반영 후 상태 마감**: `finalization.md`를 Read하고 승인 수정 → Phase 7~8 관련 검증·영향 overlay hook → PUBLISH_POLICY에 따른 기존 브랜치 반영 → 보고서 갱신을 완료한다. 미해결 항목이 없을 때만 최종 Phase를 `DONE`, `Remaining Phases`를 `없음`으로 마감한다. 실패 시 상태·보고서를 미완료로 보존하고 4의 영구 아카이브는 실행하지 않는다.
4. **md 아카이브** — 마감 **후**에만 실행한다 (결정 내용이 부록에 반영되도록):

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_archive.py" report \
     --src "{WORK_REPORT}" --state "{STATE_FILE}" --run-id "{RUN_ID}" --results "{RESULTS_FILE}" \
     --report-dir "{REPORT_DIR}" --task {작업-요약-kebab-case} --start-sha "{START_SHA}" \
     --require-headings "1. Pre-Review (Plan),2. Implementation Details,3. Final Convention Review,4. 테스트 / 회귀,5. Status,6. 회고"
   ```

   `START_SHA`가 `없음`이면 `--start-sha`를 생략한다 (부록 A 커밋 목록·`touched_paths`가 생략된다). stdout의 `경로:` 값을 `## Artifacts`의 `workflow-report`에 기록하고, `상태: DEGRADED({사유})`면 `Phase Results`에 `script_fallback(workflow_archive:{사유})`를 기록한다. exit ≠ 0이면 WORK_REPORT·STATE_FILE·RESULTS_FILE을 기존 실행 디렉터리에 보관하고 경로·실패 이유를 보고한다. 수동 영구 파일 생성은 하지 않는다.
5. 채팅 출력은 **아카이브 경로 + §1 요약 + 유저 결정이 필요한 항목(4.1, `[Assumption]`)만**. 상태 파일은 기본 보관, 사용자 요청 시에만 `rm -f {STATE_FILE}`.

## 상태 코드

| 코드 | 의미 |
|------|------|
| `DONE` / `IN_PROGRESS` / `PENDING` | Phase 진행 상태 |
| `SKIPPED:{사유}` | 조건 미충족으로 건너뜀 (예: `SKIPPED:REFLECT_NOT_REQUESTED` — `--reflect` 미지정 시 Phase 10) |
| `BLOCKED:{사유}` | 진행 불가 — 사용자 개입 필요 (예: `BLOCKED:MAX_ITERATIONS`, `BLOCKED:NO_VALID_RED`, `BLOCKED:TEST_NOT_GREEN`, 계약 불일치) |
| `PASS` / `WARN` / `FAIL` | 도메인별 테스트 판정 |

TDD 진단 분류(`red_assertion`·`already_satisfied`·`cannot_compile`·`deferred_e2e`·`regression`·`pre_existing`·`new_red`·`flaky`)는 상태 코드가 아니라 **데이터**다. `## TDD Test Map`과 회귀 대조 표에만 쓴다 (`docs/skill-authoring.md` §5). `script_fallback({스크립트}:{사유})`·`codex_fallback({단계}:{사유})`도 같은 데이터 진단으로 `Phase Results` 셀에만 쓴다.

## References

| 파일 | 로드 시점 |
|------|----------|
| `contract-templates.md` | Phase 1, 2, 3, 5, 9, 11 (템플릿·리뷰 기준) |
| `entry-contract.md` | 모든 진입·재개·도메인 전환 전 |
| `fullstack-overlays.md` | Pre-flight 및 hook 실행 지점 |
| `fullstack-tdd.md` | Phase 5 (TDD 판정·baseline), Phase 6 진입 시 |
| `fullstack-agent-prompts.md` | Phase 6.1·6.2·8.1 진입 시 |
| `codex-mode.md` | 첫 리뷰어/위임 dispatch 직전 1회 (재개 포함) — Codex 모드 정의·호출 계약·쓰기 안전·Claude 패널·실패 정책 |
