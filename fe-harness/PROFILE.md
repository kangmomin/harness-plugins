# fe-harness Project Profile

모든 fe-harness 스킬은 프로젝트 루트의 **`.claude/fe-harness.local.md`** 를 읽어 프레임워크/러너/빌드 명령 등을 결정한다.
파일이 없으면 `/fe-harness:init` 을 실행해 대화형으로 생성한다.

> profile 은 **값(settings)** 을 담는다. 스킬/에이전트 **동작**을 프로젝트별로 조정하려면 별도의 **Project Overrides** 레이어를 쓴다 → `OVERRIDES.md` 참조.

> **공통 설정 파일** `.claude/harness.config.json` (be/fe/common 공용): 타 모델 리뷰 on/off·리뷰 지점·리뷰 엔진(`codex`·`gemini`·`claude`)·단계 토글(OCR·E2E·simplify·reflect)을 담는다. 우선순위 = CLI 플래그 > 공통 설정 > 이 profile > 기본값. 편집은 `harness-settings` mod의 `/harness-settings` 또는 직접 수정. 계약: `skills/start-workflow/references/review-config.md`.

## 파일 위치

```
<repo-root>/.claude/fe-harness.local.md
```

## 포맷

YAML frontmatter + 선택적 마크다운 본문.

```markdown
---
preset: node
language: ko          # ko | en
codexMode: mix        # none | mix | max — start-workflow의 Codex 사용 모드 (none: Codex 미사용·Claude 패널 리뷰 / mix: Plan 리뷰만 Codex / max: 탐색·판정·구현 서브에이전트까지 Codex 위임). `--codex` 또는 첫 실행 질문으로 저장
# codexModels:         # 선택 — Codex 위임 모델 슬롯(review | explore | judge | write). 생략 슬롯 = OpenAI 기본값(codex-mode.md 기본값 표). `--codex-models` 또는 init으로 저장
#   review: { provider: zai, model: glm-5.3, effort: high }     # provider = openai | ~/.codex/config.toml [model_providers.<id>]의 id — 아래 "Codex provider 설정"
#   write:  { provider: openrouter, model: moonshotai/kimi-k2.7 }

# 프레임워크/러너 선택
framework: nextjs             # nextjs | vite | nuxt | cra | 기타
uiLibrary: tailwind           # tailwind | styled-components | shadcn | mui | antd | css-modules
stateManagement: tanstack-query   # tanstack-query | redux-toolkit | swr | zustand | jotai
testRunner: vitest            # vitest | jest
e2eRunner: playwright         # playwright | cypress | none
reportDir: ""                 # Workflow Report(md) 등 리포트 저장 디렉토리. 값을 쓰면 리포트는 그 경로, RUN 상태는 시스템 temp.
                              # 비우면 harness_store.py 기본 위치: 리포트 <doc root>/<project>/, RUN 상태 <doc root>/.harness-runs/<project>/
                              # (doc root = $WORK_LOG_ROOT → ~/.harness-plugin/work-log/docs). work-log vault 하위 경로는 wiki 인덱싱 대상이 된다
packageManager: pnpm          # pnpm | yarn | npm | bun
componentPattern: feature-based   # feature-based | atomic | flat
typescript: true
storybook: false

# 빌드/검증 명령
buildCommand: "pnpm build"
testCommand:  "pnpm test"
lintCommand:  "pnpm lint"
# conventionLintCommand: ""   # 선택 — 품질 루프의 convention 단계가 내장 규칙 스크립트 뒤에 실행하는 규칙 lint. 이 키가 없으면 ~/.claude/fe-harness.local.md 의 값을 쓴다 (아래 "읽기 우선순위")
typeCheckCommand: "pnpm typecheck"
e2eCommand: "pnpm e2e"
# e2eResetCommand: "pnpm e2e:reset"   # 선택 — 매 E2E 실행 직전 멱등 "기동 보장 + 데이터 초기화"(설정 시 e2eCommand는 테스트만 실행). 실패·540초 초과 → 그 E2E 실행 BLOCKED:E2E_RESET_FAILED. 환경 종료는 프로젝트가 관리
# e2eIsolatedWorktree: false          # 선택(opt-in) — true면 start-workflow 구현 중간 E2E를 커밋된 SHA의 git worktree에서 다음 구현과 병행. 조건 불충족 시 순차. node_modules 공유 쓰기 캐시(.vite·.cache 등)의 독립성은 프로젝트가 보장

# 로컬 서버
runServerCommand: "pnpm dev"
serverUrl: "http://localhost:3000"
e2eLockDir: ""                # E2E 실행 락 디렉토리. 비우면 자동 해석
                              # (공통 기본값 /tmp/harness-e2e-locks; 같은 socket 자원의 모든 실행에서 동일 경로).
                              # 환경변수 HARNESS_E2E_LOCK_DIR 로도 지정 가능.

# 소스 레이아웃
sourceDirs: ["src/"]
testDirs:   ["src/", "tests/", "__tests__/"]

# Git
mainBranch: main
featureBranchPrefix: feat/
hotfixBranchPrefix:  hotfix/

# 커밋 컨벤션
commitPrefixes: [Add, Fix, Del, Refactor, Doc, Test, Chore, WIP]
commitCoAuthor: ""

# 프로젝트 컨벤션
projectConventions: ["CLAUDE.md"]
---

# Project Notes

(선택) 프로젝트별 메모.
```

## 결정적 해석·편집

모든 소비자는 `skills/config/assets/profile.py resolve --domain fe --cwd "{CWD}"`의 `values`·`sources`·`commands`를 사용한다(Python 3.9+, POSIX). 설정을 다시 읽을 때마다 별도 prose 파서를 만들지 않는다. 잘못된 우선 profile은 오류이며 fallback하지 않는다. `commands`는 명시 값과 실행 fallback의 출처를 구분한다. 아직 실행하지 않은 명령은 PASS가 아니다.

기존 profile의 키 수정은 config helper의 typed JSON preview → 같은 입력과 `sha256_before`를 사용한 atomic apply 경로를 따른다. 전체 파일 생성은 init만 담당한다. helper의 지원 YAML 범위와 보존 계약: `skills/config/SKILL.md`. 기존 코드·본문·주석을 재직렬화하지 않는다.

## 읽기 우선순위

1. `.claude/fe-harness.local.md` 의 YAML 값
2. `.hyeondong-config.json` (레거시 호환 — 아래 참조)
3. `package.json` 의 `scripts` 자동 감지 (예: `scripts.build` 있으면 `pnpm build`)
4. lock 파일로 패키지 매니저 추정 (`pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn 등)
5. 사용자에게 `/fe-harness:init` 실행 안내

`conventionLintCommand` 만 예외다. 프로젝트 profile 에 이 키가 없으면 사용자 전역 파일 `~/.claude/fe-harness.local.md` 의 값을 쓴다 (출처 `global`). 프로젝트에 키가 있으면 빈 값이어도 프로젝트 값을 쓴다. 전역 파일의 다른 키는 쓰지 않는다 (`GLOBAL_IGNORED_KEYS` 진단). 전역 파일을 읽지 못하면 `INVALID_GLOBAL_PROFILE` 진단을 내고 값 없이 계속한다. 전역 파일은 사용자가 직접 만든다 (`init`·`config` 는 쓰지 않는다).

```yaml
# 전역 파일의 프론트매터 안에 이 키 1개만 둔다
conventionLintCommand: "eslint --config ~/.config/team/eslint.config.js ."
```

`start-workflow` 는 이 명령을 실행할 때 변경 시작 커밋을 `HARNESS_START_SHA` 환경 변수로 준다. 단독 실행에서는 이 변수가 없을 수 있다.

## 레거시 profile 호환 (`.hyeondong-config.json`)

`.hyeondong-config.json` 은 `hyeondongs-harness` 오버레이의 `/hyeondongs-harness:init` 이 만드는 JSON profile이다. 이 파일만 있는 프로젝트가 설정을 다시 만들지 않아도 되도록 fe-harness는 이 파일을 2순위 profile로 읽는다.

1순위(`.claude/fe-harness.local.md`)가 있으면 이 파일은 **읽지 않는다.**

### 필드 매핑

키는 대부분 동일하다. 다른 것만 아래에 정의한다.

| fe-harness.local.md | .hyeondong-config.json | 처리 |
|---------------------|------------------------|------|
| `framework` · `uiLibrary` · `stateManagement` · `testRunner` · `e2eRunner` · `packageManager` · `componentPattern` · `typescript` · `storybook` | 같은 키 | 그대로 사용 |
| `language` | (없음) | 기본값 `ko` |
| `codexMode` | (없음) | 기본값 `mix`, ephemeral — 레거시 파일에는 쓰지 않는다 (저장하려면 `/fe-harness:init`) |
| `codexModels` | (없음) | 기본값(OpenAI 슬롯), ephemeral — 레거시 파일에는 쓰지 않는다 (저장하려면 `/fe-harness:init`) |
| 빌드/검증 명령, 서버, 소스 레이아웃, Git, 커밋 컨벤션 | (없음) | 위 "읽기 우선순위" 3·4순위(자동 감지)로 채우고, 못 채우면 해당 단계 `SKIPPED` |
| `projectConventions: ["CLAUDE.md"]` | `conventions: [{name, source, path\|skill}]` | `source: "project"` 항목의 `path` 만 모아 배열로. `source: "plugin"` 항목은 무시하고 `/fe-harness:default-conventions` 를 쓴다 |

`.hyeondong-config.json` 에만 있는 키는 무시한다.

### 쓰기 규칙

- **레거시 파일에 쓰지 않는다.** `.hyeondong-config.json` 은 읽기 전용으로 취급한다.
- 설정 갱신이 필요한 스킬(`convention-check` 의 `projectConventions` 업데이트 등)은 레거시 profile을 쓰는 중이면 갱신을 건너뛰고 안내한다:
  > "`.hyeondong-config.json` 은 읽기 전용입니다. 설정을 갱신하려면 `/fe-harness:init` 으로 `.claude/fe-harness.local.md` 를 생성하세요 (기존 값이 기본값으로 채워집니다)."
- `/fe-harness:init` 은 `.hyeondong-config.json` 이 있으면 그 값을 기본값으로 제시해 마이그레이션을 돕는다. 원본은 삭제하지 않는다.

## Codex provider 설정 (`codexModels` 슬롯이 `openai` 외 provider를 쓸 때)

슬롯 = `review`(Plan 검증 리뷰) · `explore`(탐색·요약) · `judge`(읽기 전용 판정) · `write`(구현·수정). 레코드 = `{provider, model, effort?}` — 문법·기본값·병합·검증은 `skills/start-workflow/references/codex-mode.md` §1·§2.1.
provider 정의(URL·키)는 **이 profile이 아니라** Codex `~/.codex/config.toml`(`$CODEX_HOME` 우선)에 둔다. 키·URL·헤더를 profile에 적지 않는다.

```toml
[model_providers.<id>]          # <id> = profile의 provider 값과 대소문자까지 동일
name = "…"
base_url = "https://…"          # OpenAI Responses API 호환 엔드포인트
env_key = "<ENV_VAR>"           # 키는 환경변수로만 (experimental_bearer_token 비권장)
wire_api = "responses"          # Codex는 responses만 지원
```

- 모델 메타데이터(컨텍스트 창·reasoning summary)는 Codex `model_catalog_json` 또는 root 키(`model_context_window`·`model_supports_reasoning_summaries`)로 설정한다. "Model metadata for X not found" 경고는 정상 동작이다. 프로젝트 `.codex/config.toml`에는 provider auth를 둘 수 없다.
- 예시 (비규범 — 벤더 문서 우선, 2026-08 확인): Z.ai GLM = `base_url = "https://api.z.ai/api/v1"`, 모델 `glm-5.3`/`glm-5-turbo` (Z.ai 공식 Codex 문서). Kimi = Moonshot API 직결은 Responses 미제공 → Moonshot 공식 Codex 가이드의 로컬 프록시, 또는 OpenRouter(`moonshotai/kimi-k2.7`, `env_key = "OPENROUTER_API_KEY"`).
- doctor가 provider 테이블·인증·`wire_api`를 점검한다 — WARN 코드 `NO_TABLE`·`ENV_UNSET`·`BEARER_TOKEN`·`WIRE_API`·`PROJECT_ONLY`·`INVALID_SLOT` (값은 출력하지 않음, 비차단 — 실행 시 해당 provider·슬롯만 Claude 폴백).

## 명령 실행 규칙

- 하드코딩된 명령 대신 profile의 `{buildCommand}`, `{testCommand}`, `{lintCommand}`, `{typeCheckCommand}`, `{e2eCommand}` 를 사용.
- 명령이 비어있으면 helper의 설치된 로컬 runner fallback을 적용하고, fallback도 없으면 `SKIPPED`로 표기한다.
- `lintCommand`가 있으면 환경변수·workspace·옵션을 포함한 원문 그대로 실행한다. 비어 있고 package script도 없으면 설치된 로컬 ESLint에만 fallback한다. custom 명령에 임의 파일 인자나 `--fix`를 추가하지 않는다. `typescript:false`이면 typeCheckCommand는 SKIP이다.
- E2E는 `e2eRunner: none`일 때 SKIP. `e2eCommand`가 비어있어도 runner가 playwright/cypress면 기본 명령을 실행하며, `test-loop --smoke`는 연관 spec 목록으로 범위를 제한한다. custom 명령이 있으면 전체 명령을 실행한다.
- `e2eResetCommand`가 있으면 E2E 명령을 직접 실행하는 각 경계(test-loop·e2e-test·start-workflow baseline·구현 중간 E2E)에서 락 획득 뒤 `profile.py run --domain fe --key e2eResetCommand --timeout 540`을 먼저 실행한다(Bash 도구 상한 600초 안에서 프로세스 그룹 정리까지 끝나도록). exit ≠ 0·`TIMEOUT`이면 그 E2E 실행은 테스트 없이 `BLOCKED:E2E_RESET_FAILED`(단위 결과는 유효). `run --exec-cwd DIR`은 profile을 `--cwd`에서 고르고 DIR에서 실행한다.

## profile 생성

`/fe-harness:init` 실행 → 자동 감지 + 사용자 확인 → 파일 생성.
Claude Code 에서는 `/fe-harness-profile` pane(mod)으로 주요 키(`codexMode`·`language` 등)를 바꿀 수 있다. 같은 helper 경로를 쓴다.
값 하나를 보거나 바꿀 때는 `/fe-harness:config` — `{키}` 조회, `{키}={값} …` 배치 수정 (주석·키 순서 보존, 파일 생성 없음, 레거시 `.hyeondong-config.json`은 조회만).
