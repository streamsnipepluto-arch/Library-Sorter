# Development backup and workspace roadmap

This track covers project backups, consolidation and recovery in the Windows desktop pilot. Playback and media
production use independent milestone numbers.

| Milestone | Status | Acceptance evidence |
| --- | --- | --- |
| 05.54 · Development backup compatibility | Pilot tested | Full preview surfaced four blocked entries. A source-only restore matched all 3,916 included files. The next restore added only the expected 38-byte test file. Three snapshots passed vault verification. |
| 05.55 · Backup Reliability & Recovery Intelligence | Implemented in pilot | Parent discovery, mixed scope dashboard, remembered destinations, check history, file comparison and selective recovery. Disposable tests exercise missing and damaged content, interruption, low space and unavailable paths. |
| 05.56 · [Intelligent Project Consolidation & Workspace Cleanup](development-discovery.md#0556--intelligent-project-consolidation--workspace-cleanup) | Implemented in pilot | Group candidate copies, compare files and Git evidence, check a full vault and restore one quarantined copy by receipt. No automatic deletion. |
| Next · Windows field validation | Open | Run the 05.56 disposable trial below, then review a trusted multi-worktree project read-only. Test startup of a representative restored application. |
| Later · Recovery hardening | Proposed | Repeat the 100,000-file Linux exercise on physical Windows storage. Evaluate supervised recovery from abandoned locks and power loss on removable storage. |

## Windows acceptance for 05.56

1. Make two independent disposable project folders containing identical package.json and
   source files. Back up the secondary with **Full project** to a separate location.
2. Review the parent and designate the other copy as primary. Check the backup. Cancel
   once and confirm both folders remain. Repeat, approve and restore from the receipt.
   Compare the restored files and confirm the primary has not changed.
3. Edit a copy and confirm quarantine cannot proceed using the older snapshot. Check
   a linked worktree and its main checkout. Neither should qualify for quarantine.
4. Review active project groups without moving anything. Record unrecognized origins,
   skipped paths, local edits and discrepancies between generated estimates and actual use.

The automated suites include synthetic 30-checkout grouping, a real temporary Git
worktree, backup corruption, changed files, interrupted publication and restore conflicts.

## Windows acceptance for 05.55

The pilot user confirmed the 3,916-file comparison identified one deletion and the
individual restore audit passed. The original workspace still lacked the test file.
The separate Linux scratch trial restored 100,000 files. Windows throughput and
application reconstruction remain open.

1. Open the backup parent containing only a source vault. Verify all, close and reopen.
   Confirm the picker remembers the location and timestamps remain visible while current
   status returns to Unchecked. Add a disposable full vault alongside it and verify
   the scope labels, latest filters and separate stored-byte totals.
2. Compare the newest 3,916-file snapshot to the 3,917-file one. Expect only
   `LibrarySorter-Test.txt` under Deleted. Recover it to a new private folder and check
   the original 38 bytes. Confirm the live workspace still lacks the file.
3. In a disposable project, snapshot an edit of equal length. Recover both versions
   separately. Check byte equality against the two inputs.
4. Restore an entire trusted source snapshot in isolation. Review dependency guidance,
   rebuild missing packages and outputs, run tests and launch with test data.
   Record startup separately from file verification.

Run `python -B -m unittest test_backup_dashboard test_project_backup test_qt_development`
in the desktop environment. Corruption and abrupt-exit tests use temporary vaults.
Never inject faults into a real backup. A forced process exit cannot simulate every
storage failure or prove power-loss durability.
