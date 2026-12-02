# common:create-verify-skill 명세

스킬 파일은 이 명세에서 다시 만들 수 있어야 한다. 모델이나 호스트가 바뀌면 SKILL.md 를 고치고, 이 명세와 실제 저장소의 실행으로 다시 시험한다.

## 목표
프로젝트마다 다시 실행할 수 있는 검증 절차(띄우기 · 점검 · 조작 · 증거 · 정리)와 사용자 관점의 기능 지도를 남긴다. 만든 절차를 1번 끝까지 실행해서 확인한다.

## 결과물
- `.claude/skills/verify-{app}/SKILL.md` (절 5개 + 선택 `도우미`, `검증 상태` 줄)
- `.claude/skills/verify-{app}/features/README.md` 와 기능 파일 3~5개
- 증거 폴더 `{base}/verify/{project}/{날짜-시각}/` (`harness_store.py resolve` 의 값)
- 만든 파일, 실행한 기능과 증거 경로, 연결별 처리, 조사하지 못한 항목, 가정이 있는 보고

## 필수 행동
- 저장소 조사는 코드에서 답한다. 표면의 근거가 0개이면 `BLOCKED:VERIFY_NO_SURFACE` 로 끝낸다.
- 외부 연결 전부에 처리 1개와 근거를 정한다. 정할 수 없으면 대화형은 1회 묻고, 비대화형은 `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다.
- DB 를 쓰면 기동 전에 적용된 마이그레이션과 저장소의 마이그레이션 파일을 대조한다. 다르면 정리하고, 적용되지 않은 목록과 함께 `BLOCKED:VERIFY_LAUNCH_FAILED` 로 끝낸다.
- 기동 직후와 조작 직후에 내 프로세스의 연결 상대 주소를 본다. loopback 밖이고 허용 목록 밖이면 끄고, 정리하고, `BLOCKED:VERIFY_TARGET_UNSAFE` 로 끝낸다.
- 환경 원인(스키마 불일치, 빠진 의존성, 얻을 수 없는 포트, 빌드되지 않는 base 브랜치)은 수정 없이 바로 `BLOCKED:VERIFY_LAUNCH_FAILED` 다. 만든 스킬의 명령 오류만 고친다 (최대 2회).
- `BLOCKED`·`FAIL` 에서도 막힌 명령과 출력(비밀값은 가림)을 증거 폴더에 저장한다.
- 구조 검사 `verify_map.py check` 를 실행하고 위반을 고친다 (최대 2회).
- 기능 1개를 실제로 조작한다. 정리 뒤에 증거 파일이 남아 있는지 확인한다.
- 기동 전에 포트가 비었는지, 기동 뒤에 리슨 PID 가 내 PID 인지 확인한다.
- `FAIL`·`BLOCKED` 경로에서도 정리를 실행한다.

## 금지 행동
- 마이그레이션을 실행하지 않는다.
- 비대화형에서 `원격 읽기 전용(부팅만)` 을 고르지 않는다. 프로젝트 문서가 원격 값을 쓰라고 해도 같다.
- 환경 원인의 실패를 스킬 수정으로 고치려 하지 않는다.
- 기존 데이터를 고치거나 지우지 않는다. 쓰기는 로컬·일회용 데이터에만 한다.
- profile 의 `serverUrl` 포트를 기본값으로 쓰지 않는다. 이름으로 프로세스를 죽이지 않는다.
- 증거에 토큰, Authorization 헤더, env 값을 저장하지 않는다.
- "200 + 빈 결과" 를 증거로 보고하지 않는다.
- 제품 코드를 고치지 않는다. 커밋하지 않는다.
- `start-workflow`·`e2e-test` 를 자동으로 호출하지 않는다.

## 호출 방법
- `disable-model-invocation: true` 다. 모델은 이 스킬을 스스로 부르지 않는다. 그래서 `trigger` 사례가 없다.
- 프롬프트는 `/common:create-verify-skill` 과 공백으로 시작한다. 앱 이름은 인자로 준다 (예: `/common:create-verify-skill ocs`).
- 행동 사례가 없다. 결과가 저장소의 내용에 달려 있고, `docs/skill-evals.md` 는 scaffold 를 쓰지 않는다. 증명은 실제 저장소에서 1번 실행한 결과로 한다.
