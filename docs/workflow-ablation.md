# start-workflow Phase 비용·가치 측정 (Workflow Ablation)

`start-workflow` 의 어느 Phase 가 비용을 쓰고 어느 Phase 가 값을 하는지 재는 절차다.
판정 규칙은 `docs/skill-evals.md` 3절을 따른다. 모델을 실제로 실행하므로 CI 에 넣지 않는다.

## 1. 왜 따로 재는가

- `start-workflow` 는 저장소·profile·서브에이전트가 필요해서 `claude plugin eval` 사례가 없다.
- 실행 1개의 비용 변동이 크다 (2026-11 실측: 같은 조건 3회의 변동 계수 27.7%). 작은 Phase 를 켜고 끈 총비용의 차이는 변동 안에 묻힌다.
- 그래서 **비용은 세션 로그에서 직접 집계**하고, **가치만 on/off 로 비교**한다.

## 2. 비용: `scripts/phase_cost.py`

끝난 세션의 로그를 읽는다. 모델을 실행하지 않는다. 헤드리스(`claude -p`) 세션에도 쓸 수 있다.

```bash
python3 -I -B scripts/phase_cost.py ~/.claude/projects/<project>/<session-id>.jsonl [--json]
```

| 표 | 내용 | 볼 때 |
|---|---|---|
| 표 1 에이전트 | 에이전트마다 1행: dispatch 시점의 main 칸, `agentType`, `description`, Phase 표시, 배정·실행 model/effort, 요청 수, 토큰 | 4.2·4.3·8.8 처럼 에이전트로 도는 단계의 비용 |
| 표 2 main 칸 | main 요청을 `{mode}:{phase}` 칸으로 나눈 값 | 오케스트레이터가 단계마다 쓰는 비용 (근사값) |
| 표 3 도구 사용 | 종류별 호출 수와 결과 크기. `skills/` 문서는 문서별·방법별(`read`, `bash`, `body`) | reference 를 읽는 비용, 상태 파일·결과 기록 비용 |

읽는 법:

- `pre` = 워크플로우 밖. `{mode}:pre` = 상태 파일이 생기기 전(BE Phase 1~4). 이 구간의 main 은 Phase 로 나눌 수 없다. 에이전트는 표 1의 `description` 으로 구분한다.
- 한 세션에서 워크플로우를 여러 번 실행하면 `be`, `be#2` 로 나뉜다.
- Phase 표시는 프롬프트의 `현재 Phase:` 줄에서 읽고, 없으면 `description` 의 시작(`Phase 8.4 …`)에서 읽는다. 둘 다 없으면 `-` 다. main 칸과 `agentType`, `description` 으로 구분한다. main 칸은 프롬프트의 줄로만 바뀐다.
- "에이전트 인자" 와 "Phase 표시가 있는 에이전트" = 스킬 규칙이 지켜진 수. 분모는 main 이 직접 부른 에이전트 중 main 칸이 `pre` 가 아닌 것이다. 하위 에이전트와 다른 스킬이 내부에서 만든 에이전트는 뺀다. 워크플로우가 끝난 뒤 같은 세션에서 main 이 부른 에이전트는 분모에 들어간다.
- `배정` = Agent 도구 호출에 넣은 `model`/`effort` 인자. `-` 는 인자를 넣지 않았다는 뜻이다 (세션 모델과 설정의 effort 를 상속한다). `실행` = 에이전트 로그에 기록된 값. 값이 여럿이면 요청 수가 많은 순서로 `+` 로 잇는다.
- `<synthetic>` 행(호스트가 만든 응답)은 `요청` 수에는 들어가고 `실행` 에는 들어가지 않는다. main 의 실행 값은 "합계와 한계"에 1줄로 나온다.
- 로그에 없는 것: Claude 밖 모델(Codex 등)의 토큰, assistant 행이 없는 요청(compaction 등). 출력의 "로그가 덮는 비율" 로 크기를 확인한다.
- USD 는 계산하지 않는다. 토큰 4종(input, output, cacheRead, cacheWrite)을 그대로 비교한다.

## 3. 실행 조건 (고정)

조건이 다르면 표를 비교할 수 없다.

| 항목 | 값 | 이유 |
|---|---|---|
| 진입 | `/be-harness:start-workflow` 직접 호출. FE 는 `/fe-harness:start-workflow` | 풀스택(`--fs`)은 Phase 번호의 뜻이 다르고 티어가 항상 standard 다 |
| 세션 | be 와 fe 를 다른 세션으로 실행 | 한 세션에 두면 main 칸이 길어지고 비교가 어렵다 |
| 리뷰어 | `--codex none` | Codex 가 리뷰하면 그 토큰이 Claude 로그에 없다 |
| 티어 | 조건마다 같은 `--tier` | 티어가 단계 수를 바꾼다 |
| 과제 | 같은 저장소 상태, 같은 프롬프트 | 2026-11 과제는 Bare 의 체크리스트 통과율이 96~100% 였다. 5절의 후보 지표를 쓸 때는 Bare 가 95% 미만인 과제를 고른다 |
| 표본 | 조건마다 3회 이상 | 1회 차이는 변동으로 본다 |

## 4. 끄는 방법

코드를 바꾸지 않는다. 프로젝트 오버라이드(`be-harness/OVERRIDES.md` 의 "특정 단계 skip 지시")와 공통 설정을 쓴다.

| 후보 (BE) | 끄는 방법 | 비용을 보는 곳 |
|---|---|---|
| Phase 4.2 다관점 Plan 보강 | `.claude/be-harness/skills/start-workflow.md` 의 `## Skip 지시`. 리뷰어가 Claude 패널(`REVIEW` 의 `plan` 이 `claude`)이고 Plan 깊이가 standard 또는 light 이면 기본값이 생략(`SKIPPED:PLAN_PANEL`)이다. 이때 켜려면 같은 파일에 4.2 리뷰 규칙을 1줄 적는다 | 표 1 — `{mode}:pre` 칸의 보강 에이전트 행 |
| Phase 4.3 Plan Verification Loop | 같은 파일의 `## Skip 지시` | 표 1 — `{mode}:pre` 칸의 리뷰 에이전트 행 |
| Phase 8.2 Simplify 스캔 (루프 뒤 1회, 보고만) | `.claude/harness.config.json` 의 `steps.simplifyLoop: false` | 표 1 — simplify 스캐너 에이전트 행 |
| Phase 8.8 Spec 정합 Read-back | 같은 파일의 `## Skip 지시` | 표 1 — Read-back 에이전트 행 |

오버라이드 예문 (`.claude/be-harness/skills/start-workflow.md`):

```markdown
## Skip 지시
- Phase 4.2 (다관점 Plan 보강)를 건너뛴다. 이유: Phase 비용·가치 측정.
```

예전 동작으로 되돌려서 비교하는 방법 (2026-12-02 변경의 on/off). 같은 오버라이드 파일에 규칙을 1줄 적는다:

| 예전 동작 | 오버라이드 규칙 | 비용을 보는 곳 |
|---|---|---|
| 매 iteration 에 simplify 후보를 찾고 8.5 가 고친다 | `- Phase 8.2 를 Batch A 에서 매 iteration 실행하고 후보를 8.5 로 넘긴다. 이유: 측정.` | 표 1 — 스캐너 행과 8.5 수정 에이전트 행, 루프 회차 |
| 에이전트가 `/be-harness:convention-check`(기본 모드)를 실행하고 8.5 가 위반을 고친다 | `- Phase 8.3 을 general-purpose 에이전트의 /be-harness:convention-check 실행으로 바꾸고 위반을 8.5 로 넘긴다. 이유: 측정.` | 표 1 — convention 에이전트 행과 8.5 수정 에이전트 행 |

끄지 않고 2절의 표로 직접 보는 것 (quick 티어에서도 실행된다):

- Phase 6.2 구현 dispatch, Phase 8.4 scope 리뷰 — 표 1.
- 상태 파일 갱신, `workflow_results.py` 기록 — 표 3의 `state`, `results`.
- SKILL.md 본문과 reference 읽기 — 표 3의 `skills-doc`.

## 5. 가치: on/off 비교

- 지표는 조건을 구분했던 것만 쓴다. 2026-11 실험에서 차이가 난 것은 리뷰 점수의 "구조"와 "일관성"이다. 기능 체크리스트는 조건을 구분하지 못했다.
- 아래 3개는 후보다. 먼저 조건을 가르는지 확인한다.

| 후보 지표 | 재는 방법 |
|---|---|
| 숨긴 검사 통과 | 에이전트에게 주지 않은 검사를 실행 뒤에 돌린다. Bare 의 통과율이 95% 이상인 과제는 조건을 가르지 못한다. 과제를 바꾼다 |
| 넣은 버그의 검출률 | 실행이 남긴 코드에 작은 버그(비교 뒤집기, `if` 삭제, off-by-one)를 1개씩 넣고, 그 실행이 남긴 테스트를 돌린다. 실패한 비율을 쓴다. 넣을 버그는 실행 전에 정한다. 값 2개를 보고한다: 전체, 테스트가 있는 실행만 |
| 코드 크기 | 테스트를 뺀 추가 줄 수 |

- 짝 비교: 변경 1개만 켜고 끈다. 같은 과제를 쓴다. 조건을 섞은 순서로 실행한다. 과제별 비율을 내고 "N개 과제 중 X개에서 나음"을 같이 적는다.
- 평가자는 조건을 모르는 상태로 채점한다.
- 판정 (`docs/skill-evals.md` 3절):

| 결과 | 판정 |
|---|---|
| 끈 조건의 점수가 켠 조건의 변동 안 | 폐기 후보. 2절의 비용과 함께 README 변경 이력에 근거를 적는다 |
| 끈 조건의 점수가 뚜렷하게 낮음 | 유지 |
| 3회로 판단할 수 없음 | 표본을 늘리거나 "판단 불가"로 적는다. 통과로 바꾸지 않는다 |

## 6. lite-workflow 를 조건으로 넣기

`/common:lite-workflow` 는 `start-workflow` 와 다른 경로다. Phase 가 없으므로 2절의 표 2는 전부 `pre` 로 나온다. 총 토큰과 표 1(리뷰 에이전트 1행), 표 3을 본다.

- 프롬프트를 `/common:lite-workflow` 와 공백으로 시작한다. 조사나 문장 부호를 붙이면 스킬이 로드되지 않고 플러그인 없는 조건과 같아진다.
- 규칙 파일이나 다른 스킬에서는 이 스킬을 부를 수 없다 (`disable-model-invocation: true`).
- 실행마다 lite 본문이 로드됐는지 확인한다: 표 3의 `common/skills/lite-workflow/SKILL.md` `body` 행.
- 비대화형에서 과제가 중단 조건(인증 등)에 해당하면 `BLOCKED:LITE_FORBIDDEN` 으로 끝난다. 그 과제는 lite 조건에서 뺀다.
- `/common:fix-workflow` 도 같은 방법으로 넣는다. 과제는 버그 수정으로 한다. 재현되지 않으면 `BLOCKED:NOT_REPRODUCED` 로 끝나고, 그 실행은 조건에서 뺀다.

## 7. 기록

- 조건, 실행 수, 세션 로그 경로, `phase_cost.py --json` 출력, 채점표를 work-log 의 `data/` 에 둔다.
- 결과로 Phase 를 줄이거나 지우면 `docs/skill-evals.md` 4절의 폐기 절차를 따른다.

## 8. 티어 판정 기록: `scripts/tier_review.py`

검증 티어 판정이 맞았는지 실행이 끝난 뒤에 본다. Workflow Report 의 `티어 판정 기록` 줄(원인, 적용된 완화, Plan 리뷰 회차, 승격, 구현 뒤 수정 건수)을 모은다.

```bash
python3 -I -B scripts/tier_review.py --report-dir <REPORT_DIR> [--report-dir …] [--json]
```

- 표 2(원인)와 표 3(완화)에서 승격·회귀가 난 행은 그 조건을 올릴 후보다. 표 3은 완화한 규칙이 위험한 변경을 놓쳤는지 본다.
- "Plan 1회차 APPROVE"와 "구현 뒤 수정 0건"은 낮출 후보를 찾는 신호일 뿐이다. 0건은 낮출 근거가 아니다 (검사가 잘 돌면 0건이다).
- 중단·BLOCKED 실행은 보고서가 없어서 빠진다. 줄이 없는 옛 보고서는 규칙 1로 세고 원인은 금지 조건만 읽는다.
