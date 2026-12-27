# Library Sorter

A local Windows 11 desktop app for organizing documents on C: and D:. Preview suggestions, correct uncertain matches, then copy or move only the files you check. Files stay on their original drive. The app runs on demand and sends no data over the network.

**Start with disposable files.** The included school and business names are examples. Review the [folder layout](folders.txt) before creating all 182 folders on each drive.

## First run

1. Extract the ZIP or clone this repository. Install [Python 3.10 or newer](https://www.python.org/downloads/windows/) with Tcl/Tk and the Python launcher. No additional packages are required.
2. Double-click [Start.cmd](Start.cmd). Remove the default sources from the list and add a small test folder outside the repository. Removing a source leaves its files intact.
3. Put some nonempty sample documents there and click **Preview sort**. Preview writes a local report. It does not create the destination tree or transfer documents.
4. Select a row to inspect both paths. Use **Assign selected** to correct a suggestion or resolve a **Review** row. Assignment checks those rows. Clear the search and switch to **Checked** before confirming because checks persist across filters.
5. Try **COPY** first. Check **Results** and open the copies. A same-drive copy offers no protection against disk failure. Make an independent backup before using **MOVE**.

See [READ-FIRST.txt](READ-FIRST.txt) for supported extensions, default sources and exclusions.

## How suggestions work

The classifier uses the filename and parent folders. It does no OCR or content analysis. A parent folder can change a match, so try these examples in a neutral folder such as `C:\SortDemo`.

| Sample file | Expected preview |
| --- | --- |
| `CS101 HW3.docx` | City College → Fall 2026 → CS 101 → Assignments |
| `Acme Studios Invoice.pdf` | Acme Studios → Financial |
| `MATH 202 notes.txt` | Review until the semester is clear |
| `Resume tax return.pdf` | Review because a sensitive keyword takes priority |
| `clip.mov` | Excluded from the document scan |

Detection is incomplete. Keep sensitive, cloud-synced and live project folders out of the scan. A project marker can exclude an entire folder. Check the preview report if files appear to be missing.

## What happens on disk

- **COPY** reserves 1 GiB of free space, creates a new file, compares SHA-256 hashes and rechecks the source metadata. The original remains in place.
- **MOVE** uses a same-drive Windows rename. Links to the old location may break. **Undo session moves** works only while the app stays open and checks the moved file's metadata and original path.
- **Existing names** are skipped, including copies made during a previous test. Identical bytes and name conflicts have separate results. There is no automatic duplicate removal.

### Recovering an interrupted run

Open **Reports** or browse to `%LOCALAPPDATA%\LibrarySorter\Reports`. In the relevant JSON Lines file, compare each planned source and target with its result. A planned entry alone does not prove a transfer finished. Inspect both paths before retrying. A failed copy may be partial. After closing the app, use the recorded paths for manual recovery and avoid overwriting either file.

Reports contain private paths. Keep them out of Git and redact them before sharing an issue.

## Customize and test

[folders.txt](folders.txt) uses one line per parent, with children separated by pipes. For example, `08_Resources|Books|Manuals` adds two choices under Resources. Course folders like `CS_101` receive the subfolders defined in `SUBS`.

Adding a folder makes it available for manual assignment. Automatic routing also requires a matching destination in [sorter.py](sorter.py). Update `CLASSES`, the term checks in `classify()` and the folder tree together when changing semesters. Keep personal edits local.

Run the [tests](test_sorter.py) from the repository root.

```powershell
py -3 -m unittest -v
```

The tests use temporary directories and simulate Windows rename behavior. They do not exercise the GUI or physical drives. On Windows, verify preview, copy, collision handling and move/undo with disposable files before sorting a real collection.
