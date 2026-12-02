---
name: create-verify-skill
description: "프로젝트에 실행 검증 스킬과 기능 지도를 만들고 1번 실행해 확인한다. `/common:create-verify-skill`로 직접 부를 때만 실행한다."
user-invocable: true
disable-model-invocation: true
allowed-tools: AskUserQuestion, Read, Write, Edit, Glob, Grep, Bash
argument-hint: "[앱 이름]"
---

> **Project Overrides**: 실행 전 `.claude/common/common.md`와 `.claude/common/skills/create-verify-skill.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

# Create Verify Skill — 실행 검증 스킬 생성

프로젝트 안에 **띄우기 · 점검 · 조작 · 증거 · 정리** 스킬과 사용자 관점의 기능 지도를 만든다. 그 스킬을 1번 끝까지 실행해서 확인한다.
결과는 다시 실행할 수 있는 검증 절차다. `lite-workflow`·`fix-workflow` 는 이 스킬이 있을 때만 바뀐 기능 1개를 실행해서 확인한다. `start-workflow` 에는 단계를 더하지 않는다.

사용자가 `/common:create-verify-skill`을 직접 입력할 때만 동작한다. 다른 스킬·override·규칙 파일은 Skill 도구로 이 스킬을 부를 수 없다.

**Language**: 유저와의 모든 대화는 한국어로 진행한다.

- `{ROOT}` = 프로젝트 루트의 절대 경로
- `{app}` = 앱 이름. 형식 `^[a-z0-9][a-z0-9-]{0,40}$`
- `{SKILL_DIR}` = `{ROOT}/.claude/skills/verify-{app}`
- `{CHECK}` = `python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/create-verify-skill/assets/verify_map.py" check --dir "{SKILL_DIR}"`
- `{EVID_BASE}` = `{base}/verify/{project}`. `base` 와 `project` 는 Step 1 의 `resolve` 값이다

## 고정 규칙

- 쓰기 동작은 로컬·일회용 데이터에만 한다. 기존 데이터를 고치거나 지우지 않는다.
- 포트: profile 의 `serverUrl` 포트를 기본값으로 쓰지 않는다. 다른 세션의 E2E 가 그 포트를 본다.
- 기동 전에 포트가 비었는지 확인한다. 기동 뒤에 리슨 PID 가 내 PID 인지 확인한다. 응답 200 만으로는 내 서버라는 증거가 아니다.
- 내가 시작한 프로세스만 끈다. 이름으로 프로세스를 죽이지 않는다.
- `FAIL`·`BLOCKED` 경로에서도 정리를 실행한다. 그 뒤에 내 PID 가 없는지 확인한다.
- 서버가 loopback 밖의 주소(예: `*:포트`)에 리슨하면 보고한다. 막지는 않는다.
- 나가는 연결: 기동 직후와 조작 직후에 내 프로세스의 연결 상대 주소를 본다 (예: `ss -tnp` 를 내 PID 로 거른다). loopback 밖이고 스킬의 허용 목록 밖인 주소가 있으면 내 프로세스를 끄고, 정리하고, `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다.
- 증거 폴더는 `{EVID_BASE}/{날짜-시각}/` 이다.
- `resolve` 가 실패하면 다른 위치로 바꾸지 않는다. 원문을 보고하고 `FAIL` 로 끝낸다.
- 만든 스킬에는 증거 폴더를 `${HARNESS_PLUGIN_HOME:-$HOME/.harness-plugin}/verify/{project}/…` 로 적는다. 정리는 증거를 지우지 않는다.
- 비밀값: 만든 스킬에는 경로와 변수 이름만 적는다. 증거에 토큰, Authorization 헤더, env 값을 저장하지 않는다.
- "200 + 빈 결과"는 증거가 아니다. 증거는 비어 있지 않은 관찰 결과이거나, 다른 경로로 센 기대값과의 일치다.
- 제품 코드를 고치지 않는다. 제품 버그를 찾으면 보고만 한다.
- `start-workflow`·`e2e-test` 를 자동으로 호출하지 않는다.

## Step 1: 준비

- `{ROOT}` 를 정한다. git 저장소이면 `git rev-parse --show-toplevel` 의 값이다. 아니면 현재 폴더의 절대 경로다.
- `{app}` 은 인자다. 인자가 없으면 대화형은 1회 묻는다. 비대화형은 저장소 이름을 소문자로 바꾸고, 형식 밖의 문자를 `-` 로 바꿔서 만든다.
- 증거 위치를 정한다: `python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/harness_store.py" resolve --cwd "{ROOT}"`. JSON 의 `base` 와 `project` 로 `{EVID_BASE}` 를 정한다. exit 1 이면 원문을 보고하고 `FAIL` 로 끝낸다.
- `{SKILL_DIR}/SKILL.md` 만 본다. 다른 스킬 폴더는 보지 않는다.

| 상태 | 다음 |
|------|------|
| 파일이 없음 | Step 2 |
| `검증 상태` 가 `실행 확인` | `{CHECK}` 만 실행하고 `SKIPPED:ALREADY_EXISTS` 로 끝낸다. 갱신은 `/common:maintain-verify-skill` 로 한다 |
| 그 밖 (`초안` 또는 줄 없음) | Step 3 을 다시 하고 결과를 `띄우기` 절과 대조한다. 다른 점은 `띄우기` 절에서 고친다. 그 뒤 `{CHECK}` 가 통과하면 Step 7, 통과하지 않으면 Step 2 부터 다시 쓴다 |

## Step 2: 저장소 조사

사용자에게 묻지 않고 코드에서 답한다. 조사 항목은 5개다.

| 항목 | 찾을 것 |
|------|--------|
| 표면 | 사용자가 쓰는 입구: HTTP·gRPC 엔드포인트, CLI 명령, 화면 |
| 실행 | 시작 명령, 포트, env, 시드 |
| 조작 | 기존 도구 먼저: E2E spec, curl 로 부를 수 있는 엔드포인트, 토큰 발급기 |
| 관찰 | 응답, 로그, DB 조회처럼 결과를 보는 방법 |
| 격리 | 로컬·일회용으로 바꿀 수 있는 연결과 데이터 |

읽는 순서:

1. `.claude/be-harness.local.md` 또는 `.claude/fe-harness.local.md` 의 값과 메모
2. 메모가 가리키는 문서. 포트·자원 대장 문서가 있으면 그 규칙으로 포트를 고른다. 이 작업의 행이 이미 있으면 새 행을 더하지 않고 그 행을 쓴다. 행을 닫는 절차는 대장의 규칙이 정할 때만 따른다
3. `.claude/be-harness/skills/e2e-test.md` 또는 `.claude/fe-harness/skills/e2e-test.md` 오버라이드
4. README, Makefile, package scripts
5. 라우트·명령 정의와 부팅 코드가 여는 연결

- 표면의 근거가 0개이면 묻지 않는다. 가정하지 않는다. `BLOCKED:VERIFY_NO_SURFACE` 로 끝낸다.
- 그 밖에 코드로 관찰할 수 없는 것만 1회 묻는다. 비대화형은 `[Assumption]` 으로 적고 진행한다.

## Step 3: 안전 확인

- 앱이 부팅과 조작에서 여는 외부 연결을 전부 나열한다: DB, 캐시, 구독·큐, 다른 서비스 호출.
- 연결마다 처리 1개를 정하고 근거(file:line 또는 명령 출력)를 적는다.

| 처리 | 뜻 |
|------|----|
| 로컬·일회용 | 로컬에서 띄운 것, 또는 버려도 되는 데이터 |
| 끔 | env 를 비워서 연결하지 않는다. 부팅에서 클라이언트를 만들지만 조작하는 기능이 부르지 않는 연결도 포함한다. env 를 비울 수 없으면 "쓰지 않음" 과 근거를 적는다 |
| 스텁 | 로컬 가짜 서버로 바꾼다 |
| 원격 읽기 전용(부팅만) | 부팅에만 쓰고 조작에 쓰지 않는다. 대화형에서 사용자가 고를 때만 쓴다. 그 주소를 허용 목록에 적는다 |

- `끔`: env 를 비우기 전에 코드가 빈 값에 기본값을 두는지 본다 (예: 빈 gRPC 주소 → `localhost:{포트}`, 빈 인증 파일 경로 → 클라우드 메타데이터 조회). 기본값이 있으면 빈 값 대신 닿지 않는 loopback 주소(`127.0.0.1:1`)나 없는 경로로 덮는다. 근거를 적는다.
- 기본 설정이 원격을 가리키면 `띄우기` 절에 오버라이드 env 를 적는다.
- 처리를 정할 수 없는 연결이 있으면 대화형은 1회 묻는다: 1. 로컬·일회용 2. 끔 3. 스텁 4. 원격 읽기 전용(부팅만) 5. 중단. 1~4 는 그 처리로 Step 4 를 진행한다. 5 는 `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다.
- 비대화형은 묻지 않는다. 원격 읽기 전용을 고르지 않는다. 로컬·일회용 / 끔 / 스텁 중 어느 것도 정할 수 없는 연결이 있을 때만 `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다. 프로젝트 문서가 원격 값을 쓰라고 해도 로컬 대체를 고를 수 있다.
- DB 를 쓰면 기동 전에 스키마가 코드와 맞는지 확인한다. 프로젝트가 마이그레이션 기록을 두면 적용된 마이그레이션과 저장소의 마이그레이션을 마이그레이션 도구의 전체 식별자로 대조한다. Liquibase 는 id + author + 파일 경로다 (`databasechangelog` 의 `id`·`author`·`filename`). id 만으로 대조하지 않는다.
- 저장소에 있고 DB 에 적용되지 않은 것이 있으면 마이그레이션을 실행하지 않는다. 정리하고, 그 목록을 적고, `BLOCKED:VERIFY_LAUNCH_FAILED` 로 끝낸다.
- DB 에만 있고 저장소에 없는 것은 막지 않는다. 보고의 `참고` 에 적는다.

## Step 4: 스킬 작성

> Step 4 진입 시 MUST: 같은 폴더의 `references/skill-template.md` 를 Read 하고 그 형식으로 `{SKILL_DIR}/SKILL.md` 를 쓴다.

- 절은 5개다: `띄우기` / `점검` / `조작` / `증거` / `정리`. `도우미` 는 선택이다.
- 모든 명령은 이 저장소의 실제 명령이다. 추측한 명령을 쓰지 않는다.
- 이미 있는 절차 문서는 경로로 인용한다. 실행에 필요한 정확한 명령은 본문에 둔다.
- Step 3 의 스키마 확인은 `띄우기` 절에서 시작 명령 앞에 둔다. `점검` 절에는 실행 중인 프로세스가 필요한 확인만 둔다.
- `검증 상태: 초안 (실행 전)` 으로 시작한다.

## Step 5: 기능 지도

> Step 5 진입 시 MUST: 같은 폴더의 `references/feature-template.md` 를 Read 하고 그 형식으로 쓴다.

- `{SKILL_DIR}/features/README.md` 를 쓴다: 색인, 공통 전제, 증거 규칙.
- 기능 파일을 3~5개 쓴다. 기능은 사용자 관점으로 나눈다.
- 기능 파일의 필수 H2 는 4개이고 순서가 고정이다: `하위 기능` / `진입점` / `조작` / `주의`.
- `조작` 은 표(동작, 관찰 결과)와 그 아래 코드펜스의 정확한 명령이다. 명령은 결과를 증거 폴더에 쓴다.
- 모든 기능 파일의 `주의` 에 `- 실행하지 않음` 줄을 둔다. Step 7 이 조작한 기능에서만 지운다.

## Step 6: 구조 검사

- `{CHECK}` 를 실행한다. exit 1 이면 JSON 의 `findings` 를 고치고 다시 실행한다.
- 수정은 최대 2회다. 그 뒤에도 exit 1 이면 `FAIL` 로 보고한다.
- exit 2 는 입력 오류다. 경로를 고쳐서 다시 실행한다.

## Step 7: 실행 증명

- 만든 스킬을 처음 보는 에이전트처럼 끝까지 따른다: 증거 폴더 만들기 → 띄우기 → 점검 → 기능 1개 조작 → 증거 저장 → 정리. 시도마다 새 증거 폴더를 쓴다.
- 조작의 단위는 기능 파일 1개다. 그 파일의 `조작` 절의 명령을 모두 실행한다 (하위 기능이 여러 개면 모두).
- `실행 확인` 은 조작한 기능 1개만 증명한다. 그 기능 파일의 `주의` 에서 `- 실행하지 않음` 줄을 지운다. 다른 기능 파일에는 남긴다.
- 정리 뒤에 증거 파일이 남아 있는지 확인한다.
- 환경이 원인이면 고치지 않는다. 정리하고 바로 `BLOCKED:VERIFY_LAUNCH_FAILED` 로 끝낸다. 환경 원인: 스키마 불일치, 빠진 의존성, 얻을 수 없는 포트, 빌드되지 않는 base 브랜치.
- 만든 스킬의 명령이 틀려서 실패하면 정리를 먼저 한다. 그 뒤에 스킬을 고치고 처음부터 다시 따른다. 수정은 최대 2회다. 그 뒤에도 실패하면 `FAIL` 이다.
- `BLOCKED`·`FAIL` 에서도 막힌 명령과 출력(비밀값은 가림)을 증거 폴더에 저장한다.
- 결과를 `검증 상태` 줄에 적는다: `검증 상태: 실행 확인 {YYYY-MM-DD} {commit}` 또는 `검증 상태: 초안 ({사유})`. `{commit}` 은 7자 이상의 짧은 해시다. git 저장소가 아니면 `no-git` 을 쓴다.
- `{CHECK}` 를 1회 더 실행한다.

## Step 8: 보고

- 아래 출력 형식으로 보고한다.
- `{ROOT}/.claude/` 가 gitignore 대상이면 "이 worktree 에서만 보인다" 를 적는다 (`git -C "{ROOT}" check-ignore -q .claude/skills`).
- 커밋하지 않는다. 공유 여부는 사용자가 정한다.

## 출력 형식

```markdown
## 📋 create-verify-skill: verify-{app}
- **결과**: {DONE | FAIL | SKIPPED:ALREADY_EXISTS | BLOCKED:{사유}}
- **만든 파일**: {SKILL_DIR 아래 파일 목록}
- **실행 증명**: {조작한 기능, 증거 폴더 경로, 검증 상태 줄}
- **연결별 처리**: | 연결 | 처리 | 근거 |
- **구조 검사**: {마지막 exit 코드와 findings 수}
- **조사하지 못한 항목**: {Step 2 의 항목과 이유}
- **가정**: {`[Assumption]` 항목}
- **참고**: {DB 에만 있고 저장소에 없는 마이그레이션}
- **공유**: {이 worktree 에서만 보인다 | git 추적 대상, 커밋하지 않음}
```

항목이 없으면 그 줄을 지운다.

## 상태 코드

| 코드 | 의미 |
|------|------|
| `DONE` | 스킬과 기능 지도를 만들고, 1번 실행이 통과하고, 구조 검사가 통과함 |
| `FAIL` | 구조 검사나 실행 증명이 수정 2회 뒤에도 실패함, 또는 `resolve` 가 실패함 |
| `SKIPPED:ALREADY_EXISTS` | 이미 `실행 확인` 상태의 스킬이 있음 |
| `BLOCKED:VERIFY_NO_SURFACE` | 표면의 근거가 코드에 없음 |
| `BLOCKED:VERIFY_TARGET_UNSAFE` | 처리를 정할 수 없는 외부 연결이 있음, 또는 허용 목록 밖의 원격 주소에 연결함 |
| `BLOCKED:VERIFY_LAUNCH_FAILED` | 환경 원인(스키마 불일치 등)으로 앱을 띄울 수 없음 |

## References

- `references/skill-template.md` — 만들 스킬의 형식 (Step 4)
- `references/feature-template.md` — 기능 지도의 형식 (Step 5)
- `references/workflow-run.md` — `lite-workflow`·`fix-workflow` 가 읽는 실행 확인 절차 (이 스킬은 읽지 않는다)
- `assets/verify_map.py` — 구조 검사 (Step 6, 7)
