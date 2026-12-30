"""Deterministic preventative plans. No command parsing, tool execution or project edits."""
from collections import defaultdict
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from uuid import uuid4

from migration_prevention import Forecast
import project_backup as backup


# Stable finding codes keep planning independent of presentation wording.
RULES = {
    'inspection': (0,'Inspect missing evidence',
        'Check unreadable, unsupported or oversized declarations against the source.',
        'Account for each inspection gap before relying on the remaining plan.'),
    'manager': (1,'Resolve manager ownership',
        'Identify the authoritative workspace and manager from source history. Reconcile conflicting declarations in a working copy.',
        'Regenerate the ZIP and confirm the setup hold has cleared.'),
    'pins': (2,'Reconcile Python pins',
        'Compare unconditional pins in requirements.txt. Choose one compatible release per distribution in a source copy.',
        'Repackage and recheck the pins. Confirm an isolated dependency resolution succeeds.'),
    'lock': (3,'Check npm lock alignment',
        'Check workspace links and overrides. If versions disagree, regenerate the lock in a source copy with the intended manager.',
        'Review the diff, package the corrected source and confirm direct dependencies match the new lock.'),
    'runtime': (4,'Check destination tool',
        'Confirm the required tool version and select a compatible installation on the destination.',
        'Repeat Check this PC and review the detected version against the requirement.'),
    'interpreter': (4,'Check Python runtime',
        'Compare the Python declaration with the interpreter used by Library Sorter. Select a compatible interpreter.',
        'Reopen build review and verify the interpreter version and executable fingerprint.'),
    'setup': (5,'Review package setup',
        'Check the parent workspace and required lockfile before selecting a package source.',
        'Verify the manager, workspace and dependency inputs in the environment checklist.'),
    'packages': (6,'Prepare offline packages',
        'Confirm which dependencies the entry needs. Prepare them separately from the verified ZIP if needed.',
        'Reopen build review with the prepared folder and verify its receipt against this ZIP.'),
    'manual': (7,'Review evidence',
        'Compare the finding with the current source before proposing a change.',
        'Repeat preflight and document any unresolved uncertainty.'),
    'history': (8,'Check recurring signal',
        'Look for the same condition in this project. Leave the source unchanged unless current evidence confirms it.',
        'Check the affected stage in a disposable trial. A build pass does not verify launch.')
}


@dataclass(frozen=True)
class Step:
    number: int
    priority: str
    scope: str
    tool: str
    rule: str
    title: str
    action: str
    verify: str
    after: tuple
    findings: tuple


@dataclass(frozen=True)
class Plan:
    forecast: Forecast
    steps: tuple

    def document(self):
        f = self.forecast
        return dict(schema=1,kind='preventative-plan',package_sha256=f.digest,entry=f.entry,
                    executable_sha256=f.executable,environment_sha256=f.environment,
                    destination_checks=f.checked_pc,history_scope=f.history,
                    changes_applied=False,build_tested=False,
                    steps=[asdict(s) for s in self.steps])


def build(forecast):
    groups = defaultdict(set)
    for finding in forecast.rows:
        rule = 'history' if finding.level=='History' else finding.rule
        if rule not in RULES:
            rule = 'manual'
        groups[rule,finding.scope,finding.tool].add(finding)

    steps = []
    local = defaultdict(list)
    runtimes = defaultdict(list)
    inspection = []
    def add(priority,scope,tool,rule,title,action,verify,after,findings=()):
        steps.append(Step(len(steps)+1,priority,scope,tool,rule,title,action,verify,
                          tuple(sorted(set(after))),findings))

    def order(key):
        rule,scope,tool = key
        priority = 0 if any(f.level=='Conflict' for f in groups[key]) else 1
        # Resolve inspection gaps and manager ambiguity ahead of dependent conflicts.
        phase = 0 if rule=='inspection' else 1 if rule=='manager' else 2
        return (phase,priority,RULES[rule][0],scope,tool)

    for key in sorted(groups,key=order):
        rule,scope,tool = key
        _,title,action,verify = RULES[rule]
        findings = tuple(sorted(groups[key],key=lambda f:(f.level,f.title,f.evidence,f.advice)))
        priority = 'Conflict' if any(f.level=='Conflict' for f in findings) else 'Review'
        if rule=='setup':
            title = f'Review {tool} setup'
        elif rule=='manager':
            title = f'Confirm {tool} manager'
        elif rule=='runtime':
            title = 'Check '+findings[0].title
        after = list(inspection)
        if rule=='history':
            priority = 'Optional'
            after = []
        elif rule in ('pins','lock','setup','packages'):
            after.extend(local[scope,tool])
            after.extend(runtimes[tool])
        add(priority,scope,tool,rule,title,action,verify,after,findings)
        if rule=='inspection':
            inspection.append(len(steps))
        elif rule in ('runtime','interpreter'):
            runtimes[tool].append(len(steps))
        elif rule in ('manager','pins','lock','setup'):
            local[scope,tool].append(len(steps))

    # History alone must never require edits or block validation.
    required = [s.number for s in steps if s.priority!='Optional']
    if not forecast.entry and not forecast.checked_pc:
        add('Verify','This PC','','destination','Check destination',
            'Use Check this PC after reviewing which installed tools will be probed.',
            'Review any version conflicts and refresh this plan before import.',inspection)
        required.append(len(steps))
    add('Verify',forecast.entry or 'ZIP','','validate','Repeat preflight',
        'Reopen build review for the same entry and recheck the tool and package fingerprints.'
        if forecast.entry else 'Reopen import preview with the reviewed ZIP and destination. Check the package fingerprint.',
        'Regenerate this plan after any input change. Resolve new conflicts and account for remaining gaps.',required)
    add('Verify',forecast.entry or 'Project','','trial','Verify in a disposable copy',
        'Review the commands and approve a disposable build only if appropriate.' if forecast.entry else
        'After trusted import and file validation, review the commands and approve a disposable build only if appropriate.',
        'Check the build receipt. Verify launch separately if required. Keep the original until validation succeeds.',
        [len(steps)])
    return Plan(forecast,tuple(steps))


def save(plan,folder):
    folder = Path(folder)
    backup.directory(folder)
    if any(folder.is_relative_to(p) for p in plan.forecast.protected) or any(
            p.casefold()==backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Save outside the migration, prepared environment and backup vault.')
    path = folder/f'Preventative-plan-{uuid4().hex}.json'
    data = json.dumps(plan.document(),indent=2).encode()
    backup.write_file(path,lambda out:out.write(data))
    return path
