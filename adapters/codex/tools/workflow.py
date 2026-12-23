#!/usr/bin/env python3
"""Native workflow adapter. Runs local policy helpers only, never a model or project command."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
MODULES = {role: ROOT / 'modules' / product for role, product in CATALOG['modules'].items()}
CORE = MODULES['common'] / 'skills/start-workflow/assets'
TIERS = ('quick', 'light', 'standard')


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runs = load(CORE / 'workflow_run.py')
policy = load(CORE / 'workflow_policy.py')
config = load(CORE / 'harness_config.py')
results = load(CORE / 'workflow_results.py')
scope = load(CORE / 'workflow_scope.py')
profile = load(MODULES['be'] / 'skills/config/assets/profile.py')


def marked_overlays(cwd):
    for role, base in (('mm', 'be'), ('hd', 'fe')):
        path = cwd / '.claude' / MODULES[base].name
        for name in ('common.md', 'skills/start-workflow.md'):
            item = path / name
            if item.is_file() and re.search(r'<!--\s*overlay-source:\s*' + MODULES[role].name + '@',
                                            item.read_text(encoding='utf-8')):
                yield role
                break


def route(args, saved=None):
    flags = policy.flag_values(args.request)
    if any(flag in flags for flag in ('--codex', '--codex-models')):
        raise ValueError('Claude delegation flags are not native host options')
    if '--resume' in flags:
        raise ValueError('use resume --state with the absolute workflow-state.md path')
    if any(flag in flags for flag in ('--no-tdd', '--tier', '--hard', '-h')) and saved:
        raise ValueError('resume must use the saved flags')
    overlays = set(marked_overlays(args.cwd)) if not saved else set()
    overlays.update(role for role in ('mm', 'hd') if '--' + role in flags)
    if saved:
        overlays.add(saved['resume_route_target'])
    available = {}
    for role in ('be', 'fe', 'mm', 'hd'):
        if role in ('mm', 'hd') and role not in overlays:
            continue
        item = ROOT / CATALOG['skills'][role + ':start-workflow']['procedure']
        if item.is_file():
            available[role] = str(item)
    decision = policy.route(dict(saved or {}, arguments=args.request, installed=available, detected_domain=args.domain))
    if decision['status'] != 'READY':
        raise ValueError(decision['status'])
    decision['guide'] = str(MODULES[decision['domain'] if decision['domain'] != 'fs' else 'common']
                            / 'skills/start-workflow/references')
    if decision['domain'] == 'fs':
        selected = saved.get('resume_overlays') if saved else [MODULES[role].name for role in sorted(overlays)]
        decision['fullstack_overlays'] = selected
        decision['overlay_roots'] = {name: str(ROOT / 'modules' / name) for name in selected or ()}
    if decision['overlay']:
        decision['dispatch'] = available[decision['domain']]
        module = MODULES[decision['overlay']]
        overlay = policy.sources(dict(plugin=module.name, cwd=str(args.cwd), plugin_root=str(module),
                                      files=['overlay/common.md', 'overlay/start-workflow.md']))
        if overlay['status'] != 'READY':
            raise ValueError(overlay['status'])
        decision['overlay_sources'] = overlay
    return decision, flags


def test_plans(profiles, steps, tier):
    return {domain: config.test_plan(domain, tier, steps, resolved) for domain, resolved in profiles.items()}


def prepare(args):
    decision, flags = route(args)
    domain = decision['domain']
    domains = ('be', 'fe') if domain == 'fs' else (domain,)
    profiles = {key: profile.resolve(args.cwd, key) for key in domains}
    enabled = profiles.get('be', {}).get('values', {}).get('e2eEnabled')
    resolved = config.resolve(args.cwd, 'none', 'default', enabled, host='codex')
    tier = 'standard' if domain == 'fs' else args.effective_tier
    plan = {'route': decision, 'host': 'codex', 'tier': tier, 'tdd': '--no-tdd' not in flags,
            'flags': resolved['flags'], 'diagnostics': resolved['diagnostics'],
            'external_review': {k: v for k, v in resolved['reviewers'].items() if v != 'codex'},
            'profiles': {key: {k: p[k] for k in ('profile_source', 'profile_path', 'diagnostics')}
                         for key, p in profiles.items()}}
    plan['tests'] = test_plans(profiles, plan['flags']['STEPS'], tier)
    return plan, profiles


def remaining(mode, tdd):
    module = MODULES['common' if mode == 'fs' else mode]
    template = 'contract-templates.md' if mode == 'fs' else 'templates.md'
    text = (module / 'skills/start-workflow/references' / template).read_text(encoding='utf-8')
    block = text.partition('\n## Remaining Phases\n')[2].split('\n## ', 1)[0]
    lines = [line for line in block.splitlines() if line.startswith('- Phase ')]
    if not lines:
        raise ValueError('no phases in template')
    return '\n'.join(line for line in lines if tdd or '(Red)' not in line)


def build_progress(mode, plan, phases, context):
    current = '4' if mode == 'fe' else '5'
    assigned = [f'| {current} | orchestrator | 현재 세션 | 현재 세션 | IN_PROGRESS |']
    pending = re.findall(r'^- Phase ([0-9.]+):', phases, re.M)
    if len(pending) != len(phases.splitlines()):
        raise ValueError('invalid phase template')
    assigned.extend(f'| {number} | - | - | - | PENDING |' for number in pending)
    results = ['| Phase | Status | 결과 요약 | 진단 |', '|-------|--------|----------|------|']
    if not plan['tdd']:
        red = str(int(current) + 1) + '.1'
        results.append(f'| {red} | SKIPPED:USER_OPT_OUT | --no-tdd | - |')
    sections = {
        'Verification Tier': '- 유효 티어 ' + plan['tier'],
        'Current Phase': f'Phase {current} - 자율 실행 시작 (orchestrator)',
        'Phase Assignments': '| Phase | Agent | Model | Effort | Status |\n|-------|-------|-------|--------|--------|\n'
                             + '\n'.join(assigned),
        'Phase Results': '\n'.join(results),
    }
    output = ''
    for name, body in sections.items():
        existing = re.findall(r'^## ' + name + r'[ \t]*$', context, re.M)
        if len(existing) > 1:
            raise ValueError('duplicate state section: ' + name)
        if not existing:
            output += '\n## ' + name + '\n' + body + '\n'
    return output


def read_context(path):
    text = path.read_text(encoding='utf-8-sig').strip()
    if re.search(r'^## (Run|Flags|Remaining Phases|Test Plan|Codex Runtime)\s*$', text, re.M):
        raise ValueError('context contains a reserved state section')
    for name in ('Spec', 'Plan'):
        sections = re.findall(r'^## ' + name + r'[ \t]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
        if len(sections) != 1 or not sections[0].strip():
            raise ValueError('nonempty approved context section required: ' + name)
    return text


def start(args, plan, profiles):
    decision, shared = plan['route'], plan['flags']
    mode = decision['domain']
    context = read_context(args.context)
    phases = remaining(mode, plan['tdd'])
    progress = build_progress(mode, plan, phases, context)
    head = scope.commit(scope.root_dir(args.cwd), 'HEAD')
    entry = dict(host='codex', resume_mode=mode, resume_hard=decision['hard'],
                 resume_publish_policy=decision['publish_policy'], resume_route_target=decision['route_target'])
    if mode == 'fs':
        entry['resume_overlays'] = decision['fullstack_overlays']
    frozen = dict(initial_tier=plan['tier'], steps=shared['STEPS'], start_sha=head,
                  plans={tier: test_plans(profiles, shared['STEPS'], tier)
                         for tier in TIERS[TIERS.index(plan['tier']):]})
    paths = runs.create(args.cwd, mode, runs.profile_value(args.cwd, mode), entry=entry, verification=frozen)
    run_id = paths['RUN_ID']
    results.initialize(paths['RESULTS_FILE'], run_id, decision['domain'], decision['mode'], args.cwd)
    flags = dict(HOST='codex', MODE=mode, RUN_ID=run_id, HARD_MODE=str(decision['hard']).lower(),
                 PUBLISH_POLICY=decision['publish_policy'], ROUTE_TARGET=decision['route_target'],
                 CODEX='none', CODEX_MODELS='N/A', START_SHA=head, **shared,
                 TIER=plan['tier'], TDD=str(plan['tdd']).lower())
    if mode == 'fs':
        flags['FS_OVERLAYS'] = ','.join(decision['fullstack_overlays']) or 'none'
    state = '# Workflow State\n\n## Run\n'
    state += ''.join(f'- {k}: {paths[k]}\n' for k in ('CWD', 'MODE', 'RUN_ID', 'RUN_DIR'))
    state += '\n## Flags\n' + ''.join(f'- {k}: {v}\n' for k, v in flags.items())
    state += '\n## Codex Runtime\n- 상태: N/A\n\n' + context + '\n'
    state += progress
    state += '\n## Test Plan\n```json\n' + json.dumps(plan['tests'], indent=2) + '\n```\n'
    state += '\n## Remaining Phases\n' + phases + '\n'
    with open(paths['STATE_FILE'], 'x', encoding='utf-8') as stream:
        stream.write(state)
    return dict(plan, run=paths, remaining=phases)


def resume(args):
    run = runs.handoff(args.cwd, args.state, 'codex')
    decision, _ = route(args, run['route_input'])
    flags = run['flags']
    plan = {'host': 'codex', 'route': decision, 'run': run, 'remaining': run['remaining']}
    if decision['mode'] == 'build':
        for domain, item in run['tests'].items():
            if 'required' not in item:
                # Older Claude runs saved suites, but did not list build, lint or read-back checks.
                current = profile.resolve(args.cwd, domain)
                updated = config.test_plan(domain, item['tier'], flags['STEPS'], current)
                item['required'] = sorted(set(updated['required']) | set(item['required_tests']))
        plan['tests'] = run['tests']
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('plan', 'start', 'resume', 'gate'):
        cmd = sub.add_parser(action)
        cmd.add_argument('--cwd', type=Path, required=True)
        cmd.add_argument('--domain', choices=('be', 'fe', 'fs'))
        if action in ('plan', 'start'):
            cmd.add_argument('--effective-tier', choices=TIERS, default='standard')
            if action == 'start':
                cmd.add_argument('--context', type=Path, required=True)
        else:
            cmd.add_argument('--state', type=Path, required=True)
    argv = sys.argv[1:]
    split = argv.index('--') if '--' in argv else len(argv)
    args = parser.parse_args(argv[:split])
    args.request = argv[split + 1:]
    try:
        args.cwd = args.cwd.resolve(strict=True)
        if not args.cwd.is_dir():
            raise ValueError('invalid cwd')
        if args.action in ('plan', 'start'):
            plan, profiles = prepare(args)
            output = plan if args.action == 'plan' else start(args, plan, profiles)
        else:
            plan = resume(args)
            output = plan if args.action == 'resume' else runs.gate(plan['run'])
        print(json.dumps(output, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, runs.store.ConfigError) as exc:
        print('workflow blocked: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
