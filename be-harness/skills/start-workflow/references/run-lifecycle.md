> 이 문서는 start-workflow의 Pre-flight와 재개 시 항상 읽는다. 소속 플러그인의 assets/workflow_run.py가 경로 생성·검증의 정본이다.

# 실행 경로와 재개

진입 검사 직후, Codex 설정 resolve·첫 dispatch보다 먼저 실행 경로를 확정한다.
`{RUN_MODE}`는 BE `be`, FE `fe`, 풀스택 `fs`다.

## 신규 실행

새 작업은 이전 상태 파일의 존재와 무관하게 항상 새 실행을 만든다. Plan 모드 진입 전 임시 운영 메타데이터만 생성하며, 소스·브랜치·상태 본문은 기존 승인 시점을 따른다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_run.py" create --cwd "{CWD}" --mode "{RUN_MODE}"
```

JSON 출력의 `CWD`, `RUN_ID`, `RUN_DIR`, `STATE_FILE`, `IMPL_NOTES`, `WORK_REPORT`, `RESULTS_FILE`, `OWNED_FILES`, `REPORT_DIR` 절대 경로를 이번 실행의 유일한 값으로 보관한다. `{RUN_DIR}/run.json`은 변경하지 않는다. 경로를 셸 코드로 eval하지 않는다.
위치는 helper가 `--mode`로 profile `reportDir`를 직접 읽어 정한다 (비면 `REPORT_DIR` = `<doc root>/<project>/`, `<doc root>` = `$WORK_LOG_ROOT` → `~/.harness-plugin/work-log/docs`). 문서는 profile 값을 읽거나 넘기지 않는다.
출력 `warnings`(예: 경로가 working tree 안, 느슨한 권한)는 사용자에게 그대로 고지한다. 경로·profile·git 오류는 exit 1 `BLOCKED:STORE_CONFIG`(stderr 1줄)이며 다른 위치로 대체하지 않고 원인을 고지한 뒤 중단한다.
첫 검증 전에 같은 디렉터리의 [result-contract.md](result-contract.md)를 읽고 RESULTS_FILE을 초기화한다. 모든 하위 에이전트/스킬에 필요한 실제 경로를 전달한다. baseline·iteration 로그도 `{RUN_DIR}` 아래에 저장한다. 격리 Read-back에는 이 경로를 전달하지 않는다.

## 명시적 재개

`## Flags`의 `HOST`는 최초 실행 환경이다. Claude Code에서 새로 시작하면 `claude`, Codex에서 시작하면 `codex`를 저장한다. 과거 상태에 이 키가 없으면 `claude`로 본다. 세션을 옮길 때는 이전 쓰기 작업을 먼저 종료하고 같은 작업 트리의 절대 상태 경로를 전달한다. 경로가 같아도 두 호스트에서 동시 실행하지 않는다.

다른 호스트에서 받았거나 최초 HOST가 codex이면 아래 명령을 먼저 사용한다. `{HOST}`는 작업을 받는 `claude` 또는 `codex`다.

```bash
python3 -I -B "{PLUGIN_ROOT}/skills/start-workflow/assets/workflow_run.py" handoff --host "{HOST}" --cwd "{CWD}" --state "{STATE_FILE}"
```

이 명령은 resume 검증을 포함한다. 성공하면 `route_input`과 실제 설치 목록으로 진입 검사를 다시 수행한다. 인계가 끝나도 run.json·HOST·START_SHA·전송 상한·이전 검증 기록을 바꾸지 않는다. 원래 호스트의 기본 검토는 현재 호스트가 수행하고, 사용자 지정 외부 검토는 권한과 실제 사용 가능 여부를 확인한다. `CODEX: none`은 Claude의 외부 위임이 꺼졌다는 뜻이다. Codex에서 온 작업은 위임 설정 질문이나 profile 저장을 반복하지 않는다. 승격할 때 최초 티어보다 낮출 수 없으며 `verification.plans`가 있으면 해당 티어와 도메인의 필수 검증을 모두 보존한다.

`writers/<호출ID>.json`에는 `writer-safety.md`의 `receipt`와 호스트 조회로 얻은 `evidence`를 한 객체로 둔다. 종료가 확인되기 전에는 evidence를 만들지 않는다. 차단되면 원래 세션에서 종료·범위·결과를 확인하고 근거를 보완한다. writer 이력 삭제로 우회하지 않는다. 사용자 승인과 미완료 단계, 테스트 계획이 불명확하면 결과를 만들기 전에 원본 근거를 확인한다.

`--resume {STATE_FILE의 절대 경로}` 또는 현재 미완료 실행의 계속 요청에 대해 보관 중인 절대 경로가 있을 때만 재개한다. 새 작업 요청을 재개로 해석하거나 `/tmp`를 스캔해 임의 상태를 고르지 않는다.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/start-workflow/assets/workflow_run.py" resume --cwd "{CWD}" --mode "{RUN_MODE}" --state "{STATE_FILE}"
```

resume은 `run.json`에 기록된 `REPORT_DIR`을 반환한다 (기록이 없는 옛 run은 계산한 값과 `warnings`). 옛 run을 새 위치로 옮기지 않는다.
검증 성공 뒤에만 상태의 Flags·Codex Runtime을 재사용하고 기록된 미완료 Phase부터 계속한다. 상태/노트를 새 템플릿으로 덮어쓰지 않는다.
상태 생성 전 중단·경로 분실·구 전역 상태·불일치는 `BLOCKED:RUN_MISMATCH`로 고지하고 해당 상태를 실행하지 않는다. 새 작업은 create로 시작한다. 스크립트 실패 시 전역 경로로 폴백하지 않는다.

## 마감

인계한 Build에서는 두 호스트 모두 반영 전에 `workflow_run.py gate --host "{HOST}" --cwd "{CWD}" --state "{STATE_FILE}"`를 실행한다. 저장한 각 도메인의 Test Plan과 실제 Git 범위, 최신 결과를 대조한다. 설정 누락, 실행 종료, 불일치, 실패는 exit 2다. 구 버전 계획에 `required`가 없으면 승인한 당시 설정과 티어로 test-plan을 복원한다. 진입 시 가진 전송 상한과 문서화된 추가 검사·사용자 권한도 확인한다.

최종 승인 수정의 검증·commit/push 결과까지 반영한 뒤 상태를 마감하고 아카이브한다. 미해결 BLOCKED/FAIL을 DONE으로 바꾸지 않는다.
기본은 실행 디렉토리를 보관한다. 정리 요청 시 서버/세션 종료를 확인하고 검증된 이번 `{RUN_DIR}`만 삭제한다. 완료된 실행의 상태는 새 작업에 재사용하지 않는다.

품질·리뷰·Read-back의 범위는 `scope-contract.md`를 따른다.

인계 시 [작업 계약과 실행 원칙](execution-policy.md)의 대상·최신 결정·미완료·승인 근거를 전달한다. Spec 안에 기록한다. 다른 worktree/도메인의 새 실행은 source RUN을 인계 근거로만 남기며 기존 RUN의 경로를 변경해 재사용하지 않는다.
