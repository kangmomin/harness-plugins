import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'phase_cost.py'
spec = importlib.util.spec_from_file_location('phase_cost', SCRIPT)
phase_cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phase_cost)

PLUGIN = '/home/u/.claude/plugins/cache/harness-plugins/be-harness/1.14.1/skills/start-workflow'


def usage(input_tokens, output_tokens, cache_read=0, cache_write=0):
    return {'input_tokens': input_tokens, 'output_tokens': output_tokens,
            'cache_read_input_tokens': cache_read, 'cache_creation_input_tokens': cache_write}


def assistant(tokens, uses=(), message_id=None, request_id=None, uuid=None):
    content = [{'type': 'tool_use', 'id': use_id, 'name': name, 'input': tool_input} for use_id, name, tool_input in uses]
    row = {'type': 'assistant', 'message': {'role': 'assistant', 'content': content, 'usage': tokens}}
    if message_id:
        row['message']['id'] = message_id
    if request_id:
        row['requestId'] = request_id
    if uuid:
        row['uuid'] = uuid
    return row


def result(use_id, text):
    return {'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': use_id, 'content': text}]}}


def prompt(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text}}


def bash(use_id, command):
    return (use_id, 'Bash', {'command': command})


def agent(use_id, text):
    return (use_id, 'Agent', {'subagent_type': 'general-purpose', 'prompt': text})


class PhaseCostTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='phase cost ')
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def session(self, rows, agents=(), name='s1'):
        path = self.root / (name + '.jsonl')
        path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
        folder = self.root / name / 'subagents'
        for agent_id, meta, agent_rows in agents:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / ('agent-%s.jsonl' % agent_id)).write_text(
                ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in agent_rows), encoding='utf-8')
            if meta is not None:
                (folder / ('agent-%s.meta.json' % agent_id)).write_text(json.dumps(meta), encoding='utf-8')
        return str(path)

    def buckets(self, analyzed):
        return {entry['bucket']: entry for entry in analyzed['main']}

    def test_one_request_uses_field_maximum_and_falls_back_to_other_keys(self):
        analyzed = phase_cost.analyze(self.session([
            assistant(usage(10, 5, 100, 7), message_id='m1'),
            assistant(usage(10, 5, 100, 7), message_id='m1'),
            assistant(usage(0, 0, 0, 0), message_id='m1'),
            assistant(usage(3, 2), request_id='r1'),
            assistant(usage(3, 2), request_id='r1'),
            assistant(usage(1, 1), uuid='u1'),
            assistant(usage(1, 1), uuid='u2'),
            {'type': 'assistant', 'message': {'content': []}},
            'not a row',
        ]))
        bucket = self.buckets(analyzed)['pre']
        self.assertEqual(bucket['requests'], 4)
        self.assertEqual(bucket['tokens'], {'input': 15, 'output': 9, 'cacheRead': 100, 'cacheWrite': 7})
        self.assertEqual(analyzed['outsideWorkflowShare'], 1.0)
        self.assertEqual(analyzed['unattributedShare'], 0.0)

    def test_phase_markers_and_separate_runs(self):
        state = '/tmp/harness-workflow-x/workflow-state.md'
        replace = ('cd /tmp/harness-workflow-x && python3 - <<\'EOF\'\np=\'workflow-state.md\'\ns=open(p).read()\n'
                   's=s.replace("Phase 6.2 - 구현 Green (agent: x)","Phase 8 - 품질 루프 iteration 1 (agent: y)")\nEOF')
        analyzed = phase_cost.analyze(self.session([
            assistant(usage(1, 1), message_id='a'),
            assistant(usage(1, 1), [bash('t1', 'python3 %s/assets/workflow_run.py" create --cwd /w --mode be' % PLUGIN)], message_id='b'),
            assistant(usage(1, 1), [('t2', 'Write', {'file_path': state, 'content': '# Workflow State\n\n## Current Phase\nPhase 5 - 시작\n\n## Remaining Phases\nPhase 6.1 - Red\n'})], message_id='c'),
            assistant(usage(1, 1), [('t3', 'Edit', {'file_path': state, 'old_string': 'Phase 5 - 시작', 'new_string': 'Phase 6.2 - 구현 Green (agent: x)'})], message_id='d'),
            assistant(usage(1, 1), [bash('t4', replace)], message_id='e'),
            assistant(usage(1, 1), [bash('t5', 'cd /tmp/harness-workflow-x && grep -n "Current Phase\\|Phase 6" workflow-state.md')], message_id='f'),
            assistant(usage(1, 1), [agent('t6', '상태 파일: x\n현재 Phase: Phase 8.4.\n남은 Phase: Phase 8.5~8.8, Phase 9')], message_id='g'),
            assistant(usage(1, 1), [bash('t7', 'python3 x/workflow_run.py resume --state %s' % state)], message_id='h'),
            assistant(usage(1, 1), [bash('t8', 'python3 x/workflow_run.py create --cwd /w --mode fe')], message_id='i'),
            assistant(usage(1, 1), [('t9', 'Edit', {'file_path': state, 'old_string': 'a', 'new_string': 'Phase 8 - 리뷰'})], message_id='j'),
            assistant(usage(1, 1), [bash('t10', 'python3 x/workflow_run.py create --cwd /w --mode be')], message_id='k'),
            assistant(usage(1, 1), message_id='l'),
        ]))
        self.assertEqual({bucket: entry['requests'] for bucket, entry in self.buckets(analyzed).items()}, {
            'pre': 2, 'be:pre': 1, 'be:5': 1, 'be:6.2': 1, 'be:8': 2, 'be:8.4': 2, 'fe:pre': 1, 'fe:8': 1, 'be#2:pre': 1})
        self.assertEqual(round(analyzed['outsideWorkflowShare'], 3), round(2 / 12, 3))
        self.assertEqual(round(analyzed['unattributedShare'], 3), round(3 / 12, 3))

    def test_agents_take_dispatch_bucket_and_parent_phase(self):
        child_prompt = '상태 파일: x\n현재 Phase: Phase 6.2\n남은 Phase: Phase 7'
        analyzed = phase_cost.analyze(self.session(
            [
                assistant(usage(1, 1), [bash('t1', 'python3 x/workflow_run.py create --cwd /w --mode be')], message_id='a'),
                assistant(usage(1, 1), [agent('t2', child_prompt), agent('t3', 'Phase 줄이 없는 리뷰')], message_id='b'),
            ],
            agents=[
                ('a1', {'agentType': 'be-harness:workflow-implementer', 'description': '구현', 'toolUseId': 't2'}, [
                    prompt(child_prompt),
                    assistant(usage(5, 5, 50), [agent('n1', '하위 작업')], message_id='x1'),
                    assistant(usage(5, 5, 50), message_id='x1'),
                    assistant(usage(2, 2), message_id='x2'),
                ]),
                ('a2', {'agentType': 'general-purpose', 'description': '하위', 'toolUseId': 'n1'}, [
                    prompt('하위 작업'), assistant(usage(1, 1), message_id='y1')]),
                ('a3', {'agentType': 'general-purpose', 'description': '리뷰 | 범위', 'toolUseId': 't3'}, [
                    prompt('Phase 줄이 없는 리뷰'), assistant(usage(4, 4), message_id='z1')]),
                ('a4', None, [prompt('meta 없음'), assistant(usage(3, 3), message_id='w1')]),
                ('a5', {'agentType': 'fork', 'description': 'fork', 'toolUseId': 'gone'}, [
                    assistant(usage(2, 2), message_id='v1'), prompt('현재 Phase: Phase 9')]),
            ]))
        rows = {row['id']: row for row in analyzed['agents']}
        self.assertEqual([row['id'] for row in analyzed['agents']], ['a1', 'a2', 'a3', 'a4', 'a5'])
        self.assertEqual((rows['a1']['bucket'], rows['a1']['phase'], rows['a1']['requests']), ('be:6.2', '6.2', 2))
        self.assertEqual(rows['a1']['tokens'], {'input': 7, 'output': 7, 'cacheRead': 50, 'cacheWrite': 0})
        self.assertEqual((rows['a2']['bucket'], rows['a2']['phase']), ('be:6.2', '6.2'))
        self.assertEqual((rows['a3']['bucket'], rows['a3']['phase']), ('be:6.2', '-'))
        self.assertEqual((rows['a4']['bucket'], rows['a4']['agentType'], rows['a4']['phase']), ('-', '-', '-'))
        self.assertEqual((rows['a5']['bucket'], rows['a5']['phase']), ('-', '-'))
        self.assertEqual(analyzed['total']['sub'], {'input': 17, 'output': 17, 'cacheRead': 50, 'cacheWrite': 0})
        self.assertIn('리뷰 / 범위', phase_cost.render(analyzed))

    def test_agents_show_assigned_arguments_and_logged_model_effort(self):
        def ran(row, model, effort=None):
            row['message']['model'] = model
            if effort:
                row['effort'] = effort
            return row

        def asked(use_id, **arguments):
            return (use_id, 'Agent', {'subagent_type': 'general-purpose', 'prompt': 'x', **arguments})

        analyzed = phase_cost.analyze(self.session(
            [ran(assistant(usage(1, 1), [asked('t1', model='sonnet', effort='low'), asked('t2', model='opus'), asked('t3')],
                           message_id='a'), 'claude-opus-5-5', 'medium')],
            agents=[
                ('a1', {'toolUseId': 't1', 'model': 'sonnet', 'effort': 'low'}, [
                    ran(assistant(usage(1, 1), message_id='x1'), 'claude-sonnet-5-5', 'low'),
                    ran(assistant(usage(1, 1), message_id='x1'), 'claude-sonnet-5-5', 'low'),
                    ran(assistant(usage(1, 1), message_id='x2'), 'claude-sonnet-5-5', 'low'),
                    ran(assistant(usage(1, 1), message_id='x3'), 'claude-haiku-5-5', 'low'),
                    ran(assistant(usage(1, 1), message_id='x4'), '<synthetic>')]),
                ('a2', {'toolUseId': 't2', 'model': 'opus'}, [ran(assistant(usage(1, 1), message_id='y1'), 'claude-opus-5-5')]),
                # Why: 인자를 안 넣어도 meta.json 의 model 은 상속한 ID 로 채워진다. 배정으로 읽지 않는다.
                ('a3', {'toolUseId': 't3', 'model': 'claude-opus-5-5'}, [assistant(usage(1, 1), message_id='z1')]),
                ('a4', None, []),
            ]))
        rows = {row['id']: (row['assigned'], row['ran'], row['requests']) for row in analyzed['agents']}
        self.assertEqual(rows['a1'], ('sonnet/low', 'sonnet-5-5/low+haiku-5-5/low', 4))
        self.assertEqual(rows['a2'], ('opus/-', 'opus-5-5/-', 1))
        self.assertEqual(rows['a3'], ('-/-', '-', 1))
        self.assertEqual(rows['a4'], ('-/-', '-', 0))
        self.assertEqual(analyzed['mainRan'], 'opus-5-5/medium')
        rendered = phase_cost.render(analyzed)
        self.assertIn('| Phase | 배정 | 실행 | 요청 |', rendered)
        self.assertIn('| sonnet/low | sonnet-5-5/low+haiku-5-5/low | 4 |', rendered)
        self.assertIn('- main 실행 model/effort: opus-5-5/medium', rendered)

    def test_agent_argument_and_phase_counts_use_main_dispatches_inside_a_run(self):
        def asked(use_id, text='x', **arguments):
            return (use_id, 'Agent', {'subagent_type': 'general-purpose', 'prompt': text, **arguments})

        def log(use_id, description, uses=()):
            return (use_id, {'toolUseId': use_id, 'description': description}, [prompt('x'), assistant(usage(1, 1), uses, message_id=use_id)])

        analyzed = phase_cost.analyze(self.session(
            [
                assistant(usage(1, 1), [asked('p1', model='opus', effort='high')], message_id='a'),
                assistant(usage(1, 1), [bash('t1', 'python3 x/workflow_run.py create --cwd /w --mode be')], message_id='b'),
                assistant(usage(1, 1), [asked('t2', model='sonnet', effort='low', description='Phase 8.2+8.3 quality scan.'),
                                        asked('t3', model='opus'), asked('t4'), asked('t6')], message_id='c'),
                assistant(usage(1, 1), [asked('t5', '현재 Phase: Phase 6.2')], message_id='d'),
                assistant(usage(1, 1), message_id='e'),
            ],
            agents=[
                log('p1', 'Phase 9 워크플로우 밖'),
                log('t2', 'Phase 8.2+8.3 quality scan.', [asked('n1', model='opus', effort='max')]),
                log('n1', 'Phase 3 sweep for gaps'),
                log('t3', ' Phase V3 검증'),
                log('t4', 'Phase tracking notes'),
                ('t5', {'toolUseId': 't5', 'description': 'Phase 8.4리뷰'}, [prompt('현재 Phase: Phase 6.2'), assistant(usage(1, 1), message_id='t5')]),
                log('t6', 'review of Phase 8.4리뷰'),
            ]))
        self.assertEqual({row['id']: row['phase'] for row in analyzed['agents']}, {
            'p1': '9', 't2': '8.2+8.3', 'n1': '3', 't3': 'V3', 't4': '-', 't5': '6.2', 't6': '-'})
        # Why: main 칸은 프롬프트의 `현재 Phase:` 줄로만 바뀐다. description 은 에이전트 행에만 쓴다.
        self.assertEqual({bucket: entry['requests'] for bucket, entry in self.buckets(analyzed).items()}, {'pre': 2, 'be:pre': 2, 'be:6.2': 1})
        self.assertEqual(analyzed['agentArgs'], {'agents': 5, 'model': 2, 'effort': 1, 'phase': 3})
        rendered = phase_cost.render(analyzed)
        self.assertIn('model 2/5 · effort 1/5', rendered)
        self.assertIn('- Phase 표시가 있는 에이전트: 3/5', rendered)

    def test_tool_table_counts_skill_documents_by_method(self):
        tdd = PLUGIN + '/references/tdd.md'
        body = 'Base directory for this skill: %s\n\n# Start Workflow' % PLUGIN
        analyzed = phase_cost.analyze(self.session(
            [
                {'type': 'user', 'isMeta': True, 'message': {'role': 'user', 'content': [{'type': 'text', 'text': body}]}},
                assistant(usage(1, 1), [
                    ('r1', 'Read', {'file_path': tdd}),
                    bash('r2', 'B=%s; sed -n 1,80p $B/references/tdd.md; cat $B/references/quality-loop.md' % PLUGIN),
                    bash('r3', 'python3 x/workflow_results.py record --event -'),
                    bash('r4', 'grep -n Phase /tmp/run/workflow-state.md'),
                    ('r5', 'Read', {'file_path': PLUGIN + '/assets/risk_facts.py'}),
                    agent('r6', '리뷰'),
                ], message_id='a'),
                result('r1', 'x' * 30), result('r2', '가' * 10), result('r3', 'ok'), result('r4', 'abcd'),
                result('r5', 'py'), {'type': 'user', 'message': {'content': [
                    {'type': 'tool_result', 'tool_use_id': 'r6', 'content': [{'type': 'text', 'text': 'done'}]}]}},
            ],
            agents=[('a1', {'agentType': 'general-purpose', 'description': '리뷰', 'toolUseId': 'r6'}, [
                prompt('리뷰'), assistant(usage(1, 1), [('s1', 'Read', {'file_path': tdd})], message_id='b'), result('s1', 'yy')])]))
        table = {(row['side'], row['kind'], row['doc'], row['method']): (row['calls'], row['bytes']) for row in analyzed['tools']}
        self.assertEqual(table, {
            ('main', 'skills-doc', 'be-harness/skills/start-workflow/SKILL.md', 'body'): (1, len(body.encode())),
            ('main', 'skills-doc', 'be-harness/skills/start-workflow/references/tdd.md', 'read'): (1, 30),
            ('main', 'skills-doc', 'references/quality-loop.md+references/tdd.md', 'bash'): (1, 30),
            ('main', 'results', '', ''): (1, 2),
            ('main', 'state', '', ''): (1, 4),
            ('main', 'other:Read', '', ''): (1, 2),
            ('main', 'agent', '', ''): (1, 4),
            ('sub', 'skills-doc', 'be-harness/skills/start-workflow/references/tdd.md', 'read'): (1, 2),
        })

    def test_cost_state_uses_last_row(self):
        cost = lambda value: {'type': 'cost-state', 'modelUsage': {
            'm1': {'inputTokens': value, 'outputTokens': 10, 'cacheReadInputTokens': 0, 'cacheCreationInputTokens': 0},
            'm2': {'inputTokens': 5, 'outputTokens': 0, 'cacheReadInputTokens': 40, 'cacheCreationInputTokens': 0}}}
        analyzed = phase_cost.analyze(self.session([cost(1), assistant(usage(10, 5, 20), message_id='a'), cost(20)]))
        self.assertEqual(analyzed['costStateDiff'], {'input': 15, 'output': 5, 'cacheRead': 20, 'cacheWrite': 0})
        self.assertEqual(analyzed['costStateCoverage'], {'input': 0.4, 'output': 0.5, 'cacheRead': 0.5, 'cacheWrite': None})
        self.assertIn('40% | 50% | 50% | -', phase_cost.render(analyzed))

    def test_cli_handles_empty_log_json_and_missing_file(self):
        empty = self.session([], name='empty')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(phase_cost.main([empty, '--json']), 0)
        parsed = json.loads(out.getvalue())
        self.assertEqual((parsed[0]['main'], parsed[0]['agents'], parsed[0]['unattributedShare'], parsed[0]['costStateDiff']), ([], [], 0.0, None))
        self.assertEqual(parsed[0]['agentArgs'], {'agents': 0, 'model': 0, 'effort': 0, 'phase': 0})
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(phase_cost.main([empty]), 0)
            self.assertEqual(phase_cost.main([str(self.root / 'missing.jsonl')]), 2)
        self.assertIn('### 표 1. 에이전트', out.getvalue())
        self.assertIn('phase_cost error', err.getvalue())


if __name__ == '__main__':
    unittest.main()
