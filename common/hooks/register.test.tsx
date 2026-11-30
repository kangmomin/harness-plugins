import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'
import type { On } from 'claude-code'

import { dispatchPhase, isFinished, label, papercutBlock, parseRun, parseState, resultText, runCalls } from './register'

const STATE = 'C:/tmp/harness-workflow-x/workflow-state.md'
const RUN_JSON = JSON.stringify({ CWD: '/repo', MODE: 'be', RUN_ID: 'abc', STATE_FILE: STATE })
const COMMAND = 'python3 "/p/skills/start-workflow/assets/workflow_run.py" create --cwd "/repo" --mode "be"'

const stateText = (current: string, statuses: string[]) => `## Run
- MODE: be

## Current Phase
${current}

## Phase Assignments
| Phase | Agent | Model | Effort | Status |
|-------|-------|-------|--------|--------|
${statuses.map((status, i) => `| ${i + 1} | orchestrator | 현재 세션 | 현재 세션 | ${status} |`).join('\n')}

## Remaining Phases
- Phase 8: 품질 루프
`

const BAND = {
  plugin: 'common',
  component: 'AbovePrompt',
  requestId: 'band',
  props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 5, bodyColumns: 60, scroll: { offset: 0, bodyRows: 5 }, view: {} },
} as const

const PANE = {
  plugin: 'common',
  component: 'Pane',
  requestId: 'harness-progress',
  props: { title: 'Workflow progress', isFocused: false, bodyColumns: 60, placement: 'dock', scroll: { offset: 0, bodyRows: 20 }, view: {} },
} as const

const slash = (path: string) => path.split('\\').join('/')

// 엔진 대신: 메모리 파일, UI 호출은 무시.
function engine(on: On, files: Map<string, string>, statuses: string[] = []) {
  // Why: POSIX 엔진은 `C:/…` 를 cwd 아래의 상대 경로로 푼다. 끝이 같은 키를 찾는다.
  const stored = (path: string) => [...files.keys()].find(key => slash(path).endsWith(key))
  on('fs.exists', (_, e) => ({ value: stored(e.path) !== undefined }))
  on('fs.read', (_, e) => ({ value: files.get(stored(e.path) ?? '') ?? '' }))
  on('ui.status', (_, e) => {
    statuses.push(JSON.stringify(e))
    return { value: undefined }
  })
}

// 엔진이 대화에 저장하는 두 행(모델의 Bash 호출, 그 결과)을 올린다. common 의 session.append hook 이 읽는다.
async function bash($: Engine, id: string, command: string, output: string, isError = false, agentId?: string) {
  const loop = agentId ? { agentId } : {}
  await $.session.append({
    ...loop, door: 'response', uuid: `${id}-use`, origin: { kind: 'model', model: 'test' },
    message: { type: 'assistant', role: 'assistant', content: [{ type: 'tool_use', id, name: 'Bash', input: { command } }] },
  })
  await $.session.append({
    ...loop, door: 'tool-result', uuid: `${id}-result`, origin: { kind: 'tool', tool: 'Bash' },
    message: { type: 'user', role: 'user', content: [{ type: 'tool_result', tool_use_id: id, is_error: isError, content: [{ type: 'text', text: output }] }] },
  })
}

// Why: Agent 호출 행에는 결과 행이 따라오지 않는다 (백그라운드 에이전트). 호출 행만 올린다.
async function agent($: Engine, id: string, description: string, prompt = '', agentId?: string) {
  await $.session.append({
    ...(agentId ? { agentId } : {}), door: 'response', uuid: `${id}-use`, origin: { kind: 'model', model: 'test' },
    message: { type: 'assistant', role: 'assistant', content: [{ type: 'tool_use', id, name: 'Agent', input: { description, prompt } }] },
  })
}

async function bandText($: Engine, surface: 'terminal' | 'desktop') {
  const band = await $.ui.mount({ ...BAND, surface })
  const text = (await band.find({ type: 'Text', text: /·/ }))?.text
  await band.unmount()
  return text
}

test('parseRun reads only workflow_run.py create/resume output', () => {
  expect(parseRun(COMMAND, `noise\n${RUN_JSON}\n`)?.stateFile).toBe(STATE)
  expect(parseRun('ls', RUN_JSON)).toBe(null)
  expect(parseRun(COMMAND, 'not json')).toBe(null)
  expect(parseRun(COMMAND.replace('create', 'save-verify-commands'), RUN_JSON)).toBe(null)
  // 플래그 --resume 은 하위 명령이 아니다.
  expect(parseRun('python3 workflow_run.py save-verify-commands --resume x', RUN_JSON)).toBe(null)
  // run_paths() 형식이 아닌 STATE_FILE 은 읽지 않는다.
  expect(parseRun(COMMAND, JSON.stringify({ STATE_FILE: '/etc/passwd' }))).toBe(null)
  expect(parseRun(COMMAND, JSON.stringify({ STATE_FILE: 'rel/workflow-state.md' }))).toBe(null)
  expect(parseRun(COMMAND, JSON.stringify({ STATE_FILE: 'C:\\t\\harness-workflow-a\\workflow-state.md' }))?.stateFile).toContain('workflow-state.md')
})

test('Remaining Phases 없음 ends the run, even without a Phase table (Verify)', () => {
  expect(parseState('## Current Phase\nPhase V3\n\n## Remaining Phases\n없음\n').done).toBe(true)
  expect(parseState('## Remaining Phases\n- 없음\n').done).toBe(true)
  expect(parseState('## Remaining Phases\n- Phase 8\n').done).toBe(false)
  expect(isFinished([{ phase: '10', agent: 'r', status: 'PENDING (--reflect 미지정 시 SKIPPED)' }])).toBe(false)
})

test('a subagent running workflow_run.py does not replace the main run', async ($, on) => {
  const files = new Map<string, string>()
  engine(on, files)
  await bash($, 'm', COMMAND, RUN_JSON)
  const other = JSON.stringify({ MODE: 'fe', STATE_FILE: '/tmp/harness-workflow-y/workflow-state.md' })
  await bash($, 's', COMMAND.replace('"be"', '"fe"'), other, false, 'agent-1')
  expect(await bandText($, 'terminal')).toBe('▶ BE · 준비 중')
})

test('/clear ends the shown run', async ($, on) => {
  engine(on, new Map())
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  await bash($, 'm', COMMAND, RUN_JSON)
  await $.session.end({ reason: 'clear', sessionId: 's1', resume: { id: 's1' } })
  expect(await bandText($, 'terminal')).toBe(undefined)
})

test('runCalls finds only workflow_run.py Bash calls; resultText joins text parts', () => {
  const content = [
    { type: 'text', text: 'hi' },
    { type: 'tool_use', id: 'a', name: 'Bash', input: { command: COMMAND } },
    { type: 'tool_use', id: 'b', name: 'Bash', input: { command: 'ls' } },
    { type: 'tool_use', id: 'c', name: 'Read', input: { file_path: 'workflow_run.py create' } },
  ]
  expect(runCalls(content)).toEqual({ a: COMMAND })
  expect(resultText({ type: 'tool_result', content: 'plain' })).toBe('plain')
  expect(resultText({ type: 'tool_result', content: [{ type: 'text', text: 'a' }, { type: 'text', text: 'b' }] })).toBe('ab')
})

test('parseState reads current phase and the table, skipping header rows', () => {
  const parsed = parseState(stateText('Phase 8 - 품질 루프 (agent: quality)', ['DONE', 'IN_PROGRESS', 'PENDING']))
  expect(parsed.current).toBe('Phase 8 - 품질 루프 (agent: quality)')
  expect(parsed.rows.map(row => row.status)).toEqual(['DONE', 'IN_PROGRESS', 'PENDING'])
  expect(isFinished(parsed.rows)).toBe(false)
  expect(isFinished(parseState(stateText('Phase 12', ['DONE', 'DONE'])).rows)).toBe(true)
  expect(isFinished([])).toBe(false)
  expect(label('be', parsed.current)).toBe('BE · Phase 8 - 품질 루프')
})

for (const surface of ['terminal', 'desktop'] as const) {
  test(`band follows the state file and ends when archived (${surface})`, async ($, on) => {
    const files = new Map<string, string>()
    engine(on, files)

    await bash($, 't1', COMMAND, `${RUN_JSON}\n`)
    expect(await bandText($, surface)).toBe('▶ BE · 준비 중')

    files.set(STATE, stateText('Phase 6.2 - 구현 (agent: implementer)', ['DONE', 'IN_PROGRESS']))
    await bash($, 't2', 'git status', '')
    expect(await bandText($, surface)).toBe('▶ BE · Phase 6.2 - 구현')

    const pane = await $.ui.mount({ ...PANE, surface })
    expect((await pane.find({ type: 'Text', text: /▶ 2/ }))?.text).toContain('orchestrator')
    await pane.unmount()

    files.delete(STATE)
    await bash($, 't3', 'ls', '')
    expect(await bandText($, surface)).toBe(undefined)
  })
}

test('dispatchPhase reads the prompt line first, then a numbered Phase in the description', () => {
  const use = (name: string, input: Record<string, unknown>) => [{ type: 'tool_use', id: 'u', name, input }]
  expect(dispatchPhase(use('Agent', { description: '구현', prompt: '상태 파일: x\n현재 Phase: Phase 6.2\n남은 Phase: Phase 7' }))).toBe('Phase 6.2 - 구현')
  expect(dispatchPhase(use('Task', { description: 'Phase 8.2+8.3 quality scan.', prompt: 'x' }))).toBe('Phase 8.2+8.3 - quality scan')
  expect(dispatchPhase(use('Agent', { description: 'Phase V3 검증' }))).toBe('Phase V3 - 검증')
  expect(dispatchPhase(use('mcp__codex__codex', { prompt: '현재 Phase: 8.4.' }))).toBe('Phase 8.4')
  expect(dispatchPhase(use('Agent', { description: 'Phase tracking notes', prompt: 'Plan review' }))).toBe(null)
  expect(dispatchPhase(use('Bash', { description: 'Phase 9', command: 'ls' }))).toBe(null)
})

test('band follows the Agent dispatch while the state file keeps its first Current Phase', async ($, on) => {
  const files = new Map<string, string>()
  const statuses: string[] = []
  engine(on, files, statuses)

  await agent($, 'a0', 'Phase 3 before any run')
  expect(await bandText($, 'terminal')).toBe(undefined)

  await bash($, 't1', COMMAND, `${RUN_JSON}\n`)
  await agent($, 'a1', 'Plan review: edge cases')
  expect(await bandText($, 'terminal')).toBe('▶ BE · 준비 중')

  files.set(STATE, stateText('Phase 6.1 - 테스트 우선 (agent: general-purpose)', ['DONE', 'IN_PROGRESS']))
  await bash($, 't2', 'git status', '')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 6.1 - 테스트 우선')

  await agent($, 'a2', 'Phase 8.4 scope review')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 8.4 - scope review')
  expect(statuses[statuses.length - 1]).toContain('P8.4')
  await agent($, 'a3', 'Phase 9 from a subagent', '', 'agent-1')
  await bash($, 't3', 'git log', '')
  await bash($, 't4', 'ls', '')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 8.4 - scope review')

  files.set(STATE, stateText('Phase 6.1 - 테스트 우선 (agent: general-purpose)', ['DONE', 'IN_PROGRESS', 'PENDING']))
  await bash($, 't5', 'ls', '')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 8.4 - scope review')

  files.set(STATE, stateText('Phase 10 - PR', ['DONE', 'IN_PROGRESS']))
  await bash($, 't6', 'ls', '')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 10 - PR')

  files.delete(STATE)
  await bash($, 't7', 'ls', '')
  expect(await bandText($, 'terminal')).toBe(undefined)
})

test('an Agent dispatch before the state file exists shows its Phase, then the new file wins', async ($, on) => {
  const files = new Map<string, string>()
  engine(on, files)
  await bash($, 't1', COMMAND, `${RUN_JSON}\n`)
  await agent($, 'a1', 'Phase 4 plan panel')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 4 - plan panel')
  files.set(STATE, stateText('Phase 5 - 브랜치', ['DONE', 'IN_PROGRESS']))
  await bash($, 't2', 'ls', '')
  expect(await bandText($, 'terminal')).toBe('▶ BE · Phase 5 - 브랜치')
})

test('a workflow_run.py call that errored starts no run', async ($, on) => {
  engine(on, new Map())
  await bash($, 'x', COMMAND, RUN_JSON, true)
  expect(await bandText($, 'terminal')).toBe(undefined)
})

test('language and papercut blocks are appended after the engine blocks', async ($, on) => {
  on('prompt.context', () => ({ blocks: [{ name: 'currentDate', text: 'today' }] }))
  const added = await $.prompt.context({ blocks: [] })
  expect(added.blocks.map(block => block.name)).toEqual(['currentDate', 'harnessLanguage', 'harnessPapercut'])
})

test('language block is not added twice (work-log mod added it first)', async ($, on) => {
  on('prompt.context', () => ({ blocks: [{ name: 'harnessLanguage', text: 'x' }] }))
  const added = await $.prompt.context({ blocks: [] })
  expect(added.blocks.map(block => block.name)).toEqual(['harnessLanguage', 'harnessPapercut'])
})

test('papercut block names the helper of this plugin with forward slashes', () => {
  const block = papercutBlock('C:\\plugins\\common')
  expect(block.text.includes('"C:/plugins/common/hooks/papercut.py" record --cwd .')).toBe(true)
})
