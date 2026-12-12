---
name: start-workflow
description: "Codex에서 BE·FE·풀스택 작업을 계획하고 구현·검증한다. 하네스 시작·재개, --analyze, --verify, --mm, --hd에 사용한다."
---

# 개발 워크플로우

1. 이 SKILL.md가 설치된 디렉터리에서 두 단계 위의 절대 경로가 `{HARNESS_ROOT}`다. [실행 규칙](../../references/host.md)과 [단계별 절차](../../references/workflow.md)를 읽는다. Codex 세션이 작업을 진행한다.
2. 사용자 입력을 인자 배열로 보존한다. `--be`, `--fe`, `--fs`, `--mm`, `--hd` 중 하나가 있으면 그 경로를 쓴다. 없으면 요청과 코드 변경 범위로 `be`, `fe`, `fs`를 정해 `--domain`으로 전달한다. 판단 근거가 없으면 확인한다. `--analyze`, `--verify`는 BE 전용이다.
3. 새 작업은 `python -X utf8 -I -B "{HARNESS_ROOT}/tools/workflow.py" plan --cwd "{CWD}" --domain be -- --be`처럼 실행한다. 예시의 도메인과 `--` 뒤 인자를 실제 입력으로 교체한다. `--resume`은 이름을 바꾸거나 복사하지 않은 절대 상태 경로를 받아 `resume --cwd "{CWD}" --state "{STATE_FILE}"`을 먼저 실행한다. 새 실행을 생성하지 않는다.
4. 반환한 경로의 업무 지침과 프로젝트 규칙을 확인하고, 계획 승인 후 상태 파일을 만든다. 승인된 범위 내에서 구현·검증·보고한다. 보류된 검사를 통과 처리하지 않는다. 전송 전에는 단계별 절차의 gate와 권한 확인을 모두 수행한다.

`--codex`와 `--codex-models`는 Claude에서 위임할 때 쓰는 옵션이다. Codex 단독 실행에는 필요하지 않다. 사용자가 다른 하네스에서 이어서 작업하겠다고 하면 실행 ID와 `STATE_FILE` 절대 경로, 남은 작업을 알려 준다.
