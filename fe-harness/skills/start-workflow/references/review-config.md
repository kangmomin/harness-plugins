> 이 문서는 `start-workflow` 오케스트레이터가 **Pre-flight의 `codexMode`·`codexModels` resolve 직후 1회** Read한다 (재개 포함). 단독 실행 금지.
> be/fe/common 사본은 byte-identical이다 (`scripts/check_contracts.py`). `{PLUGIN_ROOT}`·`{CWD}`·`{STATE_FILE}`·`{RUN_DIR}`는 호출한 SKILL.md 정의를 따른다.

# 공통 설정 (`.claude/harness.config.json`) · 리뷰 엔진 · 단계 토글

be/fe/common이 함께 읽는 프로젝트 설정 1개. 편집은 `harness-settings` mod(`/harness-settings`) 또는 직접 수정. 하네스 profile(`.claude/{harness}.local.md`)은 그대로 유지되며, 이 파일은 아래 키만 다룬다. 모든 키는 선택이고 없는 키는 기존 동작이다.

```json
{
  "version": 1,
  "review": {
    "enabled": true,
    "engine": "codex",
    "points": { "plan": true, "quality": true },
    "gemini": { "model": "" }
  },
  "steps": { "ocr": true, "e2e": true, "simplifyLoop": true, "reflect": false }
}
```

- `review.engine` = `codex | gemini | claude`. 생략 → `codexMode`가 `none`이면 `claude`, 그 외 `codex`. `codex` 모델은 profile `codexModels.review` 그대로 (codex-mode.md §2.1).
- `review.enabled: false` 또는 `review.points.{plan|quality}: false`이면 실행 호스트가 자체 검토한다. Claude Code는 Claude 패널(codex-mode.md §6)을 사용한다.
- Codex에서 직접 실행하면 `--host codex`를 사용한다. 기본 검토는 Codex이고 Claude에서 위임할 때 쓰는 codexMode는 none으로 처리한다. `review.engine`을 명시한 경우에만 다른 엔진을 요청한다. 호스트 매핑은 실행 중에만 적용하며 공유 프로필에 쓰지 않는다.
- `review.gemini.model` = `^(?:[A-Za-z0-9][A-Za-z0-9._:/-]*)?$` (첫 글자 영숫자 — `-`로 시작하면 CLI 플래그로 읽힘). 빈 값 = gemini CLI 기본 모델 (`--model` 미전달).
- 이 파일은 **리뷰 지점 실행 주체만** 정한다. `codexMode: max`의 explore·judge·write 위임은 profile 그대로.

## 1. resolve (Pre-flight 1회)

우선순위 = CLI 플래그 > `harness.config.json` > profile > 기본값.

```bash
python3 -I -B "{PLUGIN_ROOT}/skills/start-workflow/assets/harness_config.py" resolve --cwd "{CWD}" \
  --codex-mode "{CODEX}" --codex-source "{flag|profile|default}" \
  [--e2e-enabled "{profile e2eEnabled — BE만}"] [--reflect]   # --reflect = 플래그가 있을 때만
```

- `--codex-source flag` = `--codex` 플래그 또는 3지선다 질문 응답(명시 입력). profile 값이면 `profile`, 기본값이면 `default`.
- 출력 `values.codexMode`가 입력과 다르면(config `engine: codex`가 profile `none`을 `mix`로 올림) 그 값으로 `CODEX`를 확정한다 — ephemeral, profile 불변. 이때 codex-mode.md §2.1 슬롯 resolve(`CODEX_MODELS`)와 `mcp__codex__codex` 존재 확인을 **새 값으로 다시 수행**한다 (`N/A`로 남기지 않는다). 명시 `none`(플래그·질문 응답)은 config보다 우선한다(`CODEX_DISABLED_BY_FLAG`).
- 신규 실행에서 config `review.engine`이 있으면 `codexMode` 3지선다 질문의 리뷰 설명은 무의미하다 — 질문은 위임(`max`) 여부 판단용으로만 유지한다.
- `diagnostics`(`PARSE_ERROR`·`INVALID_KEY`·`UNKNOWN_KEY`)는 1회 고지하고 계속한다. `PARSE_ERROR` = 파일 전체 무시, 그 외 = 그 키만 기본값.
- 상태 파일 `## Flags`에 출력 `flags`를 그대로 기록한다: `- REVIEW: plan={engine},quality={engine}` · `- STEPS: ocr=on|off,e2e=on|off,simplify=on|off,reflect=on|off` · (gemini 사용 시) `- GEMINI_MODEL: {model | -}`. 상태 파일 생성 전에는 세션 변수로 보유한다. 불변.
- **재개**: `## Flags` 값이 기준이다 — 파일을 다시 읽지 않는다. 구 상태 파일(`REVIEW` 없음) → `REVIEW`는 `CODEX`가 `none`이면 `claude`, 그 외 `codex`로, `STEPS`는 전부 `on`(reflect = 기존 `$REFLECT`)으로 보완 기록 + 고지.
- Workflow Report §1에 `리뷰: {REVIEW} · 단계: {STEPS}` 1줄을 적는다.

## 2. 리뷰 지점 dispatch

`REVIEW`의 `plan` = Plan 검증 루프, `quality` = 특화 하네스 품질 리뷰 (지점 매핑은 codex-mode.md 하단 "플러그인 매핑").

| 값 | 실행 주체 |
|----|----------|
| `codex` | codex-mode.md §3 `review` 슬롯 (실패 정책 §7) |
| `gemini` | 아래 §3 (실패 정책 §4) |
| `claude` | codex-mode.md §6 패널 — 정규 경로, 진단·`SKIPPED:*` 없음 |

입력·verdict 형식·판정 이후 처리(CONCERN/REJECT·상한·티어)는 엔진과 무관하게 동일하다.

## 3. Gemini 호출 계약 (읽기 전용)

- 오케스트레이터가 codex `review` 슬롯에 보낼 프롬프트 본문과 같은 내용(Plan 루프 = Spec·Plan 전문)을 `{RUN_DIR}/gemini-{plan|quality}-{n}.md`에 쓴다 (`{RUN_DIR}` 생성 전이면 `mktemp -d`). `n` = 그 지점 호출 순번.
- 호출 (cwd = `{CWD}`, Bash timeout 600000ms):
  ```bash
  gemini --skip-trust --approval-mode plan -o json ${GEMINI_MODEL:+"--model=$GEMINI_MODEL"} \
    -p "stdin의 리뷰 요청을 따르고 요청한 형식으로만 답하세요. 파일을 수정하지 마세요." \
    < "{PROMPT_FILE}" > "{PROMPT_FILE%.md}.json" 2> "{PROMPT_FILE%.md}.err"
  ```
  - `GEMINI_MODEL` = `## Flags` 값 (`-`면 빈 값). `--approval-mode plan` = 읽기 전용. 신뢰되지 않은 폴더는 plan 모드가 `default`로 바뀌므로 `--skip-trust`를 함께 준다. `--yolo`·`auto_edit` 금지.
- 결과 = JSON의 `response` 문자열. 그 본문을 codex 결과와 같은 형식 검증에 넣는다 (verdict 누락·범위 밖 = `invalid_result`).

## 4. Gemini 실패 정책

| 사유 | 감지 | 조치 |
|------|------|------|
| `gemini_missing` | Pre-flight·각 dispatch 직전 `command -v gemini` 실패 | latch → 이후 gemini 지점 전부 §6 패널. `SKIPPED:GEMINI_UNAVAILABLE` |
| `auth_failed` | exit≠0 + stderr에 401·403·"authentication"·"login"·"API key" | latch → 패널. `SKIPPED:GEMINI_UNAVAILABLE` |
| `quota_exhausted` | exit≠0 + 429·"RESOURCE_EXHAUSTED"·"quota"·"rate limit" | latch → 패널. `SKIPPED:GEMINI_QUOTA_BLOCKED` |
| `model_unavailable` | exit≠0 + 모델명을 지칭하는 "not found"·"unknown model"·"not supported" | latch → 패널. `SKIPPED:GEMINI_UNAVAILABLE` |
| `tool_error` / `no_result` / `invalid_result` | 그 외 exit≠0·timeout / 빈 출력·`response` 없음 / 형식 검증 실패 | latch 없음. 1회 재시도 → 패널. 진단 `gemini_fallback({단계}:{사유})`만 |

- 판정 순서 = 표의 위에서 아래. 상태 코드 없는 단순 키워드로 latch하지 않는다.
- latch 기록: `## Codex Runtime`에 별도 줄 `- gemini: active | fallback({사유})` (codex `상태` 줄과 섞지 않는다 — codex dispatch 판정에 영향 없음). 상태 파일 생성 전에는 세션 변수.
- `CODEX-UNAVAILABLE`은 여전히 §6 패널 실패만 뜻한다. 리뷰 상한·`BLOCKED:*` 규칙은 불변.
- doctor: `REVIEW`에 gemini가 있을 수 있으면(`review.engine: gemini`) `gemini` 실행 파일 존재만 확인한다 (호출·인증 확인 없음, 비차단 WARN).

## 5. 단계 토글 (`STEPS`)

`off` = 그 단계를 실행하지 않고 Phase Results에 `SKIPPED:CONFIG`를 기록한다. 단 `reflect`는 출처(`sources.steps.reflect`)가 `config`일 때만 `SKIPPED:CONFIG`, 기본값 off면 기존 `SKIPPED:REFLECT_NOT_REQUESTED`. 티어 규칙이 이미 생략하는 단계는 티어 사유를 기록한다. `on` = 기존 규칙 그대로 (강제 실행이 아님).

| 토글 | 생략 대상 |
|------|----------|
| `ocr` | OCR 보조 입력 수집 (`ocr-review.md`) — 리뷰는 기존 입력으로 계속 |
| `e2e` | BE `/be-harness:e2e-test-loop` · FE `test-loop`의 E2E (`--unit-only`로 실행) · minmos E2E 메인 플로우 수집 · 풀스택 E2E 단계 |
| `simplify` | simplify 스캔 — 루프 뒤 1회, 보고 전용 (BE 8.2, FE 7.2, 풀스택 Phase 7 루프 뒤) |
| `reflect` | `--reflect` 플래그가 없을 때의 성찰 기본값 (`on` = 성찰 수행) |

## 6. 단일 도메인 Build 테스트 계획

BE와 FE는 유효 티어 확정 후 baseline 수집 전에 아래 명령을 실행한다. `{DOMAIN}`은 `be` 또는 `fe`다. `{STEPS}`는 이번 실행에서 확정한 문자열이다. profile의 runner fallback도 반영한다.

```bash
set -o pipefail
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" resolve --domain "{DOMAIN}" --cwd "{CWD}" | \
  python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/harness_config.py" test-plan \
    --domain "{DOMAIN}" --tier "{TIER}" --steps "{STEPS}"
```

- 성공하면 출력 JSON을 상태 파일의 `## Test Plan`에 티어별로 보존한다. 승격 때는 같은 STEPS로 다시 계산하고, 재개 시에는 저장한 계획을 사용한다. 구 실행에 계획이 없으면 저장한 설정으로 복원한다. 오류나 설정 불일치는 `BLOCKED:TEST_PLAN`으로 보고한다. 실행 이력으로 필수 검사를 줄이지 않는다.
- 다른 호스트가 읽을 수 있게 계획은 언어가 `json`인 코드 블록으로 보존한다. 한 티어의 최종 계획은 하나만 두고 이전 티어의 계획도 유지한다. 풀스택은 `be`, `fe` 각각의 계획을 키로 묶고 해당 도메인의 검증을 별도로 확인한다.
- `e2e_skip`에 사유가 있으면 E2E baseline, 중간 실행, 환경 리셋, 락, 재검증을 모두 생략하고 해당 사유를 기록한다. quick의 티어 생략이 설정 생략보다 우선한다. `null`이면 기존 단계별 실행 조건을 적용한다.
- `loop_args`는 BE e2e-test-loop 또는 FE test-loop의 전체 티어 인자 배열이다. BE에서 빈 배열이면 호출하지 않는다. FE는 E2E 생략 시에도 단위 테스트를 실행한다.
- `suites`는 test-summary에, `required_tests`는 반영 전 check-current --gate-tests에 각각 `--require`로 전달할 테스트 종류다. `required`는 scope, 설정된 정적 검사와 티어별 Read-back까지 포함한 목록이다. 인계 시 이 목록을 보존하고 run-lifecycle의 gate로 확인한다.
