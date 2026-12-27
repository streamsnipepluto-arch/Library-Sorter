# Library Sorter

A local Windows 11 desktop app for organizing documents, standalone media and creative projects. Preview suggestions, correct uncertain matches, then copy or move only the files you check. Individual files stay on C: or D: on their original drive. Whole projects can be copied to a separate drive. The app runs on demand and sends no data over the network.

**Start with disposable files.** The included school and business names are examples. Review the [folder layout](folders.txt) before creating all 182 folders on each drive.

## First run

1. Extract the ZIP or clone this repository. Install [Python 3.10 or newer](https://www.python.org/downloads/windows/) with Tcl/Tk and the Python launcher. No additional packages are required.
2. Double-click [Start.cmd](Start.cmd). Remove the default sources from the list and add a small test folder outside the repository. Removing a source leaves its files intact.
3. Put some nonempty sample documents there and click **Preview sort**. Preview writes a local report. It does not create the destination tree or transfer documents.
4. Select a row to inspect both paths. Use **Assign selected** to correct a suggestion or resolve a **Review** row. Assignment checks those rows. Clear the search and switch to **Checked** before confirming because checks persist across filters.
5. Try **COPY** first. Check **Results** and open the copies. A same-drive copy offers no protection against disk failure. Make an independent backup before using **MOVE**.

See [READ-FIRST.txt](READ-FIRST.txt) for supported extensions, default sources and exclusions.

## How suggestions work

For documents, the classifier uses the filename and parent folders. It does no OCR or content analysis. A parent folder can change a match, so try these examples in a neutral folder such as `C:\SortDemo`.

| Sample file | Expected preview |
| --- | --- |
| `CS101 HW3.docx` | City College → Fall 2026 → CS 101 → Assignments |
| `Acme Studios Invoice.pdf` | Acme Studios → Financial |
| `MATH 202 notes.txt` | Review until the semester is clear |
| `Resume tax return.pdf` | Review because a sensitive keyword takes priority |
| `clip.mov` | Videography, unless a project marker is detected |

Detection is incomplete. Keep sensitive, cloud-synced and live project folders out of the scan. A project marker can exclude an entire folder. Check the preview report if files appear to be missing.

## Creative work

| Workflow | Examples | What happens |
| --- | --- | --- |
| Preview sort | CR3, NEF, JPEG, MOV, MP4, WAV, FLAC, SVG, STL, 3MF, G-code | Suggest a folder by extension. Verify files are independent before moving. |
| Copy project folder | Blender scenes, OBJ and MTL pairs, video timelines, DAW sessions, RAW and XMP sets | Select the whole folder and a destination parent. Copy into a new subfolder with the same name. Originals stay in place. |

See [creative.py](creative.py) for the extension lists. Preview skips folders containing recognized project markers, sidecars, companion media with the same stem or common resource directories. The check runs again before individual transfers. A marker can exclude the whole source. See **Reports** for exclusions.

**Treat project detection as a warning system.** It cannot discover every reference, image sequence or library outside the selected tree. Close editing apps. Collect external dependencies into the project first. Use **Copy project folder** to preserve relative paths and empty directories. It includes unknown file types and refuses detected links, excluded entries and existing destinations. It does not rewrite absolute paths or pack external files. Open the new copy and check textures, footage, fonts and audio before relying on it.

## Receipts and undo

Each new operation commits its plan to a local SQLite database before changing files. Completed entries record destination identity and, for files, a SHA-256 digest. JSON Lines reports are readable exports. Editing them does not change the undo plan.

1. Open **Receipts & undo** even after restarting. Select a batch and choose **View receipt** to inspect the paths. Undo the newest dependent batch first.
2. Reconnect the original drives at the same letters. Choose **Undo selected receipt** and confirm. The batch runs in reverse file order, then removes empty directories from the bottom up.
3. Review skipped entries. Resolve occupied paths or reconnect missing drives and retry. Already undone entries are ignored.

| Action | Undo behavior |
| --- | --- |
| Move | Return an unchanged file to the original path only when vacant. |
| Copy | Confirm the original still matches. Rename the verified copy into `.LibrarySorter-Recovery` beside the source, without creating another copy. |
| Project copy | Retain verified copies under the chosen destination parent in `.LibrarySorter-Recovery/<batch>/<project>/`. |
| Folder creation | Remove only matching, empty folders the batch created. |

**Undoing a copy does not reclaim disk space.** Recovery folders keep the data. If a file changed, a path is occupied or an original disappeared, inspect the remaining files. A partial undo can leave a project split between the destination and recovery directory. The original project remains in place.

Keep `%LOCALAPPDATA%\LibrarySorter\Reports\history.sqlite3` private and intact. Deleting the database loses automatic undo. Earlier session-only reports cannot be imported. After interruption, inspect entries marked planned, undoing or uncertain against source, target and recovery paths. Never assume a planned transfer finished. Failed transfers may leave partial files. No automatic rollback can recover data lost to drive failure. Keep independent backups.

Copies check for 1 GiB of remaining space and verify content. Existing names are skipped. No duplicate cleanup runs. Keep reports, paths and screenshots containing private names out of public issues.

## Customize and test

[folders.txt](folders.txt) uses one line per parent, with children separated by pipes. For example, `08_Resources|Books|Manuals` adds two choices under Resources. Course folders like `CS_101` receive the subfolders defined in `SUBS`.

Adding a folder makes it available for manual assignment. Automatic routing also requires a matching destination in [sorter.py](sorter.py). Update `CLASSES`, the term checks in `classify()` and the folder tree together when changing semesters. Keep personal edits local.

Run the [tests](test_sorter.py) from the repository root.

```powershell
py -3 -m unittest -v
```

The [recovery tests](test_recovery.py) and classifier tests use temporary directories and simulate Windows rename behavior. They do not exercise the GUI or physical drives. On Windows, verify preview, copy, collision handling and move/undo with disposable files before sorting a real collection.
