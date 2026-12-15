# 계획, 구현, 검증, 인계

아래 명령에서 `{CLI}`는 `{HARNESS_ROOT}/tools/workflow.py`다. `{A}`는 `{HARNESS_ROOT}/modules/common/skills/start-workflow/assets`다. `{CWD}`는 실제 작업 저장소 루트다. 모든 명령은 종료 코드와 JSON을 함께 확인한다. 실패하면 사유를 기록하고 같은 실패를 덮는 새 실행을 만들지 않는다.

## 1. 진입

`plan`은 읽기 전용이다. 사용자 요청에서 뽑은 워크플로우 인자는 `--` 뒤에 원래 순서로 준다. 예시는 FE 경로다.

```text
python -X utf8 -I -B "{CLI}" plan --cwd "{CWD}" -- --fe --tier light
```

- `route.guide`의 `execution-policy.md`, `entry-contract.md`, `run-lifecycle.md`, `result-contract.md`를 읽는다. `route.dispatch`는 로컬 절차 경로다. 도메인별 품질·TDD·승인·마감 조건은 해당 절차를 사용한다. 호스트 호출, 경로 생성과 재개는 이 문서가 담당한다. `route.overlay_sources`가 있으면 프로젝트 규칙과 델타를 한 번씩 읽고 base 위에 적용한다.
- BE와 FE는 변경 범위·판정 기준·추적 ID·완료 조건을 Spec에 고정한다. `references/verification-tier.md`와 위험 근거로 유효 티어를 결정한다. `--tier`는 요청자의 선언이다. 실행 티어는 `--effective-tier`로 명시한다. 생략하면 standard다. 검토 깊이와 티어 승격 조건을 지킨다.
- FS는 `route.guide/fullstack.md`와 `contract-templates.md`에 따라 Feature Matrix와 API 계약, 양쪽 Plan을 합친다. standard로 고정한다. `workflow_policy.py overlays`의 selected에는 `route.fullstack_overlays`만 전달하고 `route.overlay_roots`에서 소스를 확인한다. 빈 목록은 선택 없음이다. 구버전에서 null이면 기존 실행의 훅 기록으로 복원한다. 필수 훅의 실패를 숨기지 않는다. 서로 다른 저장소는 각각 실행하고 상대 실행 ID와 계약을 연결한다.
- Analyze와 Verify는 BE `analyze-verify-modes.md`를 따른다. 범위만 확정하고 구현·브랜치·원격 전송 단계는 수행하지 않는다. Verify는 첫 명령 전에 저장한 명령 스냅샷을 사용한다. 소스 변경은 별도 작업이다.

## 2. 시작과 재개

새 Build는 승인된 브랜치와 작업 트리에서 구현 직전에 시작한다. 승인 범위·계획·미결 결정을 임시 UTF-8 Markdown에 기록한다. Build에는 비어 있지 않은 `## Spec`과 `## Plan`, Analyze·Verify에는 `## Scope`가 필요하다. 예약 헤더인 Run, Flags, Remaining Phases, Test Plan, Codex Runtime을 넣지 않는다. 템플릿의 나머지 도메인별 항목은 필요에 따라 함께 작성한다. 상태·로그를 소스 트리 안에 두지 않는다.

```text
python -X utf8 -I -B "{CLI}" start --cwd "{CWD}" --context "{CONTEXT_FILE}" --effective-tier light -- --fe --tier light
python -X utf8 -I -B "{CLI}" resume --cwd "{CWD}" --state "{STATE_FILE}"
```

두 번째 명령은 명시적 재개 요청에만 사용한다. 새 실행은 `run.STATE_FILE`과 `run.RESULTS_FILE`을 이미 생성했다. 초기화를 반복하지 않는다. 상태·근거 파일을 공유하는 다른 호스트가 있으면 이전 작업을 먼저 종료한다. 재개는 원래 실행 ID·경로·저장된 정책을 사용한다. `remaining`의 첫 미완료 단계부터 진행한다. 티어 승격 시 Flags의 TIER와 사유·필수 검증을 함께 갱신한다. 일시 중단 시 현재 단계와 미완료 항목을 남긴다.

## 3. 실행과 검증

1. `profiles`와 `tests`에서 명령 출처·검증 대상을 확인한다. 실제 명령은 해당 모듈 `skills/config/assets/profile.py resolve --domain be|fe --cwd "{CWD}"`의 commands를 쓴다. Verify 재개는 `run.VERIFY_COMMANDS.commands`를 쓴다. 프로젝트 명령의 역할과 환경을 확인하고 신뢰할 수 있는 명령만 실행한다.
2. Build는 승인된 TDD·티어 조건에 맞춰 baseline, Red, 최소 구현, Green 순으로 진행한다. 테스트별 ID로 기존 실패와 회귀를 나눈다. `e2e_skip`이면 중간 E2E·리셋·락도 생략한다. 구현한 파일만 `OWNED_FILES`에 합친다. 수정 뒤에는 검증과 리뷰를 갱신한다.
3. BE는 7~9단계 빌드·품질·문서, FE는 6~8단계 빌드·품질·컴포넌트·접근성, FS는 양쪽 품질과 통합 검증을 수행한다. `scope-contract.md`와 `review-evidence.md`에 따라 `workflow_scope.py`로 패치를 보존하고 독립 검토의 수락 근거를 남긴다. 검증 전후 `workflow_results.py tree`의 결과가 같은지 확인하고 실제 결과만 `record`로 추가한다. 실패·재시도 이력은 유지한다.
4. 각 단계의 완료 사실, 파일 경로, 승인과 결정 근거를 상태 파일에 갱신한다. 완료한 단계만 Remaining Phases에서 제거한다. 실행 상태가 RUNNING인 Build의 전송 결정 직전에 다음을 실행한다.

```text
python -X utf8 -I -B "{CLI}" gate --cwd "{CWD}" --state "{STATE_FILE}"
```

gate는 검증 대상·현재 내용·리뷰 근거를 대조한다. FS에서는 추가로 `workflow_policy.py compare`와 `fullstack`에서 양쪽 구현·계약·훅·최신성 판정을 통과해야 한다. 누락·실패·근거 부족이면 원격 반영을 보류하고 막힌 이유를 보고한다. 과거 실행에 저장한 Test Plan이 없으면 승인 당시 설정으로 복원한 뒤 검증하고 임의로 필수 항목을 줄이지 않는다.

## 4. 마감

`publish_policy`는 상한이다. none은 산출물만, local은 로컬 커밋까지, push는 push까지, pr은 Draft PR까지 허용한다. 정책만으로 사용자 승인을 추론하지 않는다. 변경이 있으면 필요한 검증을 다시 수행한다. 마감은 `finalization.md`와 도메인별 보고 템플릿을 따른다. 성공 시에만 최종 결과를 DONE으로 기록하고 Remaining Phases를 `없음`으로 바꾼다. 중단 시 원래 실행과 근거를 보존한다. 보고서에는 실행 ID, 작업 범위, 통과·실패·생략, 남은 작업, 상태 파일 경로를 포함한다.
