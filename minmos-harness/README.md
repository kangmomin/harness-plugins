# minmos-harness

Post-Math 백엔드 개발을 위한 **be-harness 오버레이 플러그인**.

워크플로우 절차 자체는 갖지 않는다. `be-harness` 의 절차 위에 Post-Math 특화 델타(Apidog 문서 동기화, gRPC·PubSub E2E, PostgreSQL MCP 기반 DB 안전 규칙, Post-Math 컨벤션)만 얹는다.

> **v2.0.0 breaking change** — be-harness 와 중복되던 스킬 7종이 **오버레이로 흡수**되고 `-mm` 접미사가 전부 제거되었다. 이관 표는 아래 [마이그레이션](#마이그레이션-v1x--v2) 참조.

## 의존 플러그인

- **`be-harness` (필수)** — 워크플로우·Spec·컨벤션·E2E·단순화 절차의 베이스. 없으면 minmos-harness 는 동작하지 않는다.
- `common` (권장) — 커밋/PR 워크플로우(`commit`, `commit-push`, `commit-pr`, `merge`), `doc-gen`, 풀스택 진입점(`start-workflow --fs`).

## 설치

```
/plugin marketplace add kangmomin/harness-plugins
/plugin install common@harness-plugins
/plugin install be-harness@harness-plugins
/plugin install minmos-harness@harness-plugins
```

## 초기 세팅

```bash
/minmos-harness:init      # MCP·환경 변수·컨벤션·오버레이 한 번에 세팅
/minmos-harness:doctor    # 전체 환경 + 오버레이 적용 상태 진단
```

## 오버레이 구조

Post-Math 특화 규칙은 `overlay/` 에 있고, 두 경로로 적용된다 (규약: [`docs/overlay.md`](../docs/overlay.md)).

| 경로 | 적용 시점 | 설정 |
|------|----------|------|
| **A. 플러그인 내장** | `/minmos-harness:start-workflow` 호출 시 | 기본값, 설정 불필요 |
| **B. 프로젝트 복사** | `/be-harness:*` 를 **직접** 호출해도 적용 | `/minmos-harness:init` 의 오버레이 설치 단계 |

오버레이는 베이스의 Phase 번호에 의존하지 않는다. **앵커(Phase 제목)** 로 삽입·치환 위치를 지정하므로, be-harness 가 Phase를 추가해도 깨지지 않는다.

| 오버레이 | 얹는 내용 |
|---------|----------|
| `overlay/common.md` | Pre-flight 추가(`secret/.env` · Apidog MCP · PostgreSQL MCP), 로컬 DB 전용 원칙 |
| `overlay/start-workflow.md` | `Phase 1` 직후 **E2E 메인 플로우 수집** / `Phase 8` 직후 **Codex 품질 리뷰** / `Phase 9` → **Apidog 동기화** 치환 / Codex 실패 폴백 기록 (`SKIPPED:CODEX_*` — 리뷰어는 베이스 `codexMode` none/mix/max를 따름) |
| `overlay/e2e-test.md` | 프로토콜 분류(REST/gRPC/MIXED), gRPC 환경, status code 정합성, DB 시드·정리 |
| `overlay/e2e-test-loop.md` | 환경 probe 보강 |
| `overlay/convention-check.md` | 기본 컨벤션에 `pagenation` + Post-Math 컨벤션 추가 |
| `overlay/default-conventions.md` | Post-Math 고유 컨벤션 병합 |

## 스킬 목록

### 워크플로우 (오버레이 위임)

| 스킬 | 호출 | 설명 |
|------|------|------|
| **start-workflow** | `/minmos-harness:start-workflow` | `be-harness:start-workflow` + minmos 오버레이. 절차는 be-harness 가 정의 |

`/common:start-workflow` 로 진입하면 도메인 판정 후 이 스킬이 자동 선택된다 (오버레이 감지).

### 세팅 / 진단

| 스킬 | 호출 | 설명 |
|------|------|------|
| **init** | `/minmos-harness:init` | MCP·환경 변수·컨벤션·오버레이(경로 B) 한 번에 세팅 |
| **doctor** | `/minmos-harness:doctor` | 의존성·MCP·오버레이 적용 상태 진단 (필수/선택 분류) |

### Post-Math 고유 기능

| 스킬 | 호출 | 설명 |
|------|------|------|
| **apidog-schema-gen** | `/minmos-harness:apidog-schema-gen` | Apidog OAS에서 flat JSON 스키마 추출 + 코드 교차 검증. Push 시 엔드포인트 status(`x-apidog-status`)를 함께 기입하며, 삭제 불가한 API 는 `deprecated` push 로 대체 (`--status`) |
| **e2e-apidog-schema-gen** | `/minmos-harness:e2e-apidog-schema-gen` | E2E 실측 결과 기반 Apidog 응답 케이스 추가 + 스키마 보정. 전 케이스 통과 시 status `tested`, 실패 시 `testing` 으로 push (릴리즈·지원중단 엔드포인트는 다운그레이드하지 않음) |
| **pagenation** | `/minmos-harness:pagenation` | 커서 기반 페이지네이션 구현 컨벤션 |

### 글쓰기

초안만 출력한다. 전송하거나 게시하지 않는다.

| 스킬 | 호출 | 설명 |
|------|------|------|
| **write-momin-slack** | `/minmos-harness:write-momin-slack` | 업무 공유, 스레드 답변, DM, 블로그 공유 문구 |
| **write-momin-blog** | `/minmos-harness:write-momin-blog` | Velog 기술 설명, 의견, 개발 공부 조언 |

```
/minmos-harness:write-momin-slack dev에만 적용, 오늘 4시 전 재확인 요청
/minmos-harness:write-momin-blog 이 초안 자연스럽게 다듬어줘: ...
이 Slack 메모로 블로그 글 쓰고 팀에 공유할 문구도 줘      # 본문과 메시지를 따로 쓴다
```

### 에이전트

| 에이전트 | 설명 |
|---------|------|
| **workflow-doc-sync** | E2E 테스트 결과 기반 Apidog 스키마 동기화 (start-workflow Phase 9 치환에서 자동 호출) |

그 외 `scope-reviewer`, `workflow-implementer`, `workflow-pr`, `code-verifier` 는 [`be-harness`](../be-harness/README.md) 의 것을 사용한다.

## 의존성 상태 mod (Claude Code 전용)

세션 시작 8초 뒤 가벼운 점검을 한 번 한다. 실행·쿼리·네트워크 호출은 하지 않는다.

| 항목 | 점검 |
|------|------|
| `APIDOG_ACCESS_TOKEN` · `APIDOG_PROJECT_ID` | 설정 여부만 (값은 표시하지 않음). 선택 항목이라 경고 수·toast 에 넣지 않음 |
| `secret/.env` · `.conventions.json` | 존재 |
| Apidog MCP · PostgreSQL MCP | 세션 도구 목록에 이름이 있는지 |

- status line: `minmos: ✓` 또는 `minmos: ⚠n`. 누락이 있으면 toast 1회.
- `/minmos-status` → pane: 항목별 OK/WARN, "다시 점검" 버튼.
- 정밀 진단(MCP 실제 쿼리·빌드·Codex)은 `/minmos-harness:doctor` 가 정본이다.

## 워크플로우

### 전체 자동화 (`/minmos-harness:start-workflow`)

be-harness Phase 구성에 오버레이 델타가 얹힌 실행 흐름:

```
Pre-flight: profile 점검 (be) + .env / Apidog MCP / PostgreSQL MCP (오버레이)
Phase 1 : Spec 정리 (Plan 모드)
Phase 1+: E2E 메인 플로우 수집                          ← 오버레이 삽입
Phase 2 : 티어 선언 확인 (--tier · 작업 난이도 — 산정·판정은 Phase 4.1 끝)
Phase 3 : 실행 전략 판정 (sequential / parallel-slices / fullstack)
Phase 4 : Plan 작성 → 난이도·티어 판정 → Plan 리뷰 1회  (Codex 실패 시 Claude 에이전트 대체 + 기록 ← 오버레이, quick은 SKIP)
Phase 5 : 브랜치 + 상태 파일 + implementation-notes + 회귀 baseline → 자율 실행 시작
Phase 6~10: 자율 실행 (묻지 않고 완주)
  6 TDD 구현 → 7 빌드 체크 → 8 품질 루프(E2E 포함 — light는 축소·smoke, quick은 E2E 없음)
  8+ Codex 품질 리뷰 (quick SKIP)                       ← 오버레이 삽입
  9 Apidog 문서 동기화 (workflow-doc-sync — quick은 Phase 12 결정으로 이연) ← 오버레이 치환
  10 PR
Phase 12: 최종 보고 (quick 이연 문서 동기화 결정 ← 오버레이 삽입) → md Workflow Report 아카이브 (workflow_archive.py)
```

### 풀스택 (`/common:start-workflow --fs`)

화면과 API가 함께 바뀌면 common 의 풀스택 경로를 쓴다. 계약 확정 → FE/BE 병렬 구현 → 통합 검증 → 단일 PR.

### 수동 실행 (개별 스킬)

```
/common:ready-for-impl                 # 1. 작업 정의 (인터뷰로 Spec 작성)
  ↓ (구현)
/be-harness:simplify-loop              # 2. 4관점 리뷰 기반 단순화
  ↓
/be-harness:convention-check           # 3. 컨벤션 검사
  ↓
/be-harness:e2e-test-loop              # 4. E2E + 수정 반복 + 자기 점검 리포트
  ↓
/minmos-harness:e2e-apidog-schema-gen  # 5. Apidog 동기화
  ↓
/common:commit-pr                      # 6. PR
```

## 마이그레이션 (v1.x → v2)

| 이전 (v1.x) | 현재 (v2) |
|------------|----------|
| `/minmos-harness:start-workflow-mm` | `/minmos-harness:start-workflow` |
| `/minmos-harness:start-workflow-fs` | `/common:start-workflow --fs` |
| `/minmos-harness:request-mm` | 삭제 — `/common:ready-for-impl` 또는 start-workflow Phase 1 의 직접 정리 |
| `/minmos-harness:e2e-test-mm` | `/be-harness:e2e-test` (+ `overlay/e2e-test.md`) |
| `/minmos-harness:e2e-test-loop-mm` | `/be-harness:e2e-test-loop` (+ `overlay/e2e-test-loop.md`) |
| `/minmos-harness:convention-check-mm` | `/be-harness:convention-check` (+ `overlay/convention-check.md`) |
| `/minmos-harness:default-conventions-mm` | `/be-harness:default-conventions` (+ `overlay/default-conventions.md`) |
| `/minmos-harness:simplify-loop-mm` | `/be-harness:simplify-loop` (4관점 루프가 be-harness 로 승격됨) |
| `/minmos-harness:minmo-init-mm` | `/minmos-harness:init` |
| `/minmos-harness:minmo-doctor-mm` | `/minmos-harness:doctor` |
| `/minmos-harness:apidog-schema-gen-mm` | `/minmos-harness:apidog-schema-gen` |
| `/minmos-harness:e2e-apidog-schema-gen-mm` | `/minmos-harness:e2e-apidog-schema-gen` |
| `/minmos-harness:db-gen-committed-mm` | 삭제 — `/db-tools:db-gen` 을 직접 쓴다 |
| `/minmos-harness:pagenation-mm` | `/minmos-harness:pagenation` |

**기능 손실은 없다.** 삭제된 스킬의 Post-Math 특화 절차는 `overlay/references/` 로 이관되었고, 범용 절차(4관점 simplify 루프, E2E 자기 점검 md 리포트, Implementation Notes)는 be-harness 베이스로 승격되어 be-harness 단독 사용자도 쓸 수 있게 되었다.

**해야 할 일**: `be-harness` 를 설치하고 `/minmos-harness:init` 을 다시 실행한다. `/be-harness:*` 를 직접 호출한다면 오버레이 설치 단계(경로 B)에서 "설치"를 선택한다.

### v2 → v3 (2026-12-08)

| 이전 (v2) | 현재 (v3) |
|------------|----------|
| `/minmos-harness:api-share-note` | 삭제 — 대체 없음 |
| `/minmos-harness:db-gen-committed` | 삭제 — `db-tools` 플러그인의 `db-gen` 을 직접 쓴다 |
| `overlay/request.md` | 삭제 — start-workflow Phase 1 이 Spec 을 직접 정리한다 |
| `start-workflow --analyze` · `--verify` · `--reflect` | 삭제 |

**해야 할 일**: be-harness 2.0.0, common 0.32.0 과 같이 올린다. `/minmos-harness:init` 을 다시 실행해 프로젝트에 복사한 오버레이를 갱신한다. 근거와 전체 목록은 [루트 README](../README.md) 의 2026-12-08 변경 이력에 있다.
