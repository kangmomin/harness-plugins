---
name: maintain-verify-skill
description: "만든 verify 스킬과 기능 지도를 코드와 대조하고 다시 실행해 고친다. `/common:maintain-verify-skill`로 직접 부를 때만 실행한다."
user-invocable: true
disable-model-invocation: true
allowed-tools: AskUserQuestion, Read, Write, Edit, Glob, Grep, Bash
argument-hint: "[앱 이름]"
---

> **Project Overrides**: 실행 전 `.claude/common/common.md`와 `.claude/common/skills/maintain-verify-skill.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

# Maintain Verify Skill — 실행 검증 스킬 유지

`/common:create-verify-skill` 이 만든 `verify-{app}` 스킬과 기능 지도가 지금 코드와 맞는지 대조한다. 다시 실행해서 기능마다 판정하고, 낡은 곳을 고친다.
결과는 기능마다 "이 commit 에서 증명됨 / 아님" 이 맞게 적힌 지도다.

사용자가 `/common:maintain-verify-skill`을 직접 입력할 때만 동작한다. 다른 스킬·override·규칙 파일은 Skill 도구로 이 스킬을 부를 수 없다.

**Language**: 유저와의 모든 대화는 한국어로 진행한다.

- `{ROOT}` = 프로젝트 루트의 절대 경로. git 저장소이면 `git rev-parse --show-toplevel` 의 값이다
- `{SKILL_DIR}` = `{ROOT}/.claude/skills/verify-{app}`
- `{CHECK}` = `python3 -I -B "${CLAUDE_PLUGIN_ROOT}/skills/create-verify-skill/assets/verify_map.py" check --dir "{SKILL_DIR}"`
- `{BASE}` = 마지막으로 실행 확인한 commit. Step 1 에서 정한다
- `{CHANGED}` = `$SCRATCH/changed`. `SCRATCH` 는 verify 스킬의 `변수` 블록의 값이다

## 고정 규칙

- 편집 범위는 `{SKILL_DIR}` 뿐이다. 제품 코드를 고치지 않는다. 커밋하지 않는다.
- 안전 규칙은 여기에 복사하지 않는다. [create-verify-skill](../create-verify-skill/SKILL.md) 의 `고정 규칙` 과 `Step 3` 을 그대로 쓴다.
- 서브에이전트를 쓰지 않는다. 메인 세션이 한다.
- 기능 파일을 자동으로 더하지 않는다. 지도에 없는 진입점은 후보로 보고만 한다.
- 지도를 제품 결함에 맞추지 않는다.

## Step 1: 준비

- `{SKILL_DIR}/SKILL.md` 를 찾는다. 인자가 없으면 `{ROOT}/.claude/skills/verify-*/SKILL.md` 가 정확히 1개일 때만 그것을 쓴다.
- 없거나 고를 수 없으면 `BLOCKED:VERIFY_SKILL_MISSING` 으로 끝낸다. 안내: `/common:create-verify-skill`.
- MUST Read: [create-verify-skill](../create-verify-skill/SKILL.md), [스킬 템플릿](../create-verify-skill/references/skill-template.md).
- `{BASE}` 는 `검증 상태: 실행 확인 {날짜} {commit}` 줄의 commit 이다. 아래이면 `{BASE}` 는 없다:
  - `초안`, `no-git`
  - `git -C "{ROOT}" cat-file -e "{commit}^{commit}"` 이 실패함

## Step 2: 낡음 대조 (실행 전)

바뀐 파일 목록 (`{BASE}` 가 있을 때만 쓴다). 대조 1 로 `ROOT` 줄을 맞춘 뒤, verify 스킬의 `변수` 블록과 같은 셸에서 실행한다:

```bash
{ git -C "$ROOT" diff --name-only --no-renames {BASE}; git -C "$ROOT" ls-files --others --exclude-standard; } | sed '/^$/d' | sort -u > "$SCRATCH/changed"
```

- `..HEAD` 를 쓰지 않는다. 작업 트리의 변경도 들어간다.
- 목록이 비면 대조 명령을 실행하지 않는다. 빈 패턴 파일은 모든 줄에 맞는다.
- 대조: `command grep -c -F -f "{CHANGED}" {기능 파일}`. `grep` 래퍼를 피한다.

대조 5개 (이 순서로 한다):

| # | 대조 | 처리 |
|---|------|------|
| 1 | **틀**: `ROOT`·`SCRATCH` 줄, `정리` 블록, 마지막 단계 블록 | 현재 템플릿과 다르면 고친다. `ROOT` 는 지금의 `{ROOT}` 다. 시작 블록의 env 오버라이드와 연결 표는 여기서 고치지 않는다 |
| 2 | **색인**: `{CHECK}` | 위반을 고친다. 수정은 최대 2회다. 그 뒤에도 exit 1 이면 `FAIL` |
| 3 | **근거**: 기능 파일의 근거 경로 | 없는 파일을 가리키면 지도 오류다. 줄 번호만 밀렸으면 줄 번호를 고친다 (지도 수정 횟수에 넣지 않는다). 근거 파일이 `{CHANGED}` 에 있는 기능만 소스를 다시 읽고 진입점·기대값 조건을 대조한다. `- 실행하지 않음` 줄이 있는 기능과 `{BASE}` 가 없는 경우는 항상 다시 읽는다 |
| 4 | **연결**: 연결 표의 근거 파일 | 같은 폴더 또는 그 하위에 바뀐 파일이 있으면 create 의 `Step 3` 을 다시 하고 `띄우기` 절을 고친다. `{BASE}` 가 없을 때와 근거가 파일이 아닌 연결(명령 출력)이 있을 때도 다시 한다. 근거가 저장소 밖 의존성의 파일이면 의존성 선언 파일(`go.mod`, `package.json` 등)이 `{CHANGED}` 에 있을 때 다시 한다 |
| 5 | **쓰기 분류**: 기능 파일의 명령 | 읽기 / 쓰기로 나눈다. 쓰기 명령은 기능 파일이 로컬·일회용 데이터라고 적은 것만 Step 3 에서 실행한다. 나머지 쓰기 하위 기능은 조작하지 않고 `주의` 에 `- 조작하지 않음: {id} (쓰기)` 로 적는다. 판정은 읽기 명령으로 한다 |

- 1 또는 4 에서 실행 블록을 고쳤으면 바로 `검증 상태: 초안 (유지 중)` 으로 바꾼다. Step 3 이 `BLOCKED`·`FAIL` 로 끝나도 옛 `실행 확인` 이 남지 않는다.
- 바뀐 라우트·명령 정의에 지도에 없는 진입점이 있으면 후보로 보고만 한다.

## Step 3: 실행

verify 스킬을 따른다: 증거 폴더 → 띄우기 → 점검 → 기능 조작 → 나가는 연결 확인 → 정리.

- 인스턴스는 1개다. 기능은 색인 순서로 1개씩 조작한다.
- 기능마다 조작 직후에 나가는 연결을 확인한다. 결과는 기능마다 다른 파일에 쓴다 (예: `peers-after-drive-{기능 id}.txt`).
- 조작이 실패하면 다음 기능 전에 `점검` 을 다시 한다. 마지막 기능이면 하지 않는다.
- `- 조작하지 않음:` 줄의 하위 기능은 실행하지 않는다.
- 환경 원인으로 띄울 수 없으면 고치지 않는다. 정리하고 `BLOCKED:VERIFY_LAUNCH_FAILED` 로 끝낸다. 환경 원인은 create 의 `Step 7` 과 같다.
- 띄우기 명령이 틀려서 실패하면 정리를 먼저 한다. `띄우기` 절을 고치고 `검증 상태: 초안 (유지 중)` 으로 바꾼 뒤 처음부터 다시 한다. 수정은 최대 2회다. 그 뒤에도 실패하면 `FAIL`.
- 나가는 연결이 허용 목록 밖이면 끄고, 정리하고, `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다.
- `BLOCKED`·`FAIL` 에서도 정리를 실행하고, 막힌 명령과 출력(비밀값은 가림)을 증거 폴더에 저장한다.

## Step 4: 기록

기능마다 아래 표로 처리한다.

| 결과 | 조건 | 처리 |
|------|------|------|
| 통과 | 관찰 결과 = 기대이고, 관찰 결과가 비어 있지 않다 | `- 실행하지 않음` 줄을 지운다 |
| 지도 오류 | 명령·기대값이 낡았다 (소스 근거 file:line 이 있다) | 기능 파일을 고치고 그 기능만 다시 조작한다. 기능마다 수정은 최대 2회다. 그 뒤에도 실패면 통과가 아님으로 처리한다 |
| 제품 결함 | 동작이 소스·문서의 의도와 다르다 | 고치지 않는다. 지도를 결함에 맞추지 않는다. 보고한다 |
| 도달 불가 | 전제(권한·데이터·외부 상태)가 없다. "기대 0건 = 관찰 0건" 도 여기다 | 전제와 시도한 경로를 `주의` 에 적는다: `- 도달 불가 ({날짜}, {commit}): {전제}. {시도한 경로}` |

- 판정의 단위는 기능 파일 1개다. 조작한 하위 기능이 모두 통과여야 그 기능이 통과다.
- **통과가 아닌 기능은 `주의` 에 `- 실행하지 않음` 줄이 있어야 한다. 없으면 더한다.** 전에 통과한 기능이 이번에 실패하면 "증명됨" 으로 남지 않는다.
- 통과가 1개 이상이면 `검증 상태: 실행 확인 {YYYY-MM-DD} {HEAD}` 로 쓴다. `{HEAD}` 는 7자 이상의 짧은 해시다. git 저장소가 아니면 `no-git`.
- 통과가 0개이면 `검증 상태: 초안 ({사유})` 로 쓴다.
- `검증 상태` 줄이 전과 같으면 (같은 날, 같은 HEAD) 그대로 둔다.
- `rm -f "{CHANGED}"` 로 바뀐 파일 목록을 지운다.
- `{CHECK}` 를 1회 더 실행한다.

## Step 5: 보고

- 아래 출력 형식으로 보고한다.
- 커밋하지 않는다. 공유 여부는 사용자가 정한다.

## 상한

| 반복 | 최대 | 넘으면 |
|------|------|--------|
| 색인 수정 (Step 2 의 2) | 2회 | `FAIL` |
| 기능별 지도 수정 (Step 4) | 기능마다 2회 | 그 기능은 통과가 아님 |
| 띄우기 명령 수정 (Step 3) | 2회 | `FAIL` |

## 출력 형식

```markdown
## 📋 maintain-verify-skill: verify-{app}
- **결과**: {DONE | FAIL | BLOCKED:{사유}}
- **기준**: {BASE commit | 없음(사유)} → {HEAD}
- **기능별 결과**: | 기능 | 결과(통과·지도 오류·제품 결함·도달 불가) | 근거 |
- **고친 파일**: {SKILL_DIR 아래 파일과 고친 이유}
- **제품 결함**: {기능, 관찰, 의도의 근거 file:line}
- **빠진 표면 후보**: {지도에 없는 진입점과 근거 file:line}
- **조작하지 않은 쓰기**: {하위 기능 id}
- **증거 폴더**: {경로}
- **검증 상태**: {새 줄}
```

항목이 없으면 그 줄을 지운다.

## 상태 코드

| 코드 | 의미 |
|------|------|
| `DONE` | 대조와 실행을 끝내고, 기능마다 판정을 기록하고, 구조 검사가 통과함 |
| `FAIL` | 구조 검사 또는 띄우기 명령이 수정 2회 뒤에도 실패함 |
| `BLOCKED:VERIFY_SKILL_MISSING` | verify 스킬이 없거나 하나로 고를 수 없음 |
| `BLOCKED:VERIFY_TARGET_UNSAFE` | 처리를 정할 수 없는 외부 연결이 있음, 또는 허용 목록 밖의 원격 주소에 연결함 |
| `BLOCKED:VERIFY_LAUNCH_FAILED` | 환경 원인(스키마 불일치 등)으로 앱을 띄울 수 없음. 고치지 않음 |

## References

- [create-verify-skill](../create-verify-skill/SKILL.md) — 안전 규칙 (`고정 규칙`, `Step 3`), 환경 원인 (`Step 7`)
- [스킬 템플릿](../create-verify-skill/references/skill-template.md) — 틀 대조 (Step 2 의 1)
- [기능 지도 템플릿](../create-verify-skill/references/feature-template.md) — 기능 파일의 형식
- `${CLAUDE_PLUGIN_ROOT}/skills/create-verify-skill/assets/verify_map.py` — 구조 검사 (`{CHECK}`)
