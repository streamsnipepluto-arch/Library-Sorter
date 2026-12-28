# Library Sorter 03.09 integration audit

**Status — INCOMPLETE** on December 28, 2026. The packaged audit ran all 290 checks under Linux with Python 3.12.16 in 13.594 seconds. There were 289 passes, zero failures, zero errors and one skip. The audit returned exit code 2. The native Tk smoke test could not create a display, so Windows sign-off remains open.

## Findings and changes

| Finding | Change | Evidence |
| --- | --- | --- |
| A later file could hit a destination conflict after an earlier file had already moved. | The weekly plan checks all selected signatures, volumes, overlapping paths, existing targets, project boundaries and linked destinations before opening its receipt. | A conflict introduced at the final target stopped the batch. Both originals and the conflicting file stayed intact. |
| A second instance could change destinations or other filing settings while the first held a preview. | Compare the saved settings before and after scanning and again before a weekly transfer. | Changing a document mapping blocked the approved stale plan. A new solution file also prevented transfer. |
| Weekly file operations did not hold the lock used by folder transfers and rollback. | Use the same local operation lock for checked files, project copies and folder creation. | An occupied lock prevented a new weekly receipt and kept the original in place. |
| Historical files with no possible current match were hashed again. | Restrict weekly content comparisons to sizes present among eligible current rows. | The regression case below also confirms that a renamed duplicate still receives a duplicate hold. |

### Combined workflow

The [integration suite](test_integration.py) used disposable files and a separate SQLite database. It discovered a CS 140 folder, approved a mapping, moved an assignment, held a duplicate and copied both parts of a phone Live Photo. The next run proposed no repeat transfers. A single receipt restored the moved original and removed the copies from their filed locations, retaining recovery copies. Repeating undo did nothing. A separate test occupied an original path, verified that the new file survived undo, then cleared the conflict and completed the retry.

This is a per-file journal. Preflight cannot eliminate changes after checking or make the batch atomic. If a transfer fails partway through, inspect Results and Recovery before retrying. Existing project detection is heuristic. Keep backups of linked media.

### Incremental scan comparison

The fixture used 1,000 distinct four-byte files with recorded destinations and one new file of a different size. On this machine, the incremental run made 1,000 digest calls before the change and zero afterward. Single observed runs took 0.501 s and 0.294 s respectively. The call count is the regression criterion. These timings do not predict large-video throughput. The scanner still checks metadata and can hash many files with equal sizes. The separate Duplicates workflow retains its original scope.

## Windows acceptance checklist

Use fresh disposable folders, close other copies of the app, and keep real source folders out of the manual test.

- [ ] Extract the full ZIP and run **Test.cmd**. Check that the report says **PASSED**, including the native window test. The test now invokes Organize my files and Review plan with approval declined. The report lists the five slowest checks.
- [ ] Run **Start.cmd**. At normal Windows scaling and a smaller window size, confirm the source buttons, review controls, counts and paths are visible. Visit all seven pages.
- [ ] Set one test source to Cleanup and Move. Use a disposable document older than five minutes. Set a second source to Phone and Copy with a disposable dated still and matching MOV. Verify that declining approval changes nothing.
- [ ] Confirm the per-action counts, approve only the test rows, inspect the actual output files and rerun. Expect no repeat work. Undo the weekly receipt. Verify original names, paths and contents.
- [ ] Separately test **Transfers** with a disposable folder on a physical external drive. Compare contents, reconnect the drive and test Recovery. Weekly individual files stay on their source drive.

Physical drives, Windows copy and rename semantics, visual layout and native dialogs were not verified in the Linux run. The integration tests used a no-overwrite rename substitute on Linux. Automated cross-drive checks use simulated volume identities.
