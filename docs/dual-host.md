# Claude Code와 Codex에서 같은 하네스 쓰기

한 환경만 설치해도 된다. 두 환경을 함께 쓰면 같은 작업 트리에서 진행 중인 작업을 인계할 수 있다. Codex에서 시작한 실행은 Claude Code나 Claude 계정을 요구하지 않는다. Claude의 `--codex` 옵션은 별도로 일부 작업을 Codex에 위임한다.

## 1. 설치

Git으로 받은 저장소 루트에서 Python 3.10 이상으로 빌드한다. Windows에서는 아래의 `python`을 사용하고, POSIX에서 실행 파일 이름이 `python3`이면 그 이름으로 바꾼다. 빌드에는 외부 Python 패키지가 필요 없다.

```powershell
python -X utf8 -B scripts/build-plugins.py
```

빌드는 `dist/claude`와 `dist/codex`에 독립된 마켓플레이스를 만들고 각 폴더의 내용을 같은 이름의 ZIP에 담는다. 이미 ZIP을 받았다면 압축을 풀고 아래에서 `./dist/codex` 또는 `./dist/claude`를 압축을 푼 경로로 바꾼다. 숨김 폴더도 포함해야 한다. 로컬 마켓플레이스를 등록한 경로는 설치 후에도 유지한다.

### Codex

```powershell
codex plugin marketplace add ./dist/codex
codex plugin add harness@harness-plugins
codex plugin list --marketplace harness-plugins
```

새 세션을 열고 `$`로 `harness:start-workflow`를 찾는다. CLI의 `/hooks` 또는 앱 설정의 Hooks에서 `harness@harness-plugins`의 PreToolUse 스크립트를 검토한다. 신뢰한 뒤부터 해당 훅이 동작한다. 변경된 훅은 다시 검토해야 할 수 있다. [Codex 훅 문서](https://learn.chatgpt.com/docs/hooks)와 [플러그인 설치 문서](https://developers.openai.com/plugins/build/plugins)에서 지원 환경을 확인할 수 있다.

새 세션의 대화창에 `$harness:start-workflow --be 주문 조회 개선`을 입력해 시작한다. 작업 기록과 MCP가 필요할 때만 `codex plugin add work-log@harness-plugins`를 추가한다. [work-log 설정](../work-log/README.md)을 확인한다.

### Claude Code

기존 저장소 루트의 `.claude-plugin/marketplace.json`을 그대로 써도 된다. 이미 같은 이름의 마켓플레이스를 등록했다면 기존 경로에서 업데이트한다. 새로 설치하는 경우 다음 명령으로 시작한다.

```powershell
claude plugin marketplace add ./dist/claude
claude plugin install common@harness-plugins
claude plugin install be-harness@harness-plugins
claude plugin install fe-harness@harness-plugins
```

새 세션의 대화창에 `/common:start-workflow --be 주문 조회 개선`을 입력해 시작한다. 필요한 경우 `minmos-harness`, `hyeondongs-harness`, `harness-settings`, `work-log`도 같은 마켓플레이스에서 설치한다. 설정 화면과 진행 패널은 Claude 전용이며 Codex에서는 실행 계획 JSON과 상태 파일을 읽는다. [Claude Code 설치 문서](https://code.claude.com/docs/en/plugins/install)를 참고한다.

## 2. 시작

아래 예시는 각 제품의 대화 입력창에 넣는다. 셸 명령이 아니다.

| 작업 | Claude Code | Codex |
|---|---|---|
| BE | `/common:start-workflow --be 주문 조회 개선` | `$harness:start-workflow --be 주문 조회 개선` |
| FE | `/common:start-workflow --fe 검색 폼 개선` | `$harness:start-workflow --fe 검색 폼 개선` |
| 풀스택 | `/common:start-workflow --fs 주문 필터 추가` | `$harness:start-workflow --fs 주문 필터 추가` |
| BE 분석 | `/common:start-workflow --analyze src` | `$harness:start-workflow --analyze src` |
| BE 검증 | `/common:start-workflow --verify src` | `$harness:start-workflow --verify src` |

- `--mm`과 `--hd`는 각각 백엔드와 프론트엔드의 특화 규칙을 추가한다. Codex는 양쪽 규칙을 모두 동봉하므로 사용자가 명시했거나 프로젝트에 해당 overlay-source 마커가 있을 때만 선택한다. `--be`와 `--fe`는 base를 직접 선택한다. 프로젝트 override는 유지한다.
- `--hard`는 단일 도메인에서 현재 브랜치 push까지, 풀스택에서는 로컬 커밋까지 허용하는 기존 정책이다. 분석·검증은 원격 반영이 없다. 전송 상한과 사용자 승인, 검증 성공은 별도로 확인한다.
- Codex의 작업별 절차는 `$harness:be-unit-test`, `$harness:fe-test-loop`, `$harness:commit`처럼 사용한다. 전체 이름과 내부 파일 위치는 `dist/codex/plugins/harness/catalog.json`에 있다. 같은 기능의 별도 설치본은 변경하지 않는다.

## 3. 작업 인계

1. 보내는 세션에서 쓰기를 중지하고 작업자 종료와 검증 내역을 기록한다. 실행 ID와 `workflow-state.md`의 **절대 경로**를 받는다.
2. 받는 세션에서 원래 Git 작업 트리를 연다. Claude에서는 `/common:start-workflow --resume "절대경로"`, Codex에서는 `$harness:start-workflow --resume "절대경로"`로 시작한다.
3. 저장소와 실행 ID, 미완료 단계, 검증 결과, 전송 상한을 확인한다. 작업 중인 두 세션이 동시에 같은 실행을 수정하지 않는다. 명시적 종료 근거가 없는 writer는 원래 환경에서 확인한다.

공유 파일은 `run.json`, `workflow-state.md`, `verification-results.json`, `owned-files.json`과 실행별 검토 자료다. Verify의 명령은 `verify-commands.json`에 고정한다. 완료된 실행, 다른 작업 트리, 손상된 상태, 다른 실행의 결과는 재사용할 수 없다. 구버전 실행에는 승인 당시 테스트 계획과 근거를 복원해야 할 수 있다. 상세 조건은 [실행 경로와 재개](../common/skills/start-workflow/references/run-lifecycle.md)에 있다.

## 4. 역할과 권한

기본 설치에는 14개 역할의 지침과 선택 설치용 TOML이 들어 있다. 프로젝트에 이름 있는 역할을 등록하려면 변경될 파일 목록을 먼저 확인한다.

```powershell
python -X utf8 -I -B dist/codex/plugins/harness/tools/install_agents.py --project "C:/work/my-project"
python -X utf8 -I -B dist/codex/plugins/harness/tools/install_agents.py --project "C:/work/my-project" --apply
```

선택한 프로젝트의 `.codex/agents/`에 없는 파일만 만든다. 이름이 같은 다른 내용의 파일이 있으면 적용 전에 중단한다. 프로젝트 신뢰 설정과 새 세션에서 실제로 등록된 이름을 확인한다. BE·FE 구현자는 배정된 파일을 수정한다. 나머지 역할은 셸·앱·플러그인 사용을 끄고 상위 작업에서 수집한 근거를 받는다. PR과 API 문서 담당자는 초안만 반환한다. 커밋·전송은 상위 세션이 처리한다. [Codex 하위 에이전트](https://learn.chatgpt.com/docs/agent-configuration/subagents)는 상위 세션의 권한을 상속한다. TOML을 별도의 권한 격리 수단으로 간주하지 않는다. 독립 검토가 필수인데 도구나 격리가 없으면 미완료로 기록한다.

## 5. 설정과 제한

- `.claude/harness.config.json`, `.claude/be-harness.local.md`, `.claude/fe-harness.local.md`는 두 환경에서 읽는 프로젝트 데이터다. Codex 자체 실행은 `codexMode`, `codexModels`를 덮어쓰지 않는다. 외부 엔진을 지정하면 해당 지점에 엔진 실행 수단과 승인 범위가 필요하다.
- POSIX의 Python 3 또는 Windows의 `python`, Git이 필요하다. 셸 기반 작업은 Bash, 프로젝트별 테스트는 해당 러너와 설치된 의존성이 필요하다. Windows에서는 Git for Windows의 Bash가 PATH에 있는지 확인한다. POSIX 프로세스 그룹 종료와 일부 외부 서비스 절차는 Windows에서 동일하게 동작하지 않을 수 있다.
- Windows에서 프로필 편집은 같은 폴더의 임시 잠금 파일을 사용한다. E2E 잠금 기본 경로는 `%LOCALAPPDATA%/harness-e2e-locks`이며 POSIX에서는 `/tmp/harness-e2e-locks`다. 동일한 서버를 테스트하는 참여자는 동일 OS와 동일 잠금 경로를 사용한다. Windows와 WSL 사이의 잠금 공유는 지원하지 않는다.
- 푸시 훅은 호스트가 전달한 셸 명령에 적용된다. [Claude Code 훅](https://code.claude.com/docs/en/hooks)은 Bash와 PowerShell, Codex 훅은 `Bash`로 전달되는 셸 호출을 처리한다. Git 서버 정책을 대신하지 않는다. `origin/HEAD`가 없으면 기존 자동 검사는 생략된다. 전송 전에는 [수동 검사 절차](../common/skills/commit-push/SKILL.md)도 적용한다.
- 선택 설치하는 work-log의 쓰기와 인덱스 동기화에는 Linux 또는 macOS의 POSIX 파일 API가 필요하다. Windows에서는 회의록 보정 미리보기까지 가능하다. `wiki_status.safeIO`와 [work-log 지원 범위](../work-log/README.md)를 먼저 확인한다. minmos의 Claude 전용 SessionStart 자동 복사도 Linux와 macOS만 지원한다.
- [Apidog 도구](../minmos-harness/skills/apidog-schema-gen/references/import-contract.md)는 Windows에서 `validate`로 OpenAPI 문서를 검증할 수 있다. 전송용 파일 생성과 소유자·권한 확인에는 POSIX가 필요하다.

## 6. 개발과 검증

공통 원본과 독립 설치용 사본의 관계는 `core/bundles.json`에 있다. Claude의 기존 설치 경로를 유지하기 위해 원본은 주로 common 및 BE 패키지 안에 둔다. 원본 수정 후 `python -B scripts/build-plugins.py --sync`로 지정된 사본만 갱신한다. 이 명령은 사본에 직접 한 수정을 덮어쓸 수 있으므로 먼저 차이를 검토한다.

```powershell
python -X utf8 -B scripts/build-plugins.py --check
python -X utf8 -B scripts/build-plugins.py
python -X utf8 -B scripts/smoke-hosts.py
python -X utf8 -B -m unittest discover -s tests -p test_host_packages.py
```

`--check`는 소스 일치와 두 패키지 조립을 확인하며 배포 파일을 쓰지 않는다. 빌드는 Git이 추적하는 플러그인 파일과 명시된 어댑터만 사용한다. 새 플러그인 파일은 추적 목록에 포함한 뒤 빌드한다. 수동으로 고친 배포본은 덮어쓰지 않는다. `--out`으로 별도 출력 폴더를 선택할 수 있다.

`smoke-hosts.py`는 임시 설정에서 실제 CLI 설치·활성화와 Codex 7개 경로의 계획 생성을 확인한다. Codex app-server의 `skills/list`와 `hooks/list`로 스킬 전체와 푸시 훅의 실제 경로·신뢰 상태를 확인한다. 임시 설정에서 테스트용 프로젝트만 신뢰하고 `codex debug prompt-input`으로 선택 설치한 역할이 보이는지도 검사한다. 훅 신뢰 설정을 바꾸지 않는다. 한 제품만 설치했다면 `--host codex` 또는 `--host claude`를 준다. 모델 호출, 외부 PR, 실제 서비스 E2E는 실행하지 않는다. CI는 전체 검증 후 `claude.zip`과 `codex.zip`을 워크플로우 산출물로 보관한다. 각 ZIP 루트의 `INSTALL.md`는 이 문서의 설치 절에서 생성된다.
