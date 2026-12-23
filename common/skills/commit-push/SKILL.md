---
name: commit-push
description: "브랜치를 검증/생성한 뒤 커밋하고 push한다. '커밋하고 푸시해줘', '올려줘' 요청 시 사용."
user-invocable: true
---

> **Project Overrides**: 실행 전 `.claude/common/common.md`와 `.claude/common/skills/commit-push.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

# Commit & Push

브랜치 상태를 검증·정비한 뒤 커밋하고 push한다.
**브랜치 판정·명명 규칙의 canonical은 본 스킬이다** (commit-pr이 이 절차를 위임받는다).

## Step 1: 브랜치 판정

호출자가 전달한 실효 profile mainBranch와 원격 origin/HEAD의 기본 브랜치도 보호 브랜치에 포함한다(예: trunk). 이름이 고정 목록에 없다는 이유로 기본 브랜치를 feature로 rename하지 않는다. commit-pr Step 0에서 이미 준비한 브랜치는 재생성/재질문하지 않는다.

```bash
git branch --show-current
```

| 현재 브랜치 | 판정 | 행동 |
|------------|------|------|
| `main`, `master`, `dev`, `rc*` | 보호 브랜치 | Step 1.2 (새 브랜치 생성) |
| `feat/*`, `hotfix/*` | 컨벤션 매칭 | Step 1.1 (네이밍 적합성 검증) |
| 그 외 (`worktree-*`, 임의 이름 등) | 컨벤션 불일치 | Step 1.3 (브랜치 이름 재생성) |

### Step 1.1: 네이밍 적합성 검증

`feat/*`·`hotfix/*`에 매칭되더라도 브랜치명이 실제 작업 내용을 반영하는지 검증한다.

1. `git diff --name-only`와 `git diff --stat`으로 변경 파일·내용을 파악하고, 핵심 변경을 2~4 단어로 요약한다.
2. 브랜치명의 설명부(prefix 뒤)와 요약을 비교한다 — **핵심 도메인/기능 키워드가 겹치면 일치, 전혀 다른 작업이면 불일치**:
   - `feat/add-review-api`인데 실제로는 장바구니 작업 중 → 불일치
   - `feat/cart-feature`인데 실제로도 장바구니 작업 중 → 일치
3. **일치** → Step 2로 진행.
4. **불일치** → 사용자에게 선택지를 제시한다:
   > "현재 브랜치명 `{현재 이름}`이 실제 작업 내용({요약})과 맞지 않는 것 같습니다.
   > 1. 그대로 유지 → Step 2로 진행
   > 2. `{제안 브랜치명}`으로 변경 → `git branch -m` 후 Step 2로 진행
   > 3. 직접 입력 → 입력값을 이름 규칙으로 검증 후 `git branch -m`, Step 2로 진행"

### Step 1.2: 보호 브랜치 → 새 브랜치 생성

1. `git diff`의 변경 파일·내용을 읽고 핵심 변경을 2~4 단어로 요약한다.
2. 사용자에게 prefix를 질문한다 (diff 분석 기반 추천 표시):
   > "현재 보호 브랜치(`{브랜치명}`)에 있습니다. 새 브랜치를 생성합니다. prefix를 선택해주세요:
   > 1. `feat` — 기능 추가/변경
   > 2. `hotfix` — 긴급 버그 수정
   > (추천: `{추천값}`)"
3. 요약을 kebab-case 브랜치명으로 변환하고 확인을 받는다:
   > "브랜치명: `feat/add-grpc-support` — 이대로 생성할까요? (Y/수정할 이름 입력)"
   사용자가 다른 이름을 입력하면 그 이름을 쓰되 이름 규칙 검증은 동일하게 수행한다.
4. `git checkout -b {브랜치명}` 후 Step 2로 진행한다.

### Step 1.3: 컨벤션 불일치 → 브랜치 이름 재생성

1. Step 1.2의 1~3과 동일하게 새 이름을 만들고 확인을 받는다:
   > "현재 브랜치(`{현재 이름}`)가 컨벤션에 맞지 않습니다. `{새 이름}`으로 변경할까요? (Y/수정할 이름 입력)"
2. `git branch -m {새 브랜치명}` 후 Step 2로 진행한다.

### 브랜치 이름 규칙 (canonical)

```
^(feat|hotfix)/[a-z][a-z0-9-]{1,40}$
```

| 규칙 | 올바른 예 | 잘못된 예 |
|------|----------|----------|
| 영문 소문자 + 하이픈만 | `feat/add-grpc-support` | `feat/Add_gRPC_Support` |
| 2~4 단어로 간결하게 | `feat/grpc-e2e-test` | `feat/add-grpc-e2e-test-automation-for-all` |
| 구체적 의미 포함 | `feat/cursor-pagination` | `feat/update-code` |
| prefix 뒤 `/` 필수 | `feat/user-auth` | `feat-user-auth` |
| 숫자 허용, 선행 숫자 금지 | `feat/oauth2-login` | `feat/2nd-attempt` |

이름 생성 시: 한글 요약은 영문으로 번역, 공백·특수문자는 `-`로 치환, 연속 `-`와 앞뒤 `-` 제거.
생성/변경 직후 위 패턴에 매칭되는지 검증하고, 실패 시 이름을 1회 재생성한다. 재생성도 실패하면 사용자에게 직접 입력을 요청한다 (입력값도 동일 패턴으로 검증).

### 브랜치 모델 (선택 — 오버라이드 선언 시에만)

프로젝트 오버라이드 **`.claude/common/common.md`** 에 브랜치 모델 표(선언 형식은 플러그인 루트 `OVERRIDES.md` 참조)가 선언돼 있으면:

1. Step 1 판정표의 "컨벤션 매칭" 행과 이름 규칙 정규식의 prefix 부분(`(feat|hotfix)`)을 **선언된 prefix 집합으로 대체**한다 — 예: `release/*`가 선언된 프로젝트에서 release 브랜치는 Step 1.3 재생성 대상이 아니다.
2. Step 1.2의 prefix 선택지를 선언된 prefix 집합으로 제한한다.
3. `{prefix} → {허용 base}` 매핑은 `/common:commit-pr`의 base 결정과 PR 조합 검증에 사용된다.

선언 위치는 스킬별 파일이 아닌 **공통 레이어(`common.md`)여야 한다** — 이 정책은 commit-push와 commit-pr이 함께 소비하는데, 각 스킬은 자기 스킬별 오버라이드만 읽기 때문이다.
미선언 프로젝트는 본 섹션을 무시한다 (동작 불변).

## Step 2: 커밋

`/common:commit` 절차를 수행해 변경사항을 논리 단위별로 커밋한다.

## Step 3: Assumption Gate (push 전 필수)

**추론/추측의 원격 유출 차단이 목적** — `[Assumption]` 태그는 로컬 개발 단계의 기록이며, 원격에 올라가는 시점에는 모두 사용자 확인을 거쳐 제거되어야 한다. **미해결 추론 태그가 남아 있으면 push하지 않는다.**
**Assumption Gate의 canonical은 본 섹션이다** (commit-pr, 각 하네스의 workflow-pr과 `--hard` 경로가 이 절차를 따른다).

### Step 3.1: 스캔

| 대상 | 범위 | 처리 |
|------|------|------|
| 코드 태그 | 브랜치 전체 diff(`{base}...HEAD`)의 **추가된 라인** | 하드 게이트 — 해소 전 push 금지 |
| 커밋 메시지 태그 | **미push 커밋**(대상 원격 추적 ref부터 HEAD까지, 없으면 `{base}..HEAD`)의 본문 | 하드 게이트 — 해소 전 push 금지 |
| 이미 push된 커밋 메시지의 태그 | 재작성 불가 (force-push 금지) | WARN 보고만 |

코드 base는 기존 PR base 또는 commit-pr Step 0의 BASE_REF를 재사용한다. 단독 실행은 명시 base·프로젝트 mainBranch·원격 기본 브랜치를 근거로 먼저 결정한다. **동일 feature upstream은 코드 base가 아니다.** 보호 브랜치에 직접 push할 때는 fetch한 그 원격 브랜치를 코드 base로 쓸 수 있다. 메시지는 실제 push 대상의 원격 추적 ref(기본 push는 @{push})부터 검사하고, 없으면 확정 base부터 검사한다. 다른 브랜치를 추적하는 upstream으로 범위를 줄이지 않는다. ref 부재와 Git 명령 실패를 구분한다. `{COMMON_ROOT}`는 설치된 common 플러그인 루트(이 스킬 디렉터리의 `../..`)다.

```bash
python3 -I -B "{COMMON_ROOT}/skills/commit/assets/git_checks.py" assumptions \
  --cwd "{CWD}" --base-ref "{BASE_REF}" --message-base "{UPSTREAM_OR_BASE_REF}"
```

- PASS면 helper가 git dir의 `harness-assumption-pass`에 소스·base·메시지 기준 SHA와 검토한 리터럴의 경로·줄·해시·사유를 저장한다. 훅은 세 SHA가 모두 일치할 때만 이 예외를 다시 적용한다. 다른 base를 사용해 훅에서 거부되면 훅이 표시한 범위로 다시 확인한다. 커밋 메시지에는 예외를 적용하지 않는다.
- helper exit 0 + status PASS일 때만 통과한다. exit 1은 태그 발견, exit 2는 Git/파싱 실패다. 파이프라인 마지막 grep의 종료 코드로 판정하지 않는다.
- 실제 diff hunk의 추가 내용만 검사하므로 파일명/header의 `[Assumption]`은 태그가 아니다. 코드와 미push 메시지 범위를 구분하고 결과의 head SHA를 저장한다.
- 브랜치가 만들지 않은 레거시 라인은 대상이 아니다. 이미 push된 메시지는 WARN이며 재작성하지 않는다.

### 태그 리터럴의 좁은 제외

태그의 정의·사용법·테스트 문자열만 나타내며 미해결 요구를 포함하지 않는 줄은 오케스트레이터가 문맥을 검토한 뒤 리터럴로 분류할 수 있다. 모호한 항목은 기존 미해결 태그로 유지한다. 저장소 밖 실행 디렉터리에 JSON 배열을 만들고 worktree/assumptions 검사에 `--literal-tags "{LITERAL_TAGS_FILE}"`을 전달한다. 각 항목은 정확한 `path`(저장소 상대 경로), `line`(1부터), `sha256`(LF 구분자만 제외한 원래 줄 바이트의 SHA-256), `reason`(리터럴임을 확인한 근거) 네 필드다.

경로 glob·파일 전체·Markdown/fence 일괄 제외와 commit message 예외는 없다. 경로·줄 번호·원래 바이트 해시가 모두 같을 때만 제외하며, 바뀐 예시는 재검토 전까지 차단된다. 잘못된 기록은 검사 오류다. helper의 `literal_tags`를 검토 기록으로 보존하고, 사용자 결정이 필요한 목록은 남은 `code_tags`/`message_tags`다. 단순히 Gate를 통과시키려고 미해결 항목을 리터럴로 분류하지 않는다.

### Step 3.2: 항목별 사용자 확인

발견 시 push를 중단하고, 전체 목록(`파일:라인 — 내용` / `커밋 해시 — 메시지`)을 보여준 뒤 항목별로 확인을 받는다:

> `[Assumption]` {N}건이 남아 있습니다. 모두 해소되어야 push/PR이 가능합니다.
> `{파일:라인}` — "{추측 내용}"
> 1. 승인 — 추측이 맞음. 태그 제거 후 진행
> 2. 수정 — 추측이 틀림. 지시받은 방향으로 코드 수정 후 재검사
> 3. 중단 — push 없이 종료 (`BLOCKED:ASSUMPTION_UNRESOLVED`)

### Step 3.3: 태그 제거

승인으로 추측이 확정되더라도 태그를 `[확정]`·`(확정)` 등 다른 마커로 치환하지 않는다 — 태그를 삭제한다. 이유 주석 접두사 `Why:`는 확정 마커가 아니다.

- **코드 주석**: `[Assumption]` 마커를 제거한다. 코드로 알 수 없는 이유를 담은 주석이면 마커를 `Why:`로 바꾸고, 아니면 라인을 삭제한다. "수정" 항목은 지시에 따라 코드를 고친다.
- **커밋 메시지** (미push 한정): 마지막 메시지만 바꾸면 `git commit --amend --only --allow-empty -F "{MESSAGE_FILE}"`을 사용하고 전후 HEAD tree가 같은지 확인한다. 기존 staged 내용은 보존한다. 그 이전 메시지는 소유 범위의 커밋만 대상으로 별도 임시 worktree에서 재작성·검증한 뒤 반영한다. 원본 dirty index에 reset --soft 후 전체 재커밋하는 방식은 쓰지 않는다. 이미 push된 커밋은 재작성하지 않는다.
- 제거/수정 변경은 관련 논리 단위 커밋에 amend하거나 `Chore: 확인된 Assumption 태그 정리`로 커밋한다.
- 승인된 항목은 **확정된 결정**으로 기록을 이관한다 — PR 흐름(`/common:commit-pr`)이면 PR 본문의 "확정된 결정" 섹션, 아니면 최종 보고에 포함한다.

### Step 3.4: 재검사

Step 3.1을 현재 HEAD로 다시 수행한다. 검증된 head SHA와 push할 HEAD가 같아야 한다. **코드 태그 0건 + 미push 메시지 태그 0건**이 될 때까지 반복하며, 그 전에는 Step 4로 진행하지 않는다.

## Step 4: Push

직전 Gate의 head SHA를 현재 HEAD와 비교한다. 다르면 Gate를 재실행한다. push 실패 후 rebase/merge/amend/VERSION 보완을 했다면 새 HEAD로 재검증한다. Git 오류는 태그 0건이 아니다.

```bash
git push -u origin {현재 브랜치}
```

실패 시 (인증 실패, push 거부, 원격 충돌 등): 에러 원문과 원인 분석을 보고하고 선택지를 제시한다.
> 1. 안내된 조치(예: `git pull --rebase`, `gh auth login`) 후 재시도
> 2. 중단 — 현재 상태 그대로 종료 (커밋은 로컬에 보존됨)

## 상태 코드

| 코드 | 의미 |
|------|------|
| `DONE` | push 완료 |
| `BLOCKED:ASSUMPTION_UNRESOLVED` | Assumption Gate 미해소 — 사용자 중단 선택 또는 확인 대기 |
