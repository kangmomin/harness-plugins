# 검증 결과 계약 v1

`assets/workflow_results.py`가 검증하는 JSON이 결과의 정본이다. Markdown의 Phase 번호·문장·첫 회귀 건수를 다시 파싱해 최종 성공을 만들지 않는다. 기존 Markdown만 입력한 아카이브는 `DEGRADED` 호환 출력이다.

상위 실행은 `{RESULTS_FILE}={RUN_DIR}/verification-results.json`을 사용한다. 독립 E2E 루프는 `{E2E_RUN_DIR}/e2e-results.json`을 사용하고, 상위 RUN_ID가 있으면 승계한다. 단독 루프는 E2E_LOCK_TOKEN을 RUN_ID로 사용한다. 파일은 저장소 밖 실행 디렉터리에 둔다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_results.py" init \
  --out "{RESULTS_FILE}" --run-id "{RUN_ID}" --domain "{be|fe|fs}" --mode "{build|analyze|verify}" --cwd "{CWD}"
```

오케스트레이터만 JSON을 순서대로 갱신한다. 하위 에이전트는 자기 결과 객체를 반환하고 공유 파일에 직접 쓰지 않는다. 기존 events/fixes를 덮거나 삭제하지 않는다. 검증 직전·직후 `tree --cwd "{CWD}"` 결과가 같아야 해당 실행의 `tested_tree`로 기록한다. 수정되면 새 iteration으로 재검증한다. head와 content_sha256은 실제 명령으로 얻으며 임의 값으로 채우지 않는다. v2 지문은 HEAD/index/비무시 untracked에서 찾은 실제 존재 파일의 경로·내용·실행 비트·symlink 대상을 해시한다. staging·내용 동일 commit은 파일 지문을 바꾸지 않고 textconv·index 최적화 플래그도 내용을 숨기지 못한다. 초기화된 submodule은 자식 HEAD와 실제 내용을 포함한다. 미초기화 submodule·부모 symlink·특수 파일은 명시 오류이며 검증 성공으로 기록하지 않는다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_results.py" record "{RESULTS_FILE}" --run-id "{RUN_ID}" \
  --event '{EVENT_JSON}' [--event …] [--tree-cwd "{CWD}" [--include-head]] [--terminal-state "{STATE}"]
```

`record`는 events 추가, 루트 `tested_tree` 갱신(`--tree-cwd`: 그 시점의 실제 `tree` 결과), 루트 `terminal_state` 변경을 한 번에 검증한 뒤 원자 교체한다. 검증·쓰기에 실패(exit 2)하면 원본은 바뀌지 않는다. 이 세 필드는 직접 편집하거나 임시 헬퍼로 쓰지 않고, 호출은 하나씩 순서대로 한다. `--event`는 JSON 객체 1건이며 `-`면 stdin에서 읽는다. event의 `tested_tree`는 위 규칙대로 검증 직전·직후의 실제 `tree` 출력이다. exit 0은 기록 성공일 뿐 검증 통과나 마감 승인이 아니며, test-summary·check-scope·check-current 등 기존 게이트는 그대로 적용된다. targets·cases·fixes·e2e 요약은 기존대로 오케스트레이터가 갱신하고 `validate`로 확인한다.

## 필드

| 위치 | 필수 값 |
|------|---------|
| 루트 | `schema_version:1`, `run_id`, `domain:be/fe/fs`, `mode:build/analyze/verify`, `terminal_state`, `tested_tree`, `targets:[]`, `cases:[]`, `events:[]`, `fixes:[]` |
| tested_tree | `head`, `content_sha256`, `fingerprint_version:2`, `head_sensitive:boolean` — `tree` 출력 그대로. 구 지문은 읽기 호환만 유지 |
| target | `target_id`, `protocol:HTTP/GRPC/BROWSER/기타`, `operation`, `supported:boolean`. false면 `reason` |
| case | `case_id`, `target_id`, `category`, `name` — 실행 중 ID 불변; FS는 BE/FE 접두사로 충돌 방지 |
| event 공통 | `domain`, `kind`, `phase`, `iteration`(1부터), `verdict`, `terminal_state`, `tested_tree` |
| event kind | `unit`, `integration`, `e2e`, `readback`, `scope`, `lint`, `typecheck`, `build`, `pr` |
| event verdict | `PASS`, `WARN`, `FAIL`, `INCONCLUSIVE`, `PARTIAL`, `SKIPPED` |
| unit/integration event | `regression_count` 필수. `case_id`는 없음/null |
| e2e event | `case_id`, `protocol`, `request`, `expected`, `actual`, `server_contact:boolean`, `client_error:boolean` |
| BROWSER event | FE 전용. `runner:playwright/cypress`, `test_id`(파일·프로젝트·전체 테스트명), `outcome:passed/failed/skipped/interrupted/flaky/timedOut` |
| GRPC event | `streaming:unary/server/client/bidi`, `deadline`, `status_origin:server/client/unknown/none`, 관측 `observed_status`; server 기원 증거가 있을 때만 `server_status`; 그 외 `reason`에 미호출/지원 범위를 기록 |
| fix | `domain`, `phase`, `iteration`, `case_id`, `cause`, `change`, `attribution`, `rebuild` |
| e2e 요약 | `e2e:{level:smoke/full,main_flow,unresolved:[],uncovered:[],smoke_omitted:[],stop_reason}` — 세 목록은 문자열 배열 |

HTTP operation은 `GET /healthz`처럼 method+경로다. GRPC operation은 `package.Service/Method`다. 미지원 RPC도 targets/cases에 남기고 supported:false와 사유를 기록한다. 호출하지 않은 대상은 PASS 사례가 없더라도 분모에서 제거하지 않는다.

BROWSER operation은 검증할 화면 동작이다. FE와 풀스택의 `domain:fe` 이벤트에서만 쓴다. `request`는 조작, `expected`는 기대 UI, `actual`은 관측 UI다. 테스트별 러너 출력으로 정확한 ID의 `passed`를 확인하고 `client_error:false`일 때만 PASS다. 모킹이나 화면 내부 동작은 `server_contact:false`로 기록한다. 브라우저 통과로 서버 API 통과를 대신하지 않는다. 결과가 요약뿐이면 PASS를 기록하지 않는다.

이벤트 키는 `(domain, kind, case_id, iteration)`이다. 같은 키의 중복·서로 다른 결과는 거부한다. fix는 해당 phase·iteration·case_id의 **FAIL**에만 연결한다. 모든 케이스를 기록한 뒤 fix를 추가해도 귀속은 같다. 최종 결과는 각 `(domain,kind,case_id)`의 가장 큰 iteration에서 판정·회귀 수를 함께 선택한다. unit과 integration은 phase나 iteration을 바꿔 서로 대신 기록하지 않는다. 두 suite의 최신 판정·회귀 수를 함께 소비하며 Read-back WARN은 테스트 판정을 대체하지 않는다.

PASS는 event terminal_state:DONE과 일치해야 한다. HTTP·GRPC의 E2E PASS에는 실제 서버 호출 증거가 필요하다. `client_error`는 서버 호출 전 요청 구성/파싱 오류를 뜻한다. 호출 후 로컬 deadline은 server_contact:true일 수 있지만 status_origin:client이며 server_status는 null이다. `grpcurl` JSON 파싱 오류는 client_error:true/server_contact:false이며 서버 validation 통과로 바꾸지 않는다. 완료된 실행의 마지막 PASS가 다른 tested_tree를 가리키면 거부한다.

## 소비와 마감

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_results.py" validate "{RESULTS_FILE}" --run-id "{RUN_ID}"
```

각 검증 완료 후 이 검사를 수행한다. 오류는 기록을 고쳐 해결하거나 `BLOCKED:RESULT_CONTRACT`로 보고한다. 기존 실패를 지워 검사를 통과시키지 않는다. 최종 보고 시점의 본문 표도 이 결과 객체에서 작성한다.

E2E renderer의 입력은 E2E 결과 JSON이며 `--run-id`, `--level`, `--status`가 기록과 같아야 한다. 전체 아카이브에는 `--results "{RESULTS_FILE}"`을 전달한다. 아카이브는 미완료 결과를 DONE으로 바꾸지 않으며, 같은 RUN_ID의 재시도는 저장된 `archive_status`와 진단을 유지한다. 이후 수정이 필요하면 live 결과를 계속 보존하고 필수 검증을 마친 뒤 아카이브한다.

스크립트가 실패하면 기존 원문·JSON의 경로와 실패 이유를 그대로 보고하고 보관한다. 예상 영구 경로로 `cp`, `cat >`, replace 폴백을 수행하지 않는다. 미지원 원자 생성 API에서도 기존 보고서를 덮지 않는다. `.workflow-archive.lock`은 프로세스 종료로 해제되는 협력 잠금 파일이며 삭제해 잠금을 풀지 않는다.

`check-current FILE --run-id ID --cwd DIR [--require KIND …]`는 RUNNING 상태에서도 최신 이벤트와 현재 tested tree의 일치를 검사한다. PR 직전의 freshness gate이며 기존 verdict/필수 케이스 정책을 대체하지 않는다. 코드 수정 후 과거 PASS의 tree만 바꾸지 말고 새 검증 이벤트를 기록한다.

BE·FE Build의 반영 전 검사에는 `--gate-tests`를 추가한다. [테스트 계획](review-config.md)의 `required_tests` 각 항목과 기존 비테스트 필수 종류마다 `--require KIND`를 준다. 필수 suite는 SKIP으로 통과할 수 없다. E2E가 필수면 선언한 target_id·case_id 전부에 실행 근거와 최종 PASS가 있어야 한다. 요약에 미해결·미검증 항목이 남으면 중단한다. BE는 보고서와 동일하게 수정 기록 없는 실패 후 통과와 선행 판정이 불확정인 단순 재시도를 인정하지 않는다. 실패하면 exit 2이며 미완료 검사를 기록하고 push와 PR을 보류한다. 루프 종료 상태, scope와 기존 검증 조건도 따로 확인한다.

## 내용 지문과 테스트 합산

`check-current`와 완료 PASS 검사는 같은 `same_tree` 규칙을 쓴다. v2끼리 내용이 같고 양쪽 모두 head_sensitive:false면 HEAD가 바뀌어도 원래 이벤트를 보존해 재사용한다. Git HEAD를 읽는 명령이나 의존 여부가 미확인인 검증은 기록 전 `tree --include-head`로 head_sensitive:true를 남긴다. 기록된 true는 현재 호출의 기본 false로 약화되지 않는다. 구 지문은 v2와 동등하게 해석하지 않으며 새로 검증한다. 현재 실행 트리의 루트 tested_tree는 실제 `tree` 출력으로 갱신하되 과거 event의 지문을 덮지 않는다.

`test-summary FILE --run-id ID [--require unit] [--require integration]`의 JSON `verdict`와 `regression_count`가 품질 루프의 테스트 합산 결과다. 명령 exit 0은 요약 성공이며 테스트 PASS를 뜻하지 않는다. integration 명령이 설정된 실행은 integration을 필수로 요구한다. 누락·미완료·판정 불가·어느 suite의 실패도 unit 재실행이나 TDD SKIP으로 지우지 않는다. 명령이 없는 suite만 기존 근거로 SKIPPED를 기록하고, SKIPPED의 regression_count:0은 미실행 표기이며 통과 증거가 아니다.

## Scope 이벤트와 독립 근거

`kind:scope`는 [review-evidence.md](review-evidence.md)의 BE 8.4 결과다. schema_version:1의 선택적 확장이며 구 이벤트 읽기는 유지한다. 새 Build의 마감에는 scope가 필수다. `iteration`은 리뷰 시도 번호, `ql_iteration`은 QL 회차이며 `review_id`, `review_stage:initial/followup`, `evidence_complete:boolean`, `missing_evidence:문자열 배열`, `scope`를 기록한다.

`scope`는 artifact(절대 경로), artifact_sha256(scope.json 파일 SHA-256), root, start_sha, content_sha256이며 수집 실패는 null로 기록한다. evidence_complete는 누락 배열이 비었을 때만 true이고, true에는 유효 scope가 필요하다. PASS+누락은 validator가 거부한다. 실패한 테스트 로그가 있다는 이유로 근거를 false로 만들지 않으며 코드 판정/테스트 실패를 유지한다.

`check-scope FILE --run-id ID --scope CURRENT_SCOPE_JSON --domain be`는 최신 scope의 근거 완료·PASS/WARN·DONE, 보존 manifest/diff 바이트 해시와 현재 root/start_sha/content_sha256를 검사한다. 수집 명령의 exit 0을 확인한 새 artifact만 넘긴다. index-only 변경은 tested_tree와 독립적으로 stale이다. 실패 exit 2는 BLOCKED:REVIEW_SCOPE이며 원격 반영하지 않는다. check-current는 기존 freshness 정책 그대로이고 --require scope 및 다른 필수 kind를 함께 확인한다.

첫 결과를 덮지 않고 후속 시도를 append한다. finding 처분은 기존 상태의 Review Findings 표에 남기며 E2E 전용 fixes에 넣지 않는다. 아카이브는 최신 scope 근거 완료·누락을 출력하고 상태 전문에서 첫/보완·처분 이력을 보존한다.
