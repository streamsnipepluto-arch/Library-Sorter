# 05.51 · Unified development intelligence integration and system audit

RC1 combines the 05.50 development branch (d010f16) with the 05.00 desktop (267b47d).
Both had added background jobs at the same startup and shutdown points.
The integrated desktop keeps the video, project and migration monitors together.
The two lines also shared the same README insertion point. Both guides remain available.

## Navigation and ownership

Open **Storage → Development hub**. The 12 shortcuts reuse existing dialogs and their approval checks.
The existing direct buttons still work. No new project database or scheduler is needed.

| Overlap | Where to start | Responsibility |
| --- | --- | --- |
| Code projects and Project registry | Code projects for a single scan | Registry owns remembered roots and monitoring |
| Backup schedules and Backup vault | Schedules for timing | Vault owns individual copies, checks and restores |
| Migration lifecycle, history and repair knowledge | Lifecycle for active handoffs | History owns past copies and receipts. Knowledge summarizes recurring issues |
| Recovery center and recovery drills | Center for combined readiness | Drills run isolated recovery trials |
| Policies, effectiveness and optimization | Manage policies for assignments | Effectiveness measures prior actions. Optimization proposes changes for review |

**Check again** reads seven SQLite stores individually. Each row counts its primary table.
Select the row for details. Unused means the file was absent. Review means access, structure,
integrity, declared foreign keys, policy assignment or receipt references need investigation.
Checks are per database. Concurrent updates can change results between reads. The hub does
not establish cross-store freshness, inspect every optional table, verify file bytes or prove
a project will launch. Use Recovery center for verification and a disposable restore for evidence.

## Reproduce the gates

1. Run Start.cmd once to install desktop dependencies. Run Development-Audit.cmd on Windows.
   The underlying command is `python -I -B audit.py --development --ci` with the desktop interpreter.
   The [ordered suite list](../development_audit.py) covers 05.01 through 05.50.
   Missing suites, skips or absent required integration tests prevent a pass. Reports go under
   `%LOCALAPPDATA%\LibrarySorter\Reports`. Exit codes are 0 passed, 1 failed, 2 incomplete.
2. The [integration fixture](../test_development_audit.py) discovers and profiles a project,
   registers it, creates a scheduled backup, verifies it, runs a drill, assigns a policy,
   reviews and executes a schedule change, checks drift and effectiveness, then rolls back.
   It takes the source offline and compares restored bytes. Migration round trips are tested
   separately. Qt route tests mock the destination calls. No real projects are required.
3. Run the general, production, native purge and migration audits separately. Exercise the
   installer and check monitor shutdown. Before rollout, use disposable data for a physical
   two-PC handoff, removable-drive disconnect, restore and launch. Check Windows display scaling.
   Never treat a healthy database as permission to delete originals.

## Scale sample

Run `python -B benchmark_development.py`. One Linux workspace run used 1,200 small Python
projects with two files each, excluding fixture creation. Discovery with profiling took 259 ms,
first refresh 165 ms, unchanged refresh 195 ms, policy plans 75 ms, optimization 15 ms and
store inspection 3 ms. The unchanged pass was slower in this sample. No cache speedup is
assumed. These timings exclude real repositories, drive latency, backup payloads and network I/O.
