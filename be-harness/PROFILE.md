# be-harness Project Profile

모든 be-harness 스킬은 프로젝트 루트의 **`.claude/be-harness.local.md`** 를 읽어 빌드/테스트/소스 경로 등을 결정한다.
이 파일이 없으면 기본값으로 동작한다 (언어 자동 탐지 후 Go/Node 프리셋 fallback).

> profile 은 **값(settings)** 을 담는다. 스킬/에이전트 **동작**을 프로젝트별로 조정하려면 별도의 **Project Overrides** 레이어를 쓴다 → `OVERRIDES.md` 참조.

> **공통 설정 파일** `.claude/harness.config.json` (be/fe/common 공용): 타 모델 리뷰 on/off·리뷰 지점·리뷰 엔진(`codex`·`gemini`·`claude`)·단계 토글(OCR·E2E·simplify·reflect)을 담는다. 우선순위 = CLI 플래그 > 공통 설정 > 이 profile > 기본값. 편집은 `harness-settings` mod의 `/harness-settings` 또는 직접 수정. 계약: `skills/start-workflow/references/review-config.md`.

## 파일 위치

```
<repo-root>/.claude/be-harness.local.md
```

## 포맷

YAML frontmatter + 선택적 마크다운 본문.

```markdown
---
preset: go            # go | node | custom
language: ko          # ko | en (유저 대화 언어)
codexMode: mix        # none | mix | max — start-workflow의 Codex 사용 모드 (none: Codex 미사용·Claude 패널 리뷰 / mix: Plan 리뷰만 Codex / max: 탐색·판정·구현 서브에이전트까지 Codex 위임). `--codex` 또는 첫 실행 질문으로 저장
# codexModels:         # 선택 — Codex 위임 모델 슬롯(review | explore | judge | write). 생략 슬롯 = OpenAI 기본값(codex-mode.md 기본값 표). `--codex-models` 또는 init으로 저장
#   review: { provider: zai, model: glm-5.3, effort: high }     # provider = openai | ~/.codex/config.toml [model_providers.<id>]의 id — 아래 "Codex provider 설정"
#   write:  { provider: openrouter, model: moonshotai/kimi-k2.7 }

# 빌드/검증 명령 (preset 기본값을 override 하고 싶을 때만 작성)
buildCommand: "go build ./..."
testCommand:  "go test ./..."
lintCommand:  "go vet ./..."
# conventionLintCommand: ""   # 선택 — 품질 루프의 convention 단계가 내장 규칙 스크립트 뒤에 실행하는 규칙 lint. 이 키가 없으면 ~/.claude/be-harness.local.md 의 값을 쓴다 (아래 "읽기 우선순위")
typeCheckCommand: ""       # 해당 없으면 빈 문자열
makeTestCommand: ""        # Makefile 기반 테스트 러너가 있으면 지정

# 서버/E2E
runServerCommand: ""       # 로컬 서버 기동 커맨드 (백그라운드 실행용). 없으면 생략.
serverUrl: "http://localhost:8080"
e2eEnabled: true           # false면 e2e-test, e2e-test-loop 스킵
apiDocsPath: ""            # OpenAPI/Swagger 스펙 파일 경로. 없으면 생략.
frontendRepo: ""           # FE 레포(owner/repo). API 외부 계약이 바뀌면 start-workflow Phase 4.5가 승인 후 이 레포에 이슈를 만든다.
                           # 비우면 이슈 초안만 보고서에 남긴다.
e2eLockDir: ""             # E2E 실행 락 디렉토리. 비우면 자동 해석
                           # (공통 기본값 /tmp/harness-e2e-locks; 같은 socket 자원의 모든 실행에서 동일 경로).
                           # 환경변수 HARNESS_E2E_LOCK_DIR 로도 지정 가능.

# 리포트 출력
reportDir: ""              # E2E 자기 점검·Workflow Report(md) 저장 디렉토리. 값을 쓰면 리포트는 그 경로, RUN 상태는 시스템 temp.
                           # 비우면 harness_store.py 기본 위치: 리포트 <doc root>/<project>/, RUN 상태 <doc root>/.harness-runs/<project>/
                           # (doc root = $WORK_LOG_ROOT → ~/.harness-plugin/work-log/docs). work-log vault 하위 경로는 wiki 인덱싱 대상이 된다

# 소스 레이아웃
sourceDirs: ["internal/", "cmd/", "pkg/"]
testDirs:   ["internal/", "pkg/"]

# Git
mainBranch: main
featureBranchPrefix: feat/
hotfixBranchPrefix:  hotfix/

# 커밋 컨벤션
commitPrefixes: [Add, Fix, Del, Refactor, Doc, Test, Chore, WIP]
commitCoAuthor: ""         # 비우면 Co-Authored-By 라인 생략

# 프로젝트 컨벤션 참조 (convention-check 및 default-conventions에서 사용)
projectConventions:
  - "CLAUDE.md"            # 프로젝트 루트 기준 경로
---

# Project Notes

(선택) 프로젝트별 메모. 모든 스킬이 참고.
```

## 프리셋 기본값

### `preset: go`

```yaml
buildCommand: "go build ./..."
testCommand:  "go test ./..."
lintCommand:  "go vet ./..."
typeCheckCommand: ""
makeTestCommand: ""
runServerCommand: ""
serverUrl: "http://localhost:8080"
sourceDirs: ["internal/", "cmd/", "pkg/"]
testDirs:   ["internal/", "pkg/"]
```

### `preset: node`

```yaml
buildCommand: "npm run build"
testCommand:  "npm test"
lintCommand:  "npm run lint"
typeCheckCommand: "npm run typecheck"
makeTestCommand: ""
runServerCommand: "npm run dev"
serverUrl: "http://localhost:3000"
sourceDirs: ["src/"]
testDirs:   ["src/", "tests/", "__tests__/"]
```

### `preset: custom`

모든 필드를 직접 지정해야 한다. 누락 시 경고.

## 결정적 해석·편집

모든 소비자는 `skills/config/assets/profile.py resolve --domain be --cwd "{CWD}"`의 `values`·`sources`·`commands`를 사용한다(Python 3.9+, POSIX). 설정을 다시 읽을 때마다 별도 prose 파서를 만들지 않는다. 잘못된 우선 profile은 오류이며 fallback하지 않는다. `commands`는 명시 값과 실행 fallback의 출처를 구분한다. 아직 실행하지 않은 명령은 PASS가 아니다.

기존 profile의 키 수정은 config helper의 typed JSON preview → 같은 입력과 `sha256_before`를 사용한 atomic apply 경로를 따른다. 전체 파일 생성은 init만 담당한다. helper의 지원 YAML 범위와 보존 계약: `skills/config/SKILL.md`. 기존 코드·본문·주석을 재직렬화하지 않는다.

## 읽기 우선순위

모든 스킬은 아래 순서로 값을 결정한다:

1. `.claude/be-harness.local.md` 의 YAML 값
2. 해당 preset의 기본값
3. 언어 자동 탐지 (`go.mod` → go, `package.json` → node)
4. 사용자에게 `init` 실행 안내

`conventionLintCommand` 만 예외다. 프로젝트 profile 에 이 키가 없으면 사용자 전역 파일 `~/.claude/be-harness.local.md` 의 값을 쓴다 (출처 `global`). 프로젝트에 키가 있으면 빈 값이어도 프로젝트 값을 쓴다. 전역 파일의 다른 키는 쓰지 않는다 (`GLOBAL_IGNORED_KEYS` 진단). 전역 파일을 읽지 못하면 `INVALID_GLOBAL_PROFILE` 진단을 내고 값 없이 계속한다. 전역 파일은 사용자가 직접 만든다 (`init`·`config` 는 쓰지 않는다).

```yaml
# 전역 파일의 프론트매터 안에 이 키 1개만 둔다
conventionLintCommand: "golangci-lint run --config ~/.config/team/golangci.yml --new-from-rev \"$HARNESS_START_SHA\""
```

`start-workflow` 는 이 명령을 실행할 때 변경 시작 커밋을 `HARNESS_START_SHA` 환경 변수로 준다. 단독 실행에서는 이 변수가 없을 수 있다.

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

- 모든 스킬/에이전트는 하드코딩된 명령 대신 **profile의 `{buildCommand}`, `{testCommand}`** 등을 사용한다.
- 실효 profile의 `commands`에도 해당 명령이 없거나 명시적으로 비어있으면 해당 단계를 `SKIPPED`로 표기하고 넘어간다 (실패로 보지 않는다).
- 예: `typeCheckCommand`가 비어있으면 타입 체크 단계를 스킵.

## profile 생성

`/be-harness:init` 을 실행하여 대화형으로 생성한다. 기존 파일의 키 변경은 파일을 다시 쓰지 않고 config helper의 preview → apply로 반영한다 (위 "결정적 해석·편집").
Claude Code 에서는 `/be-harness-profile` pane(mod)으로 주요 키(`codexMode`·`language` 등)를 바꿀 수 있다. 같은 helper 경로를 쓴다.
값 하나를 보거나 바꿀 때는 `/be-harness:config` — `{키}` 조회, `{키}={값} …` 배치 수정 (주석·키 순서 보존, 파일 생성 없음).
