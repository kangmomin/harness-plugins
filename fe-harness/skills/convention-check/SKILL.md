---
name: convention-check
description: "프론트엔드 프로젝트 컨벤션 위반을 검사하고 보고한다. 커밋/PR 전 점검, '컨벤션 검사해줘' 요청 시 사용."
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, AskUserQuestion
user-invocable: true
---

> **Project Overrides**: 실행 전 `.claude/fe-harness/common.md`와 `.claude/fe-harness/skills/convention-check.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

실행 전에 [작업 계약과 실행 원칙](../start-workflow/references/execution-policy.md)을 읽는다.
> **Profile**: `.claude/fe-harness.local.md` 가 없으면 `.hyeondong-config.json` 을 profile로 사용한다 (레거시 호환, 읽기 전용). 탐색 순서·필드 매핑: 플러그인 루트 `PROFILE.md`.


## Prerequisites

### 설정 파일
- **`.claude/fe-harness.local.md`** (프로젝트 루트): YAML frontmatter의 `projectConventions` 배열에서 적용할 컨벤션 목록을 참조한다.
- 이 파일이 없으면 기본값 (`default-conventions`)으로 동작한다.

### `--init` (컨벤션 선택)

`$ARGUMENTS`가 `--init`이면 아래 절차를 실행하고 종료한다:

1. **사용 가능한 컨벤션 목록 제시**: 플러그인 내 컨벤션 스킬과 프로젝트의 CLAUDE.md를 탐색하여 목록을 구성한다.

   > "어떤 컨벤션을 적용할까요? (복수 선택 가능, 쉼표 구분)"
   >
   > **플러그인 내장:**
   > 1. `default-conventions` — React/Next.js/TypeScript 가이드라인
   >
   > **프로젝트:**
   > 2. `CLAUDE.md` — 프로젝트 아키텍처 컨벤션
   >
   > 예: `1,2` (전체) 또는 `1` (기본만)

2. **유저 선택 수집**: `AskUserQuestion`으로 선택을 받는다.

3. **설정 파일 업데이트**: config 스킬(`skills/config/SKILL.md`)의 배치 수정 절차로 `.claude/fe-harness.local.md`의 `projectConventions` 키만 갱신한다 (typed JSON preview → 같은 입력과 `sha256_before`로 apply). 레거시 `.hyeondong-config.json`만 있으면 갱신하지 않고 PROFILE.md "쓰기 규칙"의 안내를 출력한다. 쓰기 대상 profile이 없을 때의 처리는 config 스킬을 따른다.
   ```yaml
   projectConventions: ["default-conventions", "CLAUDE.md"]
   ```

4. **결과 보고**: apply 결과가 `DONE`일 때만 아래 완료 문구를 출력하고, 갱신을 건너뛰었으면 사유와 안내를 출력한다.
   > "컨벤션 설정 완료. 적용 컨벤션: [선택 목록]"

### `--doctor` (상태 진단)

`$ARGUMENTS`가 `--doctor`이면 아래 항목을 점검하고 결과를 보고한 뒤 종료한다:

```markdown
## Convention Check — Doctor

| 항목 | 상태 | 비고 |
|------|------|------|
| .claude/fe-harness.local.md | OK / MISSING | projectConventions 배열 확인 |
| default-conventions 스킬 | OK / MISSING | 플러그인 스킬 확인 |
| CLAUDE.md | OK / MISSING | 프로젝트 루트 확인 |
| 적용 컨벤션 목록 | [목록] | 현재 설정 표시 |
```

### `--lint-only` (결정적 검사만)

`$ARGUMENTS`에 `--lint-only`가 있으면 아래만 실행하고 종료한다. LLM 검사를 하지 않고 파일을 고치지 않는다. `start-workflow` 품질 루프의 convention 단계가 이 절의 명령과 표를 쓴다.

- 인자: `--lint-only [--scope {scope.json 절대 경로} --start-sha {SHA}]`. `--scope`가 있으면 범위를 다시 수집하지 않는다 (호출자의 소유 파일 목록을 잃지 않는다). 없으면 아래 "공통 변경 범위"로 수집하고 그 `start_sha`를 쓴다.
- 명령 3개를 빌드·테스트·lint와 다른 Bash 호출 1개로 실행한다 (Bash 도구 timeout 360000ms).

```bash
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/convention_facts.py" --scope "{SCOPE_JSON}" --checks new-dependency,component-path,hooks-coverage --component-pattern "{componentPattern}"; echo "facts_exit=$?"
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/check_new_comments.py" --scope "{SCOPE_JSON}" --json; echo "comments_exit=$?"
HARNESS_START_SHA="{START_SHA}" python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key conventionLintCommand --timeout 300; echo "lint_exit=$?"
```

| 명령 | 위반 판정 | 실행 실패 |
|------|----------|----------|
| `convention_facts.py` | exit 0이고 `findings`가 1건 이상 (위반이 있어도 exit는 0이다) | exit 2 → `BLOCKED:CONVENTION_FACTS`를 진단에 적고 계속한다. 위반 0건으로 바꾸지 않는다 |
| `check_new_comments.py` | exit 1 | exit 2 → `BLOCKED:COMMENT_CHECK`를 진단에 적고 계속한다 |
| `profile.py run` | 마지막 줄 JSON `status: FAIL` | `SKIPPED`(명령 없음) = `SKIPPED:PROFILE_EMPTY`. `TIMEOUT` · exit 2 · 128+ · JSON 없음 = 원문을 보고한다 |
| Bash 호출이 끝나지 못함 | — | "판정 불가(사유)"로 보고한다 |

| finding | 처분 |
|---------|------|
| `[COMMENT_STYLE]`, `conventionLintCommand` FAIL (로그에 변경 범위 파일이 있을 때) | 수정 대상 — 변경 범위 파일만 |
| `[NEW_DEPENDENCY]`, `[COMPONENT_PATH]`, `unchecked_manifests`, `skipped_checks`, `lint_coverage.react_hooks: false` ("react-hooks lint 미적용" 1줄) | 보고만 |
| `conventionLintCommand` FAIL인데 로그에 변경 범위 파일이 없음 | `pre_existing` — 수정 대상이 아니다 |

`conventionLintCommand`는 profile 키다. 프로젝트 profile에 없으면 사용자 전역 profile의 값을 쓴다 (플러그인 루트 `PROFILE.md` "읽기 우선순위"). `run` JSON의 `diagnostics`를 보고에 옮긴다.

```markdown
## Convention Lint 결과

| # | 파일:라인 | 태그 | 내용 | 처분 |
|---|----------|------|------|------|

수정 대상: N건 / 보고만: M건 / pre_existing: K건 / 실행 실패: [BLOCKED:{사유} | 판정 불가 | 없음] / 진단: [diagnostics | 없음]
```

---

## 공통 변경 범위

`../start-workflow/references/scope-contract.md`를 먼저 읽고 workflow_scope.py의 START_SHA→현재 tree+index 및 소유 untracked 결과를 사용한다. 아래 변경 파일/추가 라인 분석의 입력은 이 `paths`·`patch`·`index_patch`다. dirty 여부로 HEAD 기준을 선택하거나 일반 git diff로 재계산하지 않는다. 범위 오류는 BLOCKED이고, 파일이 없다고 전체 프로젝트로 자동 확대하지 않는다. 명시 custom 검증 명령은 원래 범위를 유지하되 그 명령의 출처를 보고한다.

## Execution

### 설정 파일 로드

1. 프로젝트 루트에서 `.claude/fe-harness.local.md`을 읽는다.
2. `projectConventions` 배열이 없으면 기본값으로 진행: `default-conventions`

### 결정적 사전 검사 (LLM 검사보다 먼저)

기계적으로 판정되는 항목은 스크립트가 판정한다. LLM은 같은 항목을 다시 검사하지 않는다.

```bash
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/convention_facts.py" \
  --scope "{SCOPE_JSON}" --checks new-dependency,component-path,hooks-coverage,import-alias,commit-prefix,hooks-disable,fe-rules \
  --component-pattern "{componentPattern}" --commit-prefix "{prefix1}" --commit-prefix "{prefix2}"
```

- `{SCOPE_JSON}`은 공통 변경 범위의 scope JSON 파일 경로다. stdout으로만 받았다면 `--scope -`로 stdin에 전달한다. 범위를 다시 계산하지 않는다. `{componentPattern}`이 profile에 없으면 빈 값으로 전달한다 (`skipped_checks`에 기록됨).
- `--commit-prefix`는 profile `commitPrefixes`의 원소마다 1번 넘긴다. 없으면 `skipped_checks`에 남는다.
- `fe-rules`는 적용 컨벤션에 `default-conventions`가 있을 때만 넘긴다.
- exit 0: `findings`를 그대로 보고서에 채택한다 (태그·심각도·경로 유지). `unchecked_manifests`만 아래 LLM 절차로 확인한다. `lint_coverage.react_hooks`는 아래 hooks 검사의 건너뜀 여부를 정한다.
  - `[IMPORT_ALIAS]`: 새 외부 import의 alias가 START 시점의 같은 import와 다르다 (기존 이름이 1종류일 때만, 한 줄 import만).
  - `[COMMIT_PREFIX]`: START..HEAD의 first-parent 커밋 제목이 `{Prefix}: 설명` 형식이 아니다. merge·`Revert "`·`fixup!`·`squash!`는 제외한다.
  - `[HOOKS_DISABLE]`: `react-hooks/exhaustive-deps` 비활성화에 `-- 사유`도 윗줄 `Why:` 주석도 없다.
  - `fe-rules` (default-conventions): `[TS_ANY]` 5.1, `[TS_ENUM]` 5.3, `[PROPS_TYPE]`·`[PROPS_NAME]`·`[BOOL_PROP]` 1.2, `[DEFAULT_EXPORT]`·`[ARROW_COMPONENT]` 1.3, `[MULTI_COMPONENT]` 1.1, `[LODASH_IMPORT]` 6.2, `[NEXT_IMAGE]` 6.3. 컴포넌트 규칙은 `react`를 선언한 패키지의 `.tsx/.jsx`만 보고 `app/`·`pages/`는 제외한다. 테스트·stories·생성 파일은 모든 규칙에서 제외한다.
  - 프로젝트 컨벤션(`CLAUDE.md`, 오버라이드)이 명시적으로 허용한 규칙의 finding은 "프로젝트 컨벤션으로 제외"로 옮겨 보고한다.
- exit 2 (`BLOCKED:CONVENTION_FACTS`): 아래 LLM 절차 전체로 폴백하고, 보고서에 폴백 사유 1줄을 남긴다. 실패를 위반 0건으로 바꾸지 않는다.

주석 스타일도 스크립트가 판정한다. 새로 추가한 줄만 보고 테스트·생성 파일은 제외한다.

```bash
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/convention-check/assets/check_new_comments.py" \
  --scope "{SCOPE_JSON}" --json
```

- exit 0·1: `findings`(`[COMMENT_STYLE]` — 연속 3줄 이상인 새 주석 블록, 주석 안의 Spec 추적 ID, `Why:`·`[Assumption]`·`shortcut:`으로 시작하지 않는 새 주석 — 도구 지시문은 예외)를 그대로 채택한다. 블록 상한은 `COMMENT_MAX_BLOCK_LINES`(기본 2)다.
- exit 2 (`BLOCKED:COMMENT_CHECK`): 같은 세 규칙을 LLM이 새 주석에만 적용하고 폴백 사유 1줄을 남긴다.
- 주석이 코드를 되풀이하는지는 판정하지 않는다. 접두사가 그 판정을 대신한다.

### Lint 실행

lint와 타입 검사를 실행한다. 각 명령을 별도 Bash 호출로 실행한다 (Bash 도구 timeout 360000ms). `{START_SHA}`는 공통 변경 범위의 `start_sha`다.

```bash
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key lintCommand --timeout 300; echo "lint_exit=$?"
HARNESS_START_SHA="{START_SHA}" python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key conventionLintCommand --timeout 300; echo "convention_lint_exit=$?"
python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key typeCheckCommand --timeout 300; echo "typecheck_exit=$?"
```

- 판정과 처분은 `--lint-only`의 `profile.py run` 행과 처분 표를 따른다. `lintCommand`·`typeCheckCommand`에도 같은 표를 쓴다.
- FAIL 로그의 위반은 아래 "Lint" 표에 보고한다 (`파일:라인`은 로그에서 옮긴다). `--fix`를 쓰지 않는다.

### 컨벤션 검사

설정된 각 컨벤션에 대해 위배 사항을 검사하고 보고한다:

- **`default-conventions`** (플러그인 내장): 해당 스킬의 내용을 기준으로 코드를 검사한다. 사전 검사 `fe-rules`가 판정한 규칙(1.1·1.2 Props 타입·이름·boolean 접두사·1.3·5.1·5.3·6.2 lodash·6.3 `<img>`)은 스크립트가 보지 않는 형태만 본다: 여러 줄 선언, `memo`·`forwardRef` 래퍼, 한 줄 interface, lodash 외 대형 라이브러리.
- **그 외 항목** (프로젝트 파일 경로, 예: `CLAUDE.md`): 해당 파일의 내용을 기준으로 코드를 검사한다.

#### 이전 세션 변경 사항 검증

현재 세션의 변경뿐 아니라, `git blame`으로 **이전 세션에서 변경된 코드**도 컨벤션 준수 여부를 검증한다:

1. 공통 범위의 `patch`·`index_patch`에서 변경된 파일 목록을 추출한다.
2. 각 파일의 `git blame`을 확인하여 최근 변경된 라인을 식별한다.
3. 이전 세션의 변경(현재 커밋 범위 밖)이라도 컨벤션 위반이 있으면 `[PREV_SESSION]` 태그로 보고한다.
4. 단, 이전 세션 위반은 자동 수정하지 않고 보고만 한다 (유저 판단에 위임).
5. 사전 검사는 새 줄만 본다. 사전 검사로 옮긴 규칙도 이전 세션 코드에는 LLM이 적용한다.

#### `[Assumption]` 태그 누락 검사

Spec(Technical Spec 또는 유저 지시)에 명시되지 않은 동작 변경이 코드에 존재하는지 검사한다:

1. 공통 범위의 `patch`·`index_patch`에서 새로 추가/변경된 비즈니스 로직을 추출한다.
2. 해당 변경이 Spec의 요구사항에 직접 대응하는지 확인한다.
3. 대응하지 않는 변경(e.g. 추가 필터, 정렬 변경, 상태 체크 추가 등)에 `[Assumption]` 주석 또는 커밋 메시지 태그가 없으면 위반으로 보고한다.
4. **예외**: 해당 변경이 PR 본문 또는 워크플로우 보고서의 "확정된 결정" 섹션에 기록되어 있으면 통과다 — Assumption Gate(`/common:commit-push` Step 3)에서 사용자 확인을 거쳐 태그가 제거된 정상 상태다.

#### 외부 패키지 Import 규칙

**프로젝트 최초 도입** 판정은 사전 검사가 한다: `package.json`(`node_modules` 제외)에 새로 추가된 의존이 `[NEW_DEPENDENCY]`다 (의도적 도입인지 확인 필요). LLM은 아래만 확인한다:

1. `unchecked_manifests`(스크립트가 파싱하지 않는 매니페스트·파싱 실패)의 새 의존 → `[NEW_DEPENDENCY]`.
2. 기존 import 방식(alias 등)과의 일치는 사전 검사(`[IMPORT_ALIAS]`)가 판정한다. LLM은 여러 줄 import만 확인한다. `react`, `next`, 프로젝트 내부 경로(`@/`, `~/`, `../`)는 제외한다.

#### useMemo/useCallback 의존성 배열 검사

**건너뜀 조건**: 사전 검사의 `lint_coverage.react_hooks`가 `true`면 이 검사 전체를 건너뛰고 "HOOKS_DEPS: lint(eslint-plugin-react-hooks) 담당 — 건너뜀" 1줄만 보고한다. 같은 규칙을 lint(위 "Lint 실행"·품질 루프 7.6·`/fe-harness:lint-check`)가 결정적으로 검사하기 때문이다. `false`·`null`(사전 검사 폴백)이면 아래 LLM 검사를 그대로 수행한다.

변경된 파일에서 `useMemo`, `useCallback`, `useEffect`의 의존성 배열을 자동 검사한다:

1. 공통 범위의 `patch`·`index_patch`에서 `useMemo(`, `useCallback(`, `useEffect(`가 포함된 변경 라인을 추출한다.
2. 각 훅의 콜백 내에서 참조하는 외부 변수(state, props, 함수)를 파악한다.
3. 의존성 배열(`[]`)에 해당 변수가 포함되어 있는지 검증한다.

| 위반 유형 | 심각도 | 설명 |
|----------|--------|------|
| 빈 배열 `[]` + 외부 state 참조 | **ERROR** | stale closure 발생. 의존성 추가 필수 |
| 의존성 누락 (참조하지만 배열에 없음) | **ERROR** | 값이 업데이트되지 않음 |
| 불필요한 의존성 (배열에 있지만 참조 안 함) | **WARN** | 불필요한 리렌더링 유발 가능 |
| 객체/배열 리터럴이 의존성에 포함 | **WARN** | 매 렌더링 새 참조 → 무한 루프 위험 |
| `eslint-disable-next-line react-hooks/exhaustive-deps` | **WARN** | 사전 검사 `[HOOKS_DISABLE]`가 판정한다 (LLM은 다시 보지 않는다) |

위반 시 `[HOOKS_DEPS]` 태그로 보고:
> "`UserList.tsx:25` — `useCallback` 의존성 배열에 `searchTerm`이 누락되어 있습니다. stale closure 위험."

#### 컴포넌트 구조 검사

`.claude/fe-harness.local.md`의 `componentPattern`에 따른 **디렉터리 위치**는 사전 검사가 판정한다 (`[COMPONENT_PATH]` WARN — 새로 추가된 PascalCase `.tsx/.jsx/.vue` 파일 대상, test·stories·`app/`·`pages/` 제외). 이 WARN은 보고만 하고 파일을 옮기지 않는다 (자동 이동은 import 경로를 깨뜨릴 수 있다).

LLM은 아래만 확인한다:

- **atomic**: 위치가 맞는 컴포넌트의 atoms/molecules/organisms 분류가 내용에 비해 적절한지
- 사전 검사가 폴백(exit 2)한 경우: `componentPattern` 기준 위치를 직접 확인 (`componentPattern` 미설정이면 위치 검사 자체를 건너뛴다 — `skipped_checks`와 같은 처리)

---

## 출력 형식

```markdown
## Convention Check 결과

### 컨벤션 위반
| # | 컨벤션 | 파일 | 위반 내용 | 심각도 |
|---|--------|------|----------|--------|
| 1 | default-conventions | src/... | [내용] | ERROR / WARN |

### [Assumption] 태그 누락
| # | 파일 | 변경 내용 | 태그 필요 여부 |
|---|------|----------|-------------|

### 외부 패키지
| # | 패키지 | 파일 | 상태 |
|---|--------|------|------|
| 1 | lodash | src/... | [NEW_DEPENDENCY] / [IMPORT_ALIAS] |

### Lint
| # | 명령 | 파일:라인 | 내용 | 처분 |
|---|------|----------|------|------|
- **상태**: lintCommand [PASS / FAIL / SKIPPED:PROFILE_EMPTY / 원문] / conventionLintCommand [같은 값]

### 종합
- **위반 사항**: N개 (ERROR: A, WARN: B) — 사전 검사 태그(`[COMMIT_PREFIX]`·`[HOOKS_DISABLE]`·`fe-rules`)는 "컨벤션 위반" 표의 컨벤션 열에 태그로 적는다
- **프로젝트 컨벤션으로 제외**: N개 (태그·파일:라인)
- **상태**: CLEAN / VIOLATIONS FOUND
```
