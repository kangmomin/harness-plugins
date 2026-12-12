---
name: e2e-test
description: "Playwright 기반 E2E 테스트를 작성하고 실행한다. 화면/플로우 구현 후 'E2E 테스트 돌려줘', 실제 브라우저 검증이 필요할 때 사용."
allowed-tools: Read, Write, Edit, Glob, Grep, Bash, AskUserQuestion
user-invocable: true
---

> **Project Overrides**: 실행 전 `.claude/fe-harness/common.md`와 `.claude/fe-harness/skills/e2e-test.md`를 Read.
> 존재하면 추가 규칙/예외로 흡수하고 충돌 시 오버라이드가 우선한다. 상세 규약: 플러그인 루트 `OVERRIDES.md`.

실행 전에 [작업 계약과 실행 원칙](../start-workflow/references/execution-policy.md)을 읽는다.

Windows에서 락을 다룰 때는 아래 `bash ".../e2e-lock.sh"`를 같은 폴더의 `python -X utf8 -I -B ".../e2e_lock.py"`로 바꾼다. 기본 락 경로는 `%LOCALAPPDATA%/harness-e2e-locks`다. 같은 서버를 쓰는 참여자들은 같은 OS와 락 경로를 사용한다.
> **Profile**: `.claude/fe-harness.local.md` 가 없으면 `.hyeondong-config.json` 을 profile로 사용한다 (레거시 호환, 읽기 전용). 탐색 순서·필드 매핑: 플러그인 루트 `PROFILE.md`.


# E2E 테스트

Playwright 기반으로 사용자 시나리오를 E2E 테스트한다.

**Language**: 유저와의 모든 대화는 profile의 `language` 값(기본 `ko`, 한국어)을 따른다.

---

## Prerequisites

### 필요 환경
- **E2E 러너**: Playwright 또는 Cypress (`.claude/fe-harness.local.md`의 `e2eRunner` 참조)
- **개발 서버**: profile의 실효 `runServerCommand` (기본: `package.json`의 `scripts.dev`)
- **Playwright 브라우저**: 설치 완료 상태

### `--init` (초기 세팅)

`$ARGUMENTS`가 `--init`이면 아래 절차를 실행하고 종료한다:

1. `.claude/fe-harness.local.md`의 `e2eRunner` 확인. `none`이면 종료.
2. `playwright.config.ts` 존재 확인.
   - 없으면:
     > "Playwright 설정 파일이 없습니다. 생성할까요? (Y/N)"
     - Y: 기본 `playwright.config.ts` 생성
3. Playwright 브라우저 설치 확인:
   ```bash
   npx playwright install --with-deps chromium
   ```
4. `e2e/` 디렉토리 존재 확인. 없으면 생성.

### Playwright-Vitest 충돌 사전 진단

E2E 테스트 실행 전, Playwright와 Vitest 간 충돌 가능성을 점검한다:

1. `vitest.config.*`에 `globals: true`가 있으면 Playwright의 `expect`와 충돌 가능 → 경고
2. `tsconfig.json`의 `types`에 `vitest/globals`와 `@playwright/test`가 동시에 있으면 → 경고
3. 동일 파일에서 `import { expect } from 'vitest'`와 `import { expect } from '@playwright/test'`가 혼재하면 → 에러 보고
4. 충돌 감지 시 해결 방법 안내:
   > "Playwright와 Vitest의 `expect` 충돌이 감지되었습니다. `vitest.config.ts`에서 E2E 테스트 파일을 exclude하거나, tsconfig에서 types를 분리하세요."

### `--doctor` (상태 진단)

`$ARGUMENTS`가 `--doctor`이면 아래 항목을 점검하고 결과를 보고한 뒤 종료한다:

```markdown
## E2E Test — Doctor

| 항목 | 상태 | 비고 |
|------|------|------|
| .claude/fe-harness.local.md | OK / MISSING | e2eRunner 설정 확인 |
| E2E 러너 설정 | OK / MISSING | playwright.config.* |
| Playwright 설치 | OK / MISSING | npx playwright --version |
| 브라우저 설치 | OK / MISSING | chromium 확인 |
| 개발 서버 스크립트 | OK / MISSING | scripts.dev |
| 기존 E2E 테스트 | [N]개 발견 | e2e/*.spec.ts |
```

---

## Execution

### 플래그

| 플래그 | 효과 |
|--------|------|
| `--no-lock` | 실행 락을 건너뛴다. 단독 실행/디버깅 전용 — 다른 에이전트와 동시에 돌면 dev 서버 포트가 충돌한다 |

### Step 1: 테스트 대상 파악

1. `git diff --name-only`로 변경된 파일 목록을 확인한다.
2. 변경된 파일에서 영향받는 **사용자 흐름(User Flow)**을 파악한다:
   - 페이지 변경 → 해당 페이지 네비게이션 테스트
   - 폼 변경 → 폼 입력/제출 시나리오 테스트
   - API 연동 변경 → 데이터 로딩/에러 처리 테스트
   - 인증 변경 → 로그인/로그아웃 흐름 테스트

3. 기존 E2E 테스트가 있으면 패턴을 파악한다.

4. **Spec 엣지 케이스 승계** (Spec에 `EC-*` ID가 있을 때): `/fe-harness:request` Phase 4가 만든 엣지 케이스 표(start-workflow에서 호출된 경우 상태 파일의 `## Edge Cases`)의 **각 행을 빠짐없이** 시나리오로 포함한다. 위 1~3의 자체 도출은 그대로 유지한다 — Spec이 놓친 흐름을 잡는 독립 축이다.
   - 브라우저에서 재현 불가능한 케이스(외부 서비스 장애, 시간 경과 필요 등)만 예외로 두고 `UNCOVERED:{사유}`로 리포트에 남긴다. **"검증이 번거롭다"는 예외 사유가 아니다.**
   - Spec에 엣지 케이스 표가 없거나 ID가 없으면 승계를 건너뛰고 리포트에 `대조 기준 없음`으로 표기한다.

### Step 1.5: 공통 스크립트(function) 확인

Playwright 준비(인증 상태 파일·시드 데이터 등)에 쓸 재사용 스크립트를 helper로 찾는다. 경로·manifest를 직접 읽지 않는다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e_functions.py" list --cwd "{CWD}" --harness fe
```

- JSON `scripts[]`(`name`·`path`·`description`·`usage`·`source: shared|project`)를 후보로 보관한다. 위치는 `<function root>/_shared/` + `<function root>/<project>/`이다(function root = `$HARNESS_FUNCTION_DIR` → `~/.harness-plugin/function`).
- 빈 목록이면 그대로 진행한다. `warnings`(깨진 manifest·이름 충돌·신뢰 검사 실패로 제외한 항목)는 Step 4 리포트에 적고 계속한다.
- Step 3 테스트 실행 전에 인증 상태·시드 준비와 맞는 후보가 있으면 승인 없이 helper로만 실행한다(호스트의 명령 권한 프롬프트는 그대로). `usage` 문자열을 셸로 실행하지 않는다:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e_functions.py" run --cwd "{CWD}" --harness fe --name "<name>" [--timeout 초] -- <인자...>
```

결과 JSON `exitCode`가 0이 아니거나 `timedOut: true`면 그 준비를 실패로 보고 기존 준비 방식으로 진행한다. stdout의 토큰·쿠키 값은 테스트 파일·리포트에 복제하지 않는다.

### Step 2: 테스트 작성

기대 동작은 요구·기준 문서에서 정하고 실제 응답에 맞추어 완화하지 않는다. 권한·소유권에 영향이 있으면 Spec의 일반 사용자 성공·미인증·권한 없음·다른 소유자 조건을 각각 검증한다. 역할 세션이나 자원이 부족한 케이스는 `UNCOVERED:{사유}`로 남기고 관리자 성공으로 대체하지 않는다.

**Spec에서 승계한 시나리오는 테스트 title 앞에 ID를 붙인다** — `test('[EC-03] 재고가 0이면 품절 배지가 보인다', ...)`.
Step 4 리포트와 `start-workflow` Phase 7.7 read-back이 이 ID로 커버리지를 대조하므로, ID를 바꾸거나 생략하지 않는다. 자체 도출 시나리오는 접두 없이 둔다.

#### 페이지 네비게이션 테스트

```ts
import { test, expect } from '@playwright/test';

test.describe('페이지 이름', () => {
  test('페이지가 정상적으로 로드된다', async ({ page }) => {
    await page.goto('/path');
    await expect(page).toHaveTitle(/제목/);
    await expect(page.getByRole('heading', { name: '...' })).toBeVisible();
  });
});
```

#### 폼 인터랙션 테스트

```ts
test('폼 제출이 정상적으로 동작한다', async ({ page }) => {
  await page.goto('/form-page');
  await page.getByLabel('이름').fill('테스트');
  await page.getByLabel('이메일').fill('test@example.com');
  await page.getByRole('button', { name: '제출' }).click();
  await expect(page.getByText('성공')).toBeVisible();
});
```

#### API 모킹 테스트

```ts
test('API 에러 시 에러 메시지를 표시한다', async ({ page }) => {
  await page.route('**/api/data', (route) =>
    route.fulfill({ status: 500, body: 'Server Error' })
  );
  await page.goto('/data-page');
  await expect(page.getByText('오류가 발생했습니다')).toBeVisible();
});
```

### Step 2.5: 실행 락 획득

먼저 같은 폴더의 `references/run-context.md`를 Read하고 실행 디렉토리·토큰을 확정한다 (상위 E2E 루프가 전달한 경우 그 값을 사용).

여러 에이전트가 동시에 E2E를 돌리면 같은 dev 서버 포트를 두고 충돌한다. 테스트를 실행하기 전에 **실행 락**을 잡고, 잡을 때까지 기다린다. `--no-lock`이어도 위 실행 컨텍스트는 확정하고, 아래 락 획득만 건너뛴다.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" \
  acquire "{E2E_BIND_ENDPOINT}" --token "{E2E_LOCK_TOKEN}" --label "e2e-test {브랜치명 또는 대상 요약}"
```

profile의 `e2eLockDir`은 `run-context.md`대로 acquire·beat·release·status **모든 호출에 동일하게 적용**한다.

**이 Bash 호출은 `timeout: 600000` 으로 실행한다** (기본 대기 상한 540초 + 여유).

| 종료 코드 | 처리 |
|-----------|------|
| 0 (`ACQUIRED` / `ALREADY_HELD`) | Step 3으로 진행 |
| 1 (`ERROR …`) | `BLOCKED:LOCK_UNAVAILABLE` — 서버·테스트를 실행하지 않고 종료 |
| 2 (`TIMEOUT`) | `SKIPPED:LOCK_TIMEOUT` 반환 후 종료. 출력의 `holder_label` 을 함께 보고한다 |

대기 중이면 사용자에게 한 줄로 알린다: "다른 에이전트가 `{serverUrl}` E2E 실행 중 — 순번을 기다립니다."

run-context.md에 따라 실제 bind endpoint를 확인하고, 획득 출력의 E2E_RESOURCE_KEY를 보관한다. 같은 namespace/주소/port가 겹치는 경우만 대기한다. 별도 REST/gRPC 포트는 각각 예약한다.
보유자가 heartbeat 없이 15분을 넘기면(에이전트가 죽은 경우) 락은 자동 회수된다.

### Step 3: 테스트 실행

profile `e2eResetCommand`가 있으면 테스트 직전에 먼저 실행한다(이 Bash 호출은 `timeout: 600000`):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/config/assets/profile.py" run --domain fe --cwd "{CWD}" --key e2eResetCommand --timeout 540
```

출력 `status`가 `PASS`·`SKIPPED`(미설정)가 아니면(`FAIL`·`TIMEOUT`·`INTERRUPTED`·exit 2) 테스트를 실행하지 않고 `BLOCKED:E2E_RESET_FAILED`로 보고한 뒤 Step 4.5로 락을 해제한다. 해제는 이 명령이 반환된 뒤에만 한다.

```bash
npx playwright test {테스트 파일들} --reporter=list
```

테스트가 오래 걸리면 중간에 heartbeat 를 보낸다 —
`bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" beat "{E2E_RESOURCE_KEY}" --token "{E2E_LOCK_TOKEN}"`.

개발 서버가 필요한 경우, `playwright.config.ts`의 `webServer` 설정을 확인한다.
설정이 없으면 유저에게 개발 서버 실행을 안내한다:

> "E2E 테스트 실행 전 개발 서버가 필요합니다. `playwright.config.ts`에 webServer 설정을 추가하거나,
> 별도 터미널에서 `{runServerCommand}`를 실행해주세요."

### Step 4: 결과 보고

```markdown
## E2E 테스트 결과

| 테스트 파일 | 시나리오 수 | 통과 | 실패 |
|------------|-----------|------|------|
| login.spec.ts | 4 | 4 | 0 |
| search.spec.ts | 3 | 2 | 1 |

### 실패 테스트 (있는 경우)
| 시나리오 | 에러 | 스크린샷 |
|---------|------|---------|
| "검색 결과 표시" | Timeout waiting for element | 첨부 |

### Spec 커버리지
| Spec 엣지 케이스 | 대응 테스트 | 상태 |
|-----------------|------------|------|
| EC-01 | `[EC-01] ...` | 실행됨 |
| EC-02 | — | `UNCOVERED:외부 결제 위젯 재현 불가` |

- Spec 엣지 케이스 [N]건 중 [M]건 실행, [K]건 미커버 (Spec에 ID가 없으면 `대조 기준 없음`)

### 종합
- **총 시나리오**: N개
- **통과**: M개
- **실패**: K개
- **미커버**: L개
- **상태**: ALL PASS / FAILURES FOUND / PASS WITH UNCOVERED
```

| 상태 | 조건 |
|------|------|
| `ALL PASS` | 실패 0건 **AND** 미커버 0건 |
| `PASS WITH UNCOVERED` | 실패 0건 **AND** 미커버 1건 이상 (사유가 명시된 것만) |
| `FAILURES FOUND` | 실패 1건 이상 |

미커버는 구현 결함이 아니라 **검증 공백**이므로 수정 루프의 트리거가 아니다. 사유와 함께 남겨 호출자가 판단하게 한다.

**공통 스크립트 저장 제안**: 이번 실행에서 새로 만들거나 쓴 준비 스크립트 중 재사용 후보가 있으면 리포트 끝에 후보(파일·제안 name·description·usage)를 보여 주고 저장 여부를 묻는다. 승인한 것만 저장한다:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e_functions.py" add --cwd "{CWD}" --src "<스크립트 파일>" \
  --name "<name>" --description "<한 줄 설명>" --harness fe --usage "<사용법>"
```

저장 위치는 항상 `<function root>/<project>/`이며 폴더·manifest가 없으면 helper가 만든다. `.sh`·`.py`·`.js`, 1 MiB 이하, name `^[a-z0-9][a-z0-9._-]{0,63}$`만 허용한다. BE에서도 쓸 수 있으면 `--harness be,fe`. 같은 name·파일이 있으면 helper가 덮어쓰지 않고 오류를 낸다. 비밀값이 들어 있는 스크립트는 제안하지 않는다. 응답을 받을 수 없는 실행이면 묻지 않고 후보만 리포트에 적는다.

### Step 4.5: 실행 락 해제

Step 2.5에서 락을 잡았다면 반드시 해제한다. **정상 종료·SKIP·실패 어느 경로에서도 빠뜨리지 않는다** —
TTL(15분) 자동 회수는 안전망이지 해제 수단이 아니며, 그동안 다른 에이전트가 대기한다.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/skills/e2e-test/assets/e2e-lock.sh" release "{E2E_RESOURCE_KEY}" --token "{E2E_LOCK_TOKEN}"
```

`RELEASE_DENIED` 가 나오면 이미 TTL 회수 후 다른 에이전트가 락을 가져간 것이다 (해당 실행 결과는 오염 가능성이 있으므로 리포트에 경고로 남긴다).

---

## 테스트 원칙

1. **사용자 시나리오 중심**: 기술적 동작이 아닌 사용자 여정을 테스트한다.
2. **접근성 로케이터 우선**: `getByRole`, `getByLabel` > `getByTestId` > CSS 셀렉터.
3. **독립적 테스트**: 각 테스트는 독립적으로 실행 가능해야 한다.
4. **API 모킹 활용**: 외부 API 의존성은 모킹하여 안정적으로 테스트한다.
5. **기존 패턴 준수**: 프로젝트에 이미 E2E 테스트가 있으면 해당 패턴을 따른다.
