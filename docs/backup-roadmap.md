# Development backup and workspace roadmap

This track covers project backups, consolidation and recovery in the Windows desktop pilot. Playback and media
production use independent milestone numbers.

| Milestone | Status | Acceptance evidence |
| --- | --- | --- |
| 05.54 · Development backup compatibility | Pilot tested | Full preview surfaced four blocked entries. A source-only restore matched all 3,916 included files. The next restore added only the expected 38-byte test file. Three snapshots passed vault verification. |
| 05.55 · Backup Reliability & Recovery Intelligence | Implemented in pilot | Parent discovery, mixed scope dashboard, remembered destinations, check history, file comparison and selective recovery. Disposable tests exercise missing and damaged content, interruption, low space and unavailable paths. |
| 05.56 · [Intelligent Project Consolidation & Workspace Cleanup](development-discovery.md#0556--intelligent-project-consolidation--workspace-cleanup) | Implemented in pilot | Group candidate copies, compare files and Git evidence, check a full vault and restore one quarantined copy by receipt. No automatic deletion. |
| 05.57 · [Intelligent Git Worktree Management & Dependency Reclamation](development-discovery.md#0557--intelligent-git-worktree-management--dependency-reclamation) | Implemented in pilot | Git storage hierarchy, branch ancestry, detached commit protection, repeated dependency measurement, approved cleanup and recovery receipts. |
| 05.58 · [Shared Dependency Intelligence & Environment Reconstruction](development-discovery.md#0558--shared-dependency-intelligence--environment-reconstruction) | Implemented in pilot | Compare npm inputs and package differences, share verified vault objects, review dormant checkouts, measure source-drive changes and reconstruct an absent dependency tree. |
| 05.59 · [Live GitHub Synchronization & Publication Audit](development-discovery.md#0559--live-github-synchronization--publication-audit) | Implemented in pilot | Opt-in branch inventory, cross-branch reachability and unpublished counts, detached HEAD evidence, working file review and incomplete checks. |
| LIB-API-001 · [Shared Berserk Storage API v1](https://github.com/streamsnipepluto-arch/Library-Sorter/pull/60) | Separate review against `main` | Versioned asset references, integrity checks, dependency holds and archive and restore previews. [Windows validation and integration milestones](https://github.com/streamsnipepluto-arch/Library-Sorter/blob/241b97833bfa32af4b669b69131bcd7e5da6b02f/ROADMAP.md) remain open. No runtime changes in this pilot. |
| Next · Windows field validation | Open | Compare live GitHub results with a trusted repository. Validate cleanup and reconstruction separately on disposable checkouts. |
| Later · Recovery hardening | Proposed | Repeat the 100,000-file Linux exercise on physical Windows storage. Evaluate supervised recovery from abandoned locks and power loss on removable storage. |

## Windows acceptance for 05.59

The 05.58 field review found 29 checkouts, six npm input sets and two shared
sets. Dependency matches provide no evidence of publication.

1. Confirm GitHub CLI access to the intended repository and select the trusted
   family. Decline the prompt once. Confirm there is no live request.
2. Approve a read. Match live tips against GitHub. Inspect the detached checkout
   for a named containing branch. Check the host for local changes and ignored paths.
3. On a disposable clone, compare a local commit with a branch containing it
   under another name. Expect zero unpublished commits for that tip. Make a new
   private commit and verify that the count increases. Check untracked paths.
4. Repeat offline. Expect unknown coverage. Confirm local refs, index and test
   files are preserved. Record field findings separately before any cleanup.

## Windows acceptance for 05.58

The 05.57 field scan detected 29 checkouts, one detached HEAD, 2.68 GiB of
generated data and 2.56 GiB of extra logical copies. Actual recovery remains unmeasured.

1. Compare two disposable linked npm installations using the same inputs. Change a
   pinned version in a third and confirm the comparison identifies the difference.
2. Cache the two matching installations to one private vault. Verify that the
   second preview counts only newly encountered bytes. Confirm neither tree changed.
3. Review an idle linked checkout. Cancel once after caching and confirm the
   original remains. Repeat with approval. Record allocation, both signed free-space
   changes and the receipt. Ensure the host and neighboring checkout are unchanged.
4. Rescan and reconstruct the missing folder. Compare every relative file path and
   hash. Run a trusted application smoke test separately. Verify that an occupied
   folder, changed input and damaged disposable vault each prevent reconstruction.

## Windows acceptance for 05.57

1. In a trusted test workspace, compare the Git worktree list with the dashboard.
   Confirm that the main checkout and linked worktrees share a family and an independent
   clone of the same origin remains separate. Check a detached commit with containing
   branches and another with no references. Neither may be retired.
2. Select a local integration branch, compare the merged and unmerged lists and
   inspect branch tips without checkouts. Test blockers for locks, a missing cached
   remote tip, an untracked file and changed work after preview.
3. On a disposable workspace only, create two ignored dependency folders with known
   repeated bytes. Confirm the extra logical copies calculation, stop before the
   second approval and check that the files remain. Approve one test folder,
   recover a separate copy and compare the bytes. Measure actual free space separately.
4. Retire a disposable clean merged linked checkout. Verify the branch remains, try
   recovery with an occupied destination, then recreate at a free path. Verify that
   moving the branch tip blocks recreation while separate file recovery still works.
5. Review the active workspace read-only. The 05.56 pilot observed 30 checkouts
   sharing an origin. Git reported 29 in the game family, including one detached
   checkout. The independent website clone belongs in its own family. Multiple
   branches contained the detached tip. This does not establish recovery of local edits.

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
