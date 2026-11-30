> 이 문서는 `/common:start-workflow` 의 **풀스택 경로**(`references/fullstack.md`)에서 오케스트레이터가 **첫 리뷰어/위임 dispatch 직전 1회** Read한다 (재개 포함, 고정 Phase 트리거 없음). 단독 실행 금지.
> `{STATE_FILE}`, `{CWD}` 등 플레이스홀더 정의는 `fullstack.md` 를 따른다. `{PLUGIN_ROOT}` = `${CLAUDE_PLUGIN_ROOT}`의 절대 경로 (`printf '%s' "$CLAUDE_PLUGIN_ROOT"`로 확인).
> 마커 사이 공통 블록은 `scripts/sync-codex-mode.py`가 정본(be-harness)에서 생성한 **사본**이다 — 직접 수정하지 않는다. 마커 밖 "플러그인 매핑"만 이 플러그인이 소유한다.

# Codex 사용 모드 (`codexMode`)

<!-- codex-mode:common-begin -->
## 1. 모드 정의

| 지점 (슬롯) | `none` | `mix` | `max` |
|------|--------|-------|-------|
| Plan 검증 루프 리뷰어 (`review` — 입력은 기존대로 Spec·Plan 전문) | **Claude 패널** (§6) | Codex `review` 슬롯 | mix와 동일 |
| 특화 하네스 품질 리뷰 (`review` — 오버레이가 삽입하는 Codex 리뷰 단계) | Claude `general-purpose` 1개 = 정규 경로 (상한 불변) | Codex `review` 슬롯 | 동일 |
| 탐색·수집 / 이해·요약 (`explore` — haiku·sonnet급 작업) | Claude | Claude | Codex `explore` 슬롯, `read-only` |
| 읽기 전용 판정 (`judge` — 스코프·품질·접근성 리뷰어, 검증기, 통합 스캐너, 엣지 케이스 분석, 성찰) | Claude 등급표 | Claude 등급표 | Codex `judge` 슬롯, `read-only` — **검사만** 수행. 빌드·테스트 명령은 오케스트레이터/러너가 실행해 로그 경로를 전달 |
| 쓰기 (`write` — 구현, Red 테스트 작성, 빌드·품질·E2E 수정, 문서 동기화) | Claude 등급표 | Claude 등급표 | Codex `write` 슬롯, `workspace-write` (§5 쓰기 안전) |
| 오케스트레이션 — 항상 Claude | ① 오케스트레이터 ② **스킬 러너** (Codex는 Skill tool을 못 부르므로 스킬 실행은 Claude `general-purpose`; `max`면 내부 리프를 이 계약으로 위임) ③ PR 에이전트 (Assumption Gate 유저 확인 + push 네트워크) | 〃 | 〃 |

- 세 모드 모두 **절차·상한·종료 조건·티어 규칙 불변** — 실행 주체와 리뷰어의 모델·effort만 바뀐다. 검증 티어와 직교한다. 예외: be·fe SKILL.md의 Plan 보강 실행 수는 `REVIEW`의 `plan`을 본다.
- **슬롯 라우팅 원칙**: Plan 검증 루프·특화 하네스 품질 리뷰 = `review`, 그 외 읽기 전용 판정 = `judge`, 탐색·요약 = `explore`, 쓰기 = `write`. sandbox는 슬롯에 고정된다 (provider·모델과 무관). 두 리뷰 지점의 실행 주체는 공통 설정 `REVIEW`가 최종 결정한다 — `codex`일 때만 이 표의 `review` 슬롯, `gemini`·`claude`는 `review-config.md` §2.
- **슬롯 기본값** — profile `codexModels`로 슬롯 단위 교체 (§2.1). 아래 표가 저장소 내 OpenAI 모델 리터럴의 유일한 위치다:

<!-- codex-mode:defaults-begin -->
| 슬롯 | 기본 provider / model | 기본 effort | sandbox (고정) |
|------|----------------------|------------|---------------|
| `review` | `openai` / `gpt-5.6-sol` | `tiered` = 난이도 1~6 `xhigh` / 7~10 `max` (풀스택 Simple·Standard → `xhigh`, Complex·Critical → `max`) | `read-only` (Spec·Plan 전문 전달) |
| `explore` | `openai` / `gpt-5.6-luna` | `medium` | `read-only` |
| `judge` | `openai` / `gpt-5.6-luna` | `xhigh` | `read-only` |
| `write` | `openai` / `gpt-5.6-sol` | `high` | `workspace-write` (§5) |
<!-- codex-mode:defaults-end -->

- 지점 ↔ 에이전트·Phase 번호·역할 파일 매핑은 이 문서 하단 "플러그인 매핑" 표가 정의한다.
- 질문형 에이전트(엣지 케이스 분석 등)를 Codex로 위임하면 유저 질문 대신 `## 확인 필요 질문`을 반환받아 오케스트레이터가 유저에게 묻고, 답을 붙여 1회 재호출한다 (비대화형이면 `[Assumption]`으로 진행).
- `max`이고 세션 모델이 opus/fable 계열이 아니면 Pre-flight에서 1줄 고지한다 (차단·질문 없음).
- **단일 작성자**: `{STATE_FILE}`은 오케스트레이터(또는 현재 스킬 러너)만 쓴다. Codex 리프는 구조화된 결과만 반환한다. `{IMPL_NOTES}` append는 직렬 쓰기 작업에만 허용하고, 병렬 슬라이스는 결과로 반환해 오케스트레이터가 append한다.

## 2. 저장·resolve

- profile 필드 `codexMode: none | mix | max` (`init` 질문 기본 `mix`). 모든 입력(`--codex`·profile·질문 응답)은 trim 후 exact 일치만 유효하다.
- **resolve (진입 시 1회)**
  - ① 재개(`run-lifecycle.md` 검증 성공): `## Flags`의 `CODEX`와 `## Codex Runtime`을 함께 읽고 **재초기화하지 않는다**. `CODEX` 없음(구 상태 파일) → profile `codexMode` → 없으면 `mix`로 보완 기록 + 고지. `## Codex Runtime` 없음 → `상태: active`로 보완. `--codex`는 무시 + 고지, profile 미기록.
  - ② 신규: 대화 가능 여부를 먼저 판정 → `--codex` > profile > (대화형) 아래 질문 / (비대화형) `mix` ephemeral.
  - ③ 값 불일치(예: `maximum`, 대문자): 대화형이면 잘못된 값 고지 + 재질문 1회 (유효하면 명시 입력으로 기록·잘못된 값 교체 / 2차 불일치 → profile·상태 파일 불변, 입력 오류로 종료). 비대화형이면 `mix` ephemeral + 경고, profile 불변.
- **profile 기록**: 명시 입력(`--codex` 또는 질문 응답)이 있을 때만, writable `.claude/{harness}.local.md`에만 (레거시 읽기 전용 profile 제외), 시점 = Plan 모드 진입 전(Pre-flight). ephemeral(저장 안 됨) = 레거시 profile만 있는 경우(`init` 안내) · 비대화형 실행.
- 상태 파일: `## Flags`에 `CODEX: {mode}` (불변) + `CODEX_MODELS` (§2.1) + `## Codex Runtime` (`상태: active | fallback(…)` — 문법은 §7 / `pending` 표). 새 `RUN_ID`에서만 초기화한다.
- 질문 문구 (`AskUserQuestion` 3지선다, 권장 `mix`):
  > "Codex 사용 모드를 선택하세요 (profile `codexMode`에 저장됩니다):
  > 1. `mix` (권장) — Plan 검증 리뷰만 Codex `review` 슬롯(기본 OpenAI sol)이 수행
  > 2. `max` — mix + 탐색·판정·구현 서브에이전트를 Codex 슬롯 모델(`explore`·`judge`·`write` — 기본 OpenAI luna·sol)로 위임해 Claude 토큰 최소화
  > 3. `none` — Codex 미사용, 리뷰는 Claude 다관점 패널"
- doctor: `codexMode ≠ none`이면 Codex MISSING = **WARN**("실행 시 Claude 폴백 예정", 비차단). `none`이면 `N/A(codexMode=none)`. provider 점검은 §7 doctor 항목.
- Workflow Report §1에 `Codex 모드: {mode} · 모델: 기본 | {CODEX_MODELS}{ · runtime: fallback(…)}` 1줄을 적는다.

### 2.1 위임 모델 슬롯 (`codexModels`)

- profile 필드(선택) — 슬롯 = `review | explore | judge | write`, 생략 슬롯 = §1 기본값 표. provider 정의(URL·키)는 하네스 profile이 아니라 Codex `~/.codex/config.toml`의 `[model_providers.<id>]`에 둔다 (PROFILE.md "Codex provider 설정"):
  ```yaml
  codexModels:
    review: { provider: zai, model: glm-5.3, effort: high }        # provider = openai | [model_providers.<id>]의 id
    write:  { provider: openrouter, model: moonshotai/kimi-k2.7 }  # effort 생략 + 비-openai → effort 미전달
  ```
- 슬롯 레코드 = `{provider, model, effort?}` — `provider`·`model`은 함께 필수, 그 외 키·알 수 없는 슬롯 = 무효. `provider` = `openai` 또는 `^[A-Za-z0-9_-]+$` (대소문자 보존 — Codex 테이블 키와 exact match). `model` = `^[A-Za-z0-9._:/-]+$` (`,` `@` `=`·공백 금지 — `@` 포함 모델명은 미지원). `effort` ∈ `minimal | low | medium | high | xhigh | max | ultra | tiered` (`tiered`는 `review`만).
- **effort 전달**: 명시값 → 그 값 (`tiered`는 해당 워크플로우가 확정한 종합 난이도(확정 후 불변 — 확정 시점은 아래 플러그인 매핑)로 `xhigh|max`를 **변환 후** 전송 — 문자열 `tiered` 전송 금지). 생략 → `openai`면 기본값 표의 effort, 비-openai면 `model_reasoning_effort` 키 자체를 생략. 거부는 §7 슬롯 latch. 컨텍스트 창·reasoning summary 등 모델 메타데이터는 Codex `model_catalog_json`/root 키로 유저가 설정한다 (슬롯별 `config` 패스스루 없음).
- **`--codex-models {슬롯}={값}[,{슬롯}={값}]`** — `{값}` = `{provider}/{model}[@{effort}]` | `default`(슬롯 키 삭제 = 기본값). provider는 항상 명시(OpenAI도 `openai/{model}`): provider = 첫 `/` 앞, model = 그 뒤 ~ 마지막 `@` 앞, effort = 마지막 `@` 뒤. **원자적** — 빈 항목·중복 슬롯·알 수 없는 슬롯·패턴 불일치가 하나라도 있으면 플래그 전체 무효.

| 입력 | 결과 |
|------|------|
| `review=zai/glm-5.3@high` | {zai, glm-5.3, high} |
| `write=openrouter/moonshotai/kimi-k2.7` | {openrouter, moonshotai/kimi-k2.7, effort 미전달} |
| `judge=openai/{model}@xhigh` · `explore=ZAI/glm-5-turbo` | {openai, {model}, xhigh} (`{model}` = 플레이스홀더 — 실제 값은 model 패턴을 따라야 함) · provider `ZAI` 보존 (소문자화 없음) |
| `write=default` | `write` 키 삭제 → 기본값 |
| `write=zai/glm-5.3@tiered` · `review=a/b,review=c/d` · `review=,judge=x/y` · `review=glm-5.3@high` | 무효 (`tiered`는 review 전용 · 중복 · 빈 항목 · provider 없음) → 플래그 전체 무효 |
| `review=moonshotai/kimi@high` (provider `moonshotai` 미정의) | 파싱 통과 → 실행 시 §7 `provider:moonshotai:model_unavailable(provider)` |

- **병합 = 슬롯 레코드 단위** (필드 상속 없음): 슬롯마다 `플래그 > profile > 기본값` 순으로 유효한 첫 레코드를 통째로 채택한 뒤 effort 전달 규칙을 적용한다.
- **검증** (모든 입력원 동일): 명시 입력(플래그·init/질문 응답)이 무효 → 대화형: 잘못된 항목 고지 + 재입력 1회 (2차 무효 → profile·상태 파일 불변, 입력 오류로 종료) / 비대화형: 플래그 무시 + 경고, profile 불변. 저장된 profile의 무효 슬롯 → 그 슬롯만 기본값 + 경고 (실행 계속, profile 불변, doctor `INVALID_SLOT`).
- **profile 기록**: 명시 입력이 있을 때만, `codexMode`와 같은 writable profile의 `codexModels`에 유효 슬롯만 병합 기록 (`default` = 키 삭제). profile 부재·레거시만 → ephemeral + `init` 안내 (파일 생성·수정은 `init` 소유). 시점 = Pre-flight, `codexMode` resolve **직후**.
- **resolve 순서(고정)**: ① `CODEX` 확정 → ② `none`이면 terminal — `CODEX_MODELS: N/A`, provider 점검·dispatch·latch·minmos 매핑 전부 N/A (profile `codexModels` 무시) → ③ 그 외에만 슬롯 resolve.
- **상태 파일**: `## Flags`에 `- CODEX_MODELS: review={provider}/{model}@{effort},explore=…,judge=…,write=…` — 4슬롯 고정 순서, effort는 **확정값만**: enum 값 = 그대로 전송 / `-` = `model_reasoning_effort` 키 생략 (문자열 `-` 전송 금지) / `tiered`는 기록 금지 — 해당 워크플로우가 확정한 종합 난이도로 `xhigh|max`를 확정해 기록 (확정 후 불변). 불변, `CODEX: none`이면 `N/A`. 상태 파일 생성 이전에는 세션 변수 `$CODEX_MODELS` (난이도 확정 전엔 `tiered` 심볼, 확정 시 값으로 치환 — Plan 루프 dispatch는 그 값. 난이도가 없는 실행(Analyze/Verify)은 `review`를 `xhigh`로 확정). 호출은 이 문자열만으로 결정된다 — 재개 중 profile 재독 없음 (상태 `review=openai/{model}@max` + 그 사이 profile이 `zai`로 바뀜 → 호출은 여전히 `openai/{model}@max`).
- **재개**: `CODEX_MODELS`가 기준 — `--codex-models` 무시 + 고지, profile 미기록. 구 상태 파일(`CODEX_MODELS` 없음) → `CODEX` 확정 후(`none`이면 `N/A`) **기본값**으로 보완 기록 + 고지 (profile 재독 금지). 상태 파일 생성 이전 중단은 재개 대상이 아니다 — Pre-flight부터 재시작 (명시 입력은 Pre-flight에서 이미 profile에 기록됨. 비대화형 ephemeral만 재입력).
- **풀스택**: `--fs` 경로에서만 소비·resolve·기록 (단일 도메인 위임은 플래그 통과). 읽기 = `codexModels` **블록 단위** — be profile 블록 → 없으면 fe 블록 → 둘 다 없으면 기본값 (슬롯 교차 병합 없음) → 플래그는 그 위에 슬롯 단위 덮어쓰기. 기록 = 명시 입력을 존재하는 writable be·fe profile **모두**에 병합 — 대상 profile에 `codexModels` 블록이 없으면 resolve에 사용한 블록을 먼저 복사한 뒤 명시 슬롯을 적용한다 (다음 실행의 블록 단위 읽기 = 이번 resolve 결과) (레거시 fe → fe `init` 안내, writable 대상 없음 → ephemeral, 어느 경우도 profile 생성 없음). 하위 에이전트는 상태 파일 `CODEX_MODELS`만 소비 (재-resolve·재저장 금지).

## 3. 호출 계약

단일 경로 `mcp__codex__codex` (CLI 폴백 없음):
- `model`: `{슬롯.model}` · `config`: `{"model_provider": "{슬롯.provider}", "model_reasoning_effort": "{effort}"}` — `model_provider`는 **항상 명시**(유저 root config의 `model_provider`와 무관 — 호출은 슬롯 삼중항의 순수 함수), `model_reasoning_effort`는 `CODEX_MODELS`의 확정값(`-`면 키 생략). 슬롯 값 출처 = `{STATE_FILE}` `## Flags` `CODEX_MODELS` (상태 파일 생성 이전 `$CODEX_MODELS`).
- `sandbox`: 슬롯 고정 — `review`·`explore`·`judge` `read-only` / `write` `workspace-write` · `"approval-policy": "never"` · `cwd`: 병렬 writer는 `{WRITER_CWD}`(writer-safety.md), 읽기/단일 실행은 `{CWD}`
- `prompt`: 기존 references의 해당 에이전트 프롬프트 본문 그대로 (+ §4 `required_reads`·결과 상한 문구). "Agent tool" 호출을 이 호출로 치환한다.
- `developer-instructions` 3줄 — ① "역할 정의 `{역할 파일 절대 경로}`를 먼저 Read하고 그 규칙을 따르세요." ② "프로젝트 오버라이드가 있으면 함께 Read하세요: `{CWD}/.claude/{harness}/common.md`, `{CWD}/.claude/{harness}/agents/{name}.md`" (존재하는 것만) ③ "결과는 프롬프트가 지정한 형식으로만 반환하세요." general-purpose 작업은 ①·②를 생략한다.
- 에이전트 정의의 `allowed-tools`는 sandbox로 대체한다.

## 4. 토큰 계약

절감 대상은 **Claude가 직렬화하는 프롬프트·결과(오케스트레이터 컨텍스트)**다. Codex 측 입력 토큰·총비용은 보장 대상이 아니다.
- 상태 파일 생성 이후의 위임은 파일 내용 대신 **절대 경로 + `required_reads`(파일·섹션 목록)**를 전달한다 — 상태 파일·역할 정의·스킬 규칙은 Codex가 직접 읽는다.
- 결과 상한: 기존 보고 형식 유지 + 요약 ≤ 15줄 · 근거 `파일:줄` ≤ 5건 · 실패 로그 ≤ 20줄. diff·로그 전문 반환 금지 (상세는 파일에 남긴다).
- Plan 검증 루프 리뷰는 예외 — 상태 파일 이전 단계이므로 기존대로 Spec·Plan 전문을 전달한다.

## 5. 쓰기 안전 상태 머신 (Codex `workspace-write` 호출과 그 Claude 폴백에만 적용)

단위 = 쓰기 단계 1회 (구현 · Red · 빌드 수정 · 품질 수정 …). 호출 ID = `{단계}-{슬라이스 ID | single}`.

- **스냅샷 `S`** (sequential만) = `HEAD` + 임시 인덱스 트리 해시. 실제 인덱스·호출 셸 환경은 불변:
  ```bash
  ( d=$(mktemp -d) && trap 'rm -rf "$d"' EXIT && export GIT_INDEX_FILE="$d/index" && git read-tree HEAD && git add -A && printf '%s %s\n' "$(git rev-parse HEAD)" "$(git write-tree)" )
  ```
  비0 종료·빈 출력 = 닫힌 실패 (S 불명 → "진행"으로 간주). `{STATE_FILE}`·`{IMPL_NOTES}`가 오버라이드로 작업 트리 안에 있을 때만 `git add -A -- . ':(exclude){경로}'`로 제외한다.
- **호출 전 영속**: `writer-safety.md`를 Read해 실행 소유 receipt(run/call/host/job·실제 PID identity)를 기록한다.  `## Codex Runtime`의 `pending` 표에 행 `| {호출 ID} | {사용 종류 목록} | {범위 all \| slice:{id}} | {S0 \| -} | {핸들 \| -} |`을 dispatch **전에** 기록한다 (병렬 슬라이스는 모든 행을 기록한 뒤 한 메시지로 동시 dispatch). 논리 호출 행의 각 시도 receipt는 보존한다. 행은 종료 증거와 결과 검증을 확인한 뒤에만 해소한다.
- **실행**: 120초 초과 시 Claude Code가 백그라운드 태스크로 전환한다 → 핸들을 행에 기록하고 완료 알림을 **최대 30분** 대기 (대기 중 재호출·Claude 폴백·다음 쓰기 단계 시작 금지). 완료 → 결과 형식 검증 → `VERIFIED` / `FAILED(invalid_result)`.
- **선행 호출 종료 확인** = 모든 전이의 공통 전제. `writer_guard.py check-stop`이 실제 호스트 종료 근거와 소유 ID를 검증해 STOP_CONFIRMED일 때만 아래 매트릭스를 적용한다. MCP 오류·timeout·stop 접수만으로 종료를 인정하지 않는다. 불명은 BLOCKED:WRITER_UNKNOWN(재호출/폴백 금지).
- **재개**: pending의 소유 job/PID와 실제 종료 근거를 `writer-safety.md`대로 복구·조회한다. 핸들 유실은 사망이 아니다. 살아 있으면 대기/소유 작업 중지 확인, 불명확하면 BLOCKED로 보존하며 새 writer를 시작하지 않는다.
- `FAILED` 사유 = `tool_error` (MCP 오류·타임아웃·5xx) / `no_result` (빈 결과·대기 상한 초과·핸들 소실) / `invalid_result` (형식 검증 실패). 셋 다 동일 매트릭스 — 각 종류 최대 1회, 모든 경로가 4회 이내에 끝난다:

| 실패한 종류 | sequential 무진행 (`S == S0`) | sequential 진행 (`S != S0`, 닫힌 실패 포함) | parallel-slices (판정 없음) |
|---|---|---|---|
| `initial` | `retry` (Codex 동일 조건) | `continue` (Codex 이어서) | `continue` |
| `retry` | `fallback` (Claude 처음부터) | `continue` | — |
| `continue` | `fallback` (Claude 이어서) | `fallback` (Claude 이어서) | `fallback` (Claude 이어서) |
| `fallback` | 종료 조건 | 종료 조건 | 종료 조건 |

- 종료 조건 = 사망 규약의 종료 조건. 사망 규약(Agent tool 오류 또는 요구된 완료 보고 형식이 없는 Claude 에이전트): Phase당 최대 2회 재시도(1차 동일 조건, 2차 model 1단계 강등 — haiku는 동일 조건) 후에도 실패하면 구현·수정류는 `BLOCKED:AGENT_DIED`로 중단, 격리 필수 단계(Read-back·계약 복원)는 오케스트레이터가 대신하지 않고 `SKIPPED:AGENT_DIED`, 그 외(읽기 전용 스캔·문서·PR·성찰 등)는 오케스트레이터 축소 수행(`degraded_fallback` 기록) 후 계속한다. 이어서 프롬프트에는 변경 파일 목록·HEAD 이동과 "범위 밖 수정은 보고하고 해당 worker 결과를 보존하세요. 다른 writer의 파일을 자동 복원하지 마세요"를 포함한다.
- 병렬 slice는 `writer-safety.md`의 실행 소유 별도 checkout·정확한 allow_files·종료 배리어·`writer_guard.py scope`를 적용한다. scope PASS인 patch만 오케스트레이터가 부모에 순차 반영한다. 격리/종료 확인이 불가능하면 병렬 쓰기 금지. 다음 묶음/재시도는 앞선 pending 해소 뒤 시작한다.
- 커밋: sequential 구현 에이전트의 논리 단위 커밋은 기존 규칙 유지 (HEAD 이동 = 진행). parallel-slices는 Codex의 커밋·빌드·테스트 명령 실행 금지 (테스트 파일·스텁 **작성**은 허용), 배리어에서 오케스트레이터가 단독 수행한다.

## 6. Claude 패널 (`none`의 정규 리뷰 경로 · `mix`/`max`의 리뷰 폴백)

- **Plan 리뷰 에이전트** (Plan 보강 · Plan 검증 루프 패널 공통): `subagent_type: Plan`으로 실행한다 (시작 컨텍스트가 `general-purpose`보다 작다). 호스트가 이 타입을 거부하면 `general-purpose`로 바꾸고 1회 고지하며, 남은 Plan 리뷰도 그 타입으로 실행한다 — 이 오류는 사망 규약의 재시도로 세지 않는다. 프롬프트에 2줄을 넣는다: "응답의 첫 줄은 `**Verdict**:`다. 구현 계획을 쓰지 않는다. 파일을 만들지 않는다." · "프로젝트 루트의 `CLAUDE.md`와 profile의 컨벤션 문서가 있으면 먼저 Read한다." (이 타입은 CLAUDE.md를 싣지 않는다). 응답에 다른 절이 있어도 Verdict·Issues·Suggestions만 쓴다.
- **Plan 검증 루프 패널**: 회차마다 **패널 회차**(Logic / Architecture / Edge Cases 3관점 Plan 리뷰 에이전트 병렬, 정족수 3)나 **재확인 회차**(1개, 정족수 1)로 실행한다 (난이도 ≤ 6 sonnet, ≥ 7 opus, effort는 등급표). 입력·출력 형식·판정 이후 처리(CONCERN/REJECT·상한·카운터·티어)는 기존 루프와 동일하다.
  - 패널 회차 = 그 루프에서 Claude 패널을 처음 실행하는 회차(리뷰어가 실패해 뒤늦게 패널로 바뀐 회차 포함) · 직전 회차의 종합 판정이 REJECT인 회차 · Plan 깊이 P가 오른 직후의 첫 회차(승격 ①, 승인 전 선언 변경) · 풀스택에서 통신 계약을 수정하고 루프로 되돌아온 첫 회차. 그 외는 재확인 회차다.
  - 재확인 회차: 1개가 패널 회차에 쓴 관점 전부(Plan 보강에서 옮겨 온 관점 포함)를 한 프롬프트로 보고, 모델은 패널 슬롯 중 가장 높은 등급을 쓴다. 프롬프트에 1줄을 넣는다: "반영분만 보지 않는다. 관점별로 Plan 전체를 본다." 유효 verdict 1개 = 그 회차의 종합 판정. 사망·verdict 누락은 동일 조건으로 1회만 재실행하고(강등·`degraded_fallback` 없음), 그래도 없으면 같은 회차를 패널 회차로 실행한다 (회차 수 불변).
  - 패널 회차의 슬롯 사망 → 사망 규약(동일 조건 → 강등 재시도) → 그래도 없으면 오케스트레이터가 그 관점을 축소 수행(`degraded_fallback`) → 세션 한계로 불가하면 슬롯 무효. 응답은 왔지만 verdict 누락·범위 밖(APPROVE/CONCERN/REJECT 외)도 슬롯 사망과 동일하게 처리한다.
  - 패널 회차의 종합 (우선순위): ① 유효 REJECT ≥ 1 → **REJECT** ② 유효 verdict 3개 전원 APPROVE → **APPROVE** ③ 유효 3개·REJECT 없음 → **CONCERN** ④ REJECT 없이 유효 3개 미달 → **패널 실패 = `CODEX-UNAVAILABLE`** (light 승격 ⑤는 이때만 발동).
- **특화 하네스 품질 리뷰 패널**: `general-purpose` 1개 (리뷰 관점 전체를 한 프롬프트로). 유효 verdict 1개 = 최종값. 사망·무효 verdict → 사망 규약 → `degraded_fallback` (오케스트레이터 축소 리뷰 — 읽기 전용 작업이라 항상 verdict를 낸다). 기존 Verdict 처리·상한 불변.

## 7. 실패 정책 (진단 = `Phase Results`의 `진단` 셀, Status는 표준 코드)

| 범위 (`상태` 항목 문법) | 사유 | 감지 | 조치 |
|------|------|------|------|
| 전역 `global:{사유}` | `mcp_missing` | 도구 목록에 `mcp__codex__codex` 없음 — Pre-flight와 **모든 dispatch(병렬 묶음 포함) 직전**에 존재만 확인 (호출 없이 — 유일한 호출 전 latch). 러너는 자기 도구 목록을 재확인 | 모든 슬롯 Claude 경로, 고지. profile 불변 |
| provider `provider:{id}:{사유}` | `auth_failed` / `quota_exhausted` / `model_unavailable(provider)` | 아래 판정 순서 ④ / ③ / ①·⑦ | 그 provider를 쓰는 슬롯만 Claude (남은 위임·리뷰 — 리뷰는 §6). 다른 provider 슬롯은 계속 |
| 슬롯 `slot:{슬롯}:{사유}` | `model_unavailable(model)` / `model_unavailable(effort)` | 판정 순서 ⑥ / ⑤ | 그 슬롯만 Claude |
| 작업 (latch 없음) | `tool_error` / `no_result` / `invalid_result` | 그 외 MCP 오류(타임아웃·5xx 포함) / 빈 결과·대기 상한 초과·핸들 소실 / 결과 형식 검증 실패 | 해당 작업만 — 읽기: 1회 재시도 → Claude 폴백. 쓰기: §5 매트릭스. 진단 `codex_fallback({단계}:{사유})` |

- **분류 대상**: (a) 호출 전 = `mcp_missing` 1종. (b) 호출 후 = `mcp__codex__codex`가 **오류 결과**(threadId 없는 error)로 끝난 경우와 백그라운드 태스크 비정상 종료 알림만. 세션이 결과 본문(threadId + content)을 반환했으면 본문 문구로 latch하지 않는다 (형식 검증만 — `invalid_result`/`no_result`). "Model metadata for X not found" 경고 행은 오류가 아니다.
- **판정 순서** (앞 단계 우선, 불일치는 `tool_error`; 상태 코드 없는 단순 키워드로는 latch하지 않는다): ① 설정 로드 오류(세션 생성 전 — "Model provider `X` not found"·`wire_api` 불일치/"unsupported wire_api") → `model_unavailable(provider)` ② 5xx·타임아웃·connection refused·DNS → `tool_error` ("authentication" 등이 섞여도 일시 장애. base_url이 localhost면 "프록시 기동 확인" 힌트) ③ 429·"usage limit"·"rate limit"·"quota"·"insufficient_quota"·"credits"·"try again at" → `quota_exhausted` ④ "Missing environment variable: `X`"(X = 슬롯 provider의 `env_key`일 때만 — 그 외 변수명은 `tool_error`)·"not logged in"·"invalid api key"·401/403 → `auth_failed` ⑤ "reasoning"·"effort"를 언급하는 거부(400) → `model_unavailable(effort)` ⑥ 구조화된 모델 오류(`model_not_found` 또는 슬롯 모델명을 지칭하는 "not found|does not exist|unknown model|not supported", 404/400 — 실측 예: 400 `invalid_request_error` "The 'X' model is not supported …"; `/responses` 경로여도 본문이 모델 오류면 여기) → `model_unavailable(model)` ⑦ 모델 오류 본문이 없는 `/responses` route 404/405 → `model_unavailable(provider)` + 고지 "Responses API 미제공 — 프록시/OpenRouter 필요" ⑧ 그 외 → `tool_error`.
- **`## Codex Runtime` 직렬화**: `- 상태: active` 또는 `- 상태: fallback({항목}, …)` — 항목 = `global:{사유}` | `provider:{id}:{사유}` | `slot:{슬롯}:{사유}`, 발생 순서(병렬 묶음의 결과는 dispatch 순서로 분류), (범위, 대상) 중복 시 최초 1건만, 삭제 없음. 예 `fallback(provider:zai:auth_failed, slot:write:model_unavailable(effort))`. 구 형식 `fallback({사유})`(접두 없음)는 재개 시 1회 `global:{사유}`로 정규화 기록 + 고지 (구 실행은 전 슬롯 openai — 전체 latch와 동치). 상태 파일 생성 이전의 latch는 세션 변수 `$CODEX_RUNTIME`에 같은 문자열로 보유하고, 상태 파일 생성 시 바이트 동일 복사한다 (`active`로 초기화하지 않는다).
- **전이**: 오류 분류 → `상태` 갱신(latch면) → §5 pending 처리 → 진단 `codex_fallback({단계}:{사유})`. dispatch 판정 = `global` 항목 / 슬롯 provider와 일치하는 `provider` 항목 / 슬롯명 일치 `slot` 항목 중 하나라도 있으면 Claude. **대표 사유** = 적용 가능한 항목 중 `상태` 발생 순서상 최초 항목의 사유 — 진단·minmos 매핑·고지에 동일하게 쓴다. latch는 **dispatch 시점** 판정이다: 확정 이후 그 범위의 신규 dispatch 금지, 진행 중인 호출은 규칙대로 완료·판정 (성공 결과는 유효). 병렬 묶음은 dispatch 전에 MCP 확인·latch 확정 후 한 메시지로 보낸다. 러너의 `mcp_missing` 보고 = latch 확정. latch 사유로 실패한 쓰기 호출은 §5 매트릭스의 `retry`·`continue`를 건너뛰고 `fallback` 행 직행 (무진행 → Claude 처음부터 / 진행·parallel → Claude 이어서). `pending` 표는 §5 그대로 `workspace-write`(= `write` 슬롯) 전용 — provider는 `CODEX_MODELS`에서 복원, 읽기 호출은 pending 없음 (재개 시 그 단계 재실행).
- 리뷰 폴백 = §6 패널이 리뷰를 수행한다 (`codex_fallback(plan_review:{사유})`, 승격 ⑤ 미발동). `review` 슬롯 latch → 그 리뷰 전체가 패널 (부분 혼합 없음). **`CODEX-UNAVAILABLE`은 §6 패널 실패만을 뜻한다.**
- 특화 하네스의 `SKIPPED:CODEX_*`는 "Codex 호출 항목은 건너뛰고 리뷰는 패널이 수행"이다 — `review` 슬롯에 적용되는 대표 사유가 `quota_exhausted` → `SKIPPED:CODEX_QUOTA_BLOCKED`, 그 외(`mcp_missing`·`auth_failed`·`model_unavailable(…)`) → `SKIPPED:CODEX_UNAVAILABLE`. latch 없는 작업 단위 실패(`tool_error` 재시도 소진·`no_result`·`invalid_result`)로 패널이 수행한 리뷰는 `SKIPPED:CODEX_*` 없이 진단 `codex_fallback({단계}:{사유})`만 기록한다. 리뷰 상한·`BLOCKED:*`·재실행 규칙은 불변.
- Codex 위임 실패는 사망 규약 대상이 아니다. Claude 폴백 에이전트부터 사망 규약을 적용한다.
- **doctor** (`codexMode: none` → `N/A`): `codexModels`의 비내장 provider(`openai`·`ollama`·`lmstudio` 제외)마다 `${CODEX_HOME:-$HOME/.codex}/config.toml`에서 `grep -E '^\[model_providers\.("?){id}\1\]'`(quoted 표기 허용, exact case) → 없으면 `NO_TABLE`; 있으면 인증 3방식 대등 — `env_key` 변수명만 읽어 설정 여부(`ENV_UNSET`) / `experimental_bearer_token`(`BEARER_TOKEN`, 비권장) / `[model_providers.{id}.auth]`(OK); `wire_api`가 있고 `responses`가 아니면 `WIRE_API`; `{CWD}/.codex/config.toml`에만 정의 → `PROJECT_ONLY`(provider/auth는 `~/.codex/config.toml`로 — 프로젝트 config는 auth 불가); profile 무효 슬롯 → `INVALID_SLOT`. 보고 `| Codex providers | OK / WARN({id}:{코드}, …) / N/A |`, 비차단 (실행 시 해당 범위 latch → Claude 폴백 예정). **키·URL 값은 절대 출력하지 않는다.**
- **`none`**: 이 표를 적용하지 않는다 — Codex 호출·MCP 확인·`SKIPPED:CODEX_*` 기록 없음. 패널이 정상 경로다 (진단 없음).

## 8. 러너·리프 포인터

- `max`에서 스킬 러너 프롬프트에 1줄 추가: "codexMode: max · 위임 계약: `{PLUGIN_ROOT}/skills/start-workflow/references/codex-mode.md` (러너 내부 수정 리프 = `write` 슬롯/workspace-write, 러너 내부 읽기 전용 판정 리프 = `judge` 슬롯/read-only — 슬롯 값은 `{STATE_FILE}` `## Flags` `CODEX_MODELS`)". 러너는 자기 도구 목록에 MCP가 없으면 결과에 `mcp_missing`을 보고하고 Claude로 수행한다.
- 리프 스킬은 고정 문단을 복제하지 않고 위 포인터 1줄만 둔다 (대상은 플러그인 매핑의 "러너 대상").
<!-- codex-mode:common-end -->

## 플러그인 매핑 (common — 풀스택)

풀스택은 다른 플러그인의 파일 경로를 참조하지 않으므로 역할 파일은 **이 플러그인 내부 references의 해당 절**을 지시한다 (동형 규칙).

| 지점 (슬롯) | 대상 | 역할 파일 (`developer-instructions` ①) |
|------|------|------|
| Plan 검증 루프 (`review`) | Phase 4.4 — `review` 슬롯 티어링(기본값 표: Simple·Standard → xhigh, Complex·Critical → max) | — (Spec·계약·Plan 전문 전달) |
| 특화 하네스 품질 리뷰 (`review`) | 해당 없음 (풀스택은 하위 워크플로우를 중첩 실행하지 않음) | — |
| 탐색·수집 / 이해·요약 (`explore`) | 8.1 계약 복원 에이전트 ×2 (general-purpose) | `{PLUGIN_ROOT}/skills/start-workflow/references/fullstack-agent-prompts.md` "계약 격리 Read-back 프롬프트 (Phase 8.1)" 절 |
| 읽기 전용 판정 (`judge`) | 3 계약 리뷰 advisor(Batch 1·2) · 8.2 통합 검증 리뷰어 · 10 `workflow-reflection` | 3: `{PLUGIN_ROOT}/skills/start-workflow/references/contract-templates.md` "Phase 3" 절 / 8.2: `{PLUGIN_ROOT}/skills/start-workflow/references/fullstack.md` "Phase 8.2" 절 / 10: — (general-purpose 취급) |
| 쓰기 (`write`) | 6.1 BE/FE Red · 6.2 BE/FE 구현 · 7 도메인 품질 루프 수정(러너 내부 리프) | `{PLUGIN_ROOT}/skills/start-workflow/references/fullstack-agent-prompts.md` 의 "Red 에이전트 프롬프트 (Phase 6.1)" / "구현 에이전트 프롬프트 (Phase 6.2)" 해당 절 (7은 general-purpose 취급) |
| 러너 대상 (항상 Claude — `max`면 §8 포인터 1줄) | 7 각 도메인 품질 스킬(`/be-harness:*` · `/fe-harness:*` Skill tool 실행) | — |
| PR (항상 Claude) | 9 커밋/PR | — |

- 풀스택 resolve: `--codex`는 common이 소비한다. 해석 = be profile → fe profile → 질문. 명시 입력은 존재하는 writable be·fe profile **모두**에 동일 값 기록 (부재·기록 실패 대상은 ephemeral 경고 1줄). 양쪽 값 상이 + 명시 입력 없음 → be 값을 **이번 실행만** 사용 + 고지 (기록 없음). 단일 도메인 위임은 `--codex`를 그대로 통과시킨다. `--codex-models`도 common이 소비한다 — 읽기는 `codexModels` 블록 단위(be → fe → 기본값), 기록은 writable be·fe 모두, 단일 도메인 위임은 통과 (§2.1 풀스택).
- 오버라이드 경로: `{CWD}/.claude/common/common.md` · 도메인 에이전트는 `{CWD}/.claude/{be-harness|fe-harness}/agents/{name}.md`.
