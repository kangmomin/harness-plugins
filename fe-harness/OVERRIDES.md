# fe-harness Project Overrides

플러그인 스킬/에이전트의 **기본 동작을 그대로 두고**, 프로젝트마다 필요한 **추가 규칙/예외/피드백**을 프로젝트 내부에 레이어로 두기 위한 규약.

플러그인 원본 파일(`fe-harness/skills/{name}/SKILL.md`)은 **절대 수정하지 않는다**. 프로젝트 특화 규칙은 아래 경로의 오버라이드 파일에만 작성한다.

## 경로 구조

```
<repo-root>/.claude/fe-harness/
├── common.md                          # 플러그인 공통 오버라이드 (모든 스킬/에이전트에 적용)
├── skills/
│   ├── start-workflow.md              # /fe-harness:start-workflow 오버라이드
│   ├── convention-check.md
│   ├── e2e-test.md
│   └── ... (스킬 이름과 동일하게)
└── agents/
    ├── workflow-implementer.md        # fe-harness:workflow-implementer 에이전트 오버라이드
    ├── component-reviewer.md
    └── ... (에이전트 이름과 동일하게)
```

모든 파일은 선택적이다. 없으면 해당 레이어를 건너뛴다.

## 병합 규칙

스킬/에이전트 실행 시 로드 순서:

1. **플러그인 기본 동작** — `fe-harness/skills/{name}/SKILL.md` 또는 `fe-harness/agents/{name}.md` (Claude Code가 로드)
2. **공통 오버라이드** — `.claude/fe-harness/common.md` 가 있으면 먼저 읽는다
3. **스킬별 오버라이드** — `.claude/fe-harness/skills/{name}.md` 또는 `.claude/fe-harness/agents/{name}.md` 가 있으면 읽는다

### 충돌 해결

시스템·호스트 권한 안에서 사용자의 명시적 지시와 기존 승인은 아래 기본값/override 관계보다 우선한다. 일반 파일 지침만으로 이미 승인된 범위를 다시 승인받지 않는다. 플러그인 원본 수정 금지는 프로젝트 사용 시의 규칙이며, 사용자가 요청한 하네스 자체 유지보수에는 적용하지 않는다.

| 상황 | 규칙 |
|------|------|
| 오버라이드가 새 규칙 추가 | 플러그인 기본 동작 + 오버라이드 규칙 모두 적용 |
| 오버라이드가 특정 단계 변경 | 해당 단계만 오버라이드 지시로 치환, 나머지는 플러그인 기본 따름 |
| 오버라이드가 특정 단계 skip 지시 | 그 단계를 SKIPPED로 처리 |
| 오버라이드와 플러그인 기본 동작 충돌 | **오버라이드가 우선** |
| 오버라이드가 빈 파일 | 없는 것과 동일 |

스킬이 여러 Phase/Step으로 구성되면, 오버라이드는 "어느 Phase에 어떤 추가 규칙을 적용하는지" 명확히 기술해야 한다.

## 오버라이드 파일 포맷

frontmatter는 선택. 본문은 자유로운 markdown. 단, 아래 섹션을 **권장**한다:

```markdown
---
scope: skill:start-workflow  # 또는 agent:workflow-implementer, common
applies-to: fe-harness@0.1.0+ # 최소 플러그인 버전
updated: 2026-04-21
---

# Project Override: /fe-harness:start-workflow

## 추가 규칙
- [이 프로젝트에서만 적용되는 규칙들]

## 변경 사항
- [플러그인 기본 동작 중 일부를 이렇게 대체한다]

## Skip 지시
- [특정 단계를 건너뛰어야 한다면 이유와 함께]
```

자유 markdown만 있어도 된다. 스킬이 읽어서 문맥에 맞게 반영한다.

### 오버레이 플러그인이 쓰는 경로

특화 하네스(`hyeondongs-harness`)의 오버레이는 `/hyeondongs-harness:start-workflow` 가 플러그인의 `overlay/*.md` 를 직접 읽어 적용한다(경로 A). `/hyeondongs-harness:init` 은 `.hyeondong-config.json` 만 만들고 이 레이어에 파일을 복사하지 않는다. 오버레이 파일을 위 경로에 두면(경로 B) `/fe-harness:*` 를 직접 호출해도 특화 규칙이 적용된다.

경로 B 파일은 첫 줄에 `<!-- overlay-source: hyeondongs-harness@{version} -->` 마커를 유지한다. 마커가 있으면 `/hyeondongs-harness:start-workflow` 가 설치본 오버레이 대신 이 파일을 쓰므로 원본과 같게 두고 **수동 편집하지 않는다**. 프로젝트 고유 규칙은 마커 없는 별도 파일에 쓴다 — 둘은 함께 적용된다.

오버레이 규약의 canonical: `docs/overlay.md`.

## 전역 컨벤션 파일과의 차이

| 구분 | 용도 | 파일 경로 |
|------|------|----------|
| profile | 빌드/테스트 명령, 디렉토리 경로 등 **값(setting)** | `.claude/fe-harness.local.md` |
| projectConventions | `convention-check` 가 검사 기준으로 삼는 컨벤션 문서 | profile의 `projectConventions` 필드 (예: `CLAUDE.md`) |
| **Project Overrides (이 문서)** | **각 스킬/에이전트에 대한 프로젝트별 동작 조정/추가 규칙** | `.claude/fe-harness/{skills,agents}/{name}.md` |

Profile 은 "값", projectConventions 는 "코드 규약의 참조 문서", Overrides 는 "스킬 그 자체의 행동 변형" — 역할이 분리되어 있다.

## 로드 절차 (각 스킬 공통)

```
1. 스킬 실행이 시작되면 아래 순서로 Read:
   a. .claude/fe-harness/common.md (있으면)
   b. .claude/fe-harness/skills/{본인 스킬 이름}.md (있으면)
2. 위 내용을 "프로젝트 추가 지시"로 해석하여 스킬 본문 흐름에 반영
3. 각 단계가 오버라이드에 의해 수정/추가/제거되었는지 판단
4. 최종 결과 보고 시 어떤 오버라이드가 적용되었는지 명시
```

에이전트도 동일 — 본인 프롬프트 실행 전에 `.claude/fe-harness/agents/{name}.md` 를 Read.

## 주의

- 오버라이드 파일은 **프로젝트 저장소에 커밋**되어야 팀 전체에 일관 적용된다.
- 로더는 위의 `common.md` 다음 `skills/{name}.md`만 읽는다. `common.local.md`는 자동 로드하지 않는다. 개인 규칙은 팀 파일과 겹치지 않는 실제 지원 경로를 `.git/info/exclude`에 등록해 사용할 수 있다. 이미 추적되는 팀 파일은 ignore로 비공개가 되지 않는다.
- 오버라이드를 통해 **플러그인 기본 동작을 역행**(예: "빌드 검증 건너뛰기")하는 건 가능하지만, 이유는 반드시 파일에 기록한다.
