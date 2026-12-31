# Development backup roadmap

This track covers project backups in the Windows desktop pilot. Playback and media
production use independent milestone numbers.

| Milestone | Status | Acceptance evidence |
| --- | --- | --- |
| 05.54 · Development backup compatibility | Pilot tested | Full preview surfaced four blocked entries. A source-only restore matched all 3,916 included files. The next restore added only the expected 38-byte test file. Three snapshots passed vault verification. |
| 05.55 · Backup Reliability & Recovery Intelligence | Implemented in pilot | Parent discovery, mixed scope dashboard, remembered destinations, check history, file comparison and selective recovery. Disposable tests exercise missing and damaged content, interruption, low space and unavailable paths. |
| Next · Windows field validation | Open | Check the scenarios below on a disposable workspace and test a representative restored application. |
| Later · Recovery hardening | Proposed | Measure time and memory on 100,000+ files. Evaluate supervised recovery from abandoned locks and power loss on removable storage. |

## Windows acceptance for 05.55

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
