# 05.01 · Development project discovery

Open **Storage → Code projects**. Pick a local development folder and choose whether to include ZIP entry names. Start with a workspace or school folder. The scan runs in the existing worker and supports Pause and Stop scan. Results stay in memory until you close the dialog.

Search for a path, language or marker. Select a row to see the path, markers, parent and language counts. The list shows 100 results per page.

| Type | Interpretation |
| --- | --- |
| Git marker | A .git directory or file exists. A file may indicate a linked checkout. No Git commands run. |
| Project | A manifest, Unity layout or Shopify layout identifies a candidate root. |
| Component | A nested project has its own file counts and a parent link. |
| Loose source | Files with known extensions sit outside any detected project. Only that folder's direct files count. |
| ZIP candidate | The archive contains a recognized source extension or manifest. No extraction takes place. |

Counts reflect filename extensions. Each loose or project source file contributes to one row. ZIP counts are separate and may overlap local copies. Directory names, manifests and file counts cannot prove authorship, uniqueness, a clean working tree or a remote backup.

## Scope and checks

The scan stops after 250,000 filesystem entries. A partial scan may miss markers. Choose a smaller root to check coverage. ZIP inspection defaults off and skips files larger than 16 MiB. Use it only on trusted local archives. Nested archives stay closed.

The scanner skips links, Windows reparse and offline entries, common environments, dependency trees, generated Unity folders and hidden directories during traversal. This can omit real code, particularly inside cloud folders or folders named build, bin or target. Check the skipped counts before drawing conclusions. No project files are executed or modified, and no paths are queued for cleanup or transfer.

Run the following in the repository with the Qt environment active.

    python -B -m unittest -v test_development_discovery test_qt_development

For Windows validation, try a disposable folder with a Git marker, nested package, loose script and sample ZIP. Confirm the archive toggle, language filter, pause, resume and cancellation. Check a local directory junction is skipped and confirm no change to the source tree.

## 05.02 · GitHub reconciliation

From **Storage → Code projects**, choose **Reconcile GitHub** after discovery. The comparison covers the full result set even when a search is active. Choose a trusted workspace first. This step requires Git on PATH and can read source files for Git status. Configured Git filters can execute during status, and linked checkouts can use metadata outside the scan root. Skip this step for untrusted downloads.

- **Offline** compares local branches against cached origin refs. The cache can be missing or stale. Library Sorter disables optional Git writes and Git transport for these commands.
- **Live** also requires GitHub CLI on PATH. Sign in separately with `gh auth login` and confirm the active github.com account with `gh auth status`. The app asks gh for the owned repositories visible to that account and for branch tips on matching origins. Private repositories require existing access. No token goes into the app's UI. A failed account listing stops the comparison. A failed branch lookup flags just that repository.

Only github.com origins with recognized HTTPS or SSH URLs are matched, using the full owner and repository name. The report omits raw remote URLs. No project files are uploaded. There is no fetch, push, checkout, staging or cleanup action. Closing the report discards the comparison.

| Finding | What to review |
| --- | --- |
| Changes | Git saw staged, modified or untracked content. Inspect it even if every branch tip matches. Ignored files and submodule changes are excluded. |
| Ahead or diverged | At least one local branch has commits outside the corresponding same-name branch. Select the row for counts. Another branch or remote might contain those commits. |
| Branch absent or no cached ref | No same-name branch appeared in the live results or local cache, respectively. Check alternate tracking names. |
| Different tip | History was shallow or insufficient for a reliable direction. |
| Shared origins | Several paths reference one repository. Worktrees, branches and files can differ. |
| Outside inventory | The origin was absent from the owned list. Check account access, organization ownership and renames. |
| No checkout seen | No matching origin was observed in this scan. Skips, failed checks and other folders can hide checkouts. |
| No Git marker or no remotes | Investigate local work manually. This cannot establish that it was never uploaded. |

A row summarizes one checkout. Select it for individual branch results. Detached or unborn HEAD requires manual review. Tags, stashes, Git LFS objects, ignored files and alternate remotes are outside this check. No result authorizes deletion.

Run `python -B -m unittest -v test_github_reconciliation test_qt_development` for synthetic checks. On Windows, compare a trusted scratch checkout with a known account, check live and offline results, and confirm that changes and additional worktrees appear. Pause and cancellation take effect between commands. Each command has a 30-second timeout.

## 05.03 · Development project intelligence

Choose **Storage → Code projects → Project intelligence** and confirm the local content scan. This rescans the chosen folder regardless of the active filter. Ordinary discovery remains metadata-only. The report lives in memory. It runs no project code, package managers, Git or network commands. ZIPs stay closed.

Search by folder or declared package, or filter by relationship, activity, review status or nesting. Select a project to see the evidence.

| Signal | How to interpret it |
| --- | --- |
| Matching trees | Relative filenames and SHA-256 digests agree for all recognized source files and manifests. At least one nonblank source is required. The count excludes the selected project. |
| Source overlap | At least two distinct nonblank source contents match and cover at least half of the smaller set of distinct contents. Files may have moved. Digests occurring in more than 20 projects do not contribute to the shared count. Up to ten strongest overlaps appear. Matching trees are reported separately. |
| Nested projects | Each nested project has its own evidence. Its files do not affect the parent’s matches or activity. |
| Recent, quiet or dormant | The latest source or manifest modification is at most 30 days old, between 30 and 180 days, or at least 180 days old. Copies and restores can change timestamps. Missing and future dates have separate labels. |
| Review | Check limited reads, failed parsing or gaps in coverage. A skipped subtree prevents conclusions about its enclosing project. Truncated discovery disables comparison and activity labels throughout the scan. |

Direct declarations include npm dependency groups in package.json, simple named requirements in requirements.txt, NuGet PackageReference Include entries in .csproj, and on Python 3.11+ PEP 621 project dependencies in pyproject.toml and top-level Cargo dependency groups. Dynamic and transitive dependencies can be absent. A dash means no package names were recognized. Versions, URLs and scripts are omitted.

The read budget is 50,000 candidate files, 4 MiB per file and 512 MiB overall. Parsing is limited to 256 KiB per manifest, 250 package names per project and 100,000 declarations per scan. Read failures, changed files and hard links suppress matches for the affected project. Discovery exclusions still apply. Assets, unknown extensions, Git history and nested projects can differ even for matching trees. No signal establishes abandonment or authorizes cleanup.

Run `python -B -m unittest -v test_project_intelligence test_development_discovery test_qt_development`. On Windows, use a disposable workspace containing two copies, a modified variant and an unrelated project. Verify the filters, package search, cancellation and that all original files remain unchanged.

## 05.04 · Development project dashboard

Open **Storage → Code projects**, choose a local folder and select **Project dashboard**. Leave all extra checks off for metadata only. Optional ZIP inspection uses the checkbox in the initial picker. The existing **Discover projects** action still opens the standalone inventory.

Enable local analysis to compare source, activity and declared dependencies. Only enable Git on trusted folders because configured filters can run. Live mode additionally requires a signed-in GitHub CLI. The header identifies the evidence source. If the owned repository list fails, the dashboard preserves local discovery and flags Git checks as unavailable. Individual branch lookup failures appear on the affected row.

The dashboard uses a single discovery pass. It joins evidence by full path, keeping similarly named projects separate. File contents and Git refs can change during a run. **Change checks** starts a new scan of the same root with content and Git checks off until reselected. Closing the dashboard discards the snapshot.

- Search by path, marker, language, package, branch or repository. Combine a review filter with a language. A language matches any recognized source language in the project.
- The cards and top five language counts follow filtered rows across every page. Local counts include loose source folders and nested components. ZIPs and GitHub repositories without observed checkouts are separate rows. Dashes indicate unavailable evidence.
- **Local edits** shows changed worktrees among successful status checks. **Check commits** includes ahead, diverged and absent branches even when local edits take the main review label. **Coverage gaps** exposes incomplete analysis or parser warnings.
- **Related** counts projects sharing an origin, matching source tree or partial overlap. **Dormant** uses the 180-day threshold above. Select a row for the underlying evidence.

Matching branches cannot establish full backup coverage. Review skipped folders, assets, ignored files, untracked work, tags, stashes and alternate remotes separately.

Run `python -B -m unittest -v test_project_dashboard test_qt_development`. On Windows, verify resizing, cancellation, cached and live checks against a trusted disposable workspace and confirm the edited-worktree denominator against Git status.

## 05.05 · Persistent development project registry

Open **Storage → Project registry → Track folder** or choose **Track folder** in the project dashboard. Confirm the folder to start a metadata scan. Add separate, non-overlapping folders on any supported local drive. Opening the registry displays the saved snapshot without rescanning. Choose **Refresh all** or select a folder and choose **Refresh folder** to compare with the last observations. Automatic checks are off until you enable monitoring for a folder.

Filter by tracked folder, state, language or path. The cards summarize the filtered records. Select a project for its path, first observation and change history, newest first. The last state is separate from drive availability.

| Last state | Meaning |
| --- | --- |
| New | First observation of this path, including the initial baseline |
| Modified | The project kind, markers or recognized source and manifest metadata changed |
| Unchanged | No measured change since the previous observation |
| Missing | A complete scan no longer discovered the candidate at this path |
| Returned | A previously missing path appeared again |

Project paths are relative to the tracked folder. A rename or move can appear as a missing and a new project. Changes to bytes with preserved size and timestamp may go undetected. Detection uses discovery exclusions. ZIPs, source contents, Git status, package contents and remote repository details are outside the registry scan. Use dashboard checks for deeper review.

The local SQLite file is stored in `%LOCALAPPDATA%/LibrarySorter/Reports/project-registry.sqlite3`. It contains folder identities, project paths, file counts, language summaries, metadata signatures and timestamps. Change events retain project type and file count. **Forget folder** requires confirmation and removes the selected folder’s saved records and history without touching the projects. Treat the database as private.

Volume identity and relative paths allow remapping after a drive letter changes. Offline, ambiguous, replaced and inaccessible roots keep previous evidence. A partial scan updates unaffected observations but never marks paths missing. Entry-limit scans retain prior observations. Refresh commits each folder independently. Stopping a scan rolls back the in-progress folder while previously committed folders remain saved.

Run `python -B -m unittest -v test_project_registry test_qt_development`. On Windows, test with disposable workspaces on two drives, restart the app, disconnect a drive between scans, reconnect it and inspect history. Verify that forgetting the test folders leaves the workspaces intact.

## 05.06 · Intelligent project monitoring

In **Storage → Project registry**, select a tracked folder with a saved scan. Choose 1, 5 or 15 minutes and click **Start monitoring**. Close the dialog. To change the interval, stop monitoring and start again with the new value. Each folder has its own setting. Saved settings resume on the next desktop launch.

The desktop checks one due folder at a time while open, including while hidden in the tray. Monitoring yields to other app jobs, menus and modal dialogs. The first check is due immediately. Subsequent checks are scheduled from completion. Incomplete scans and unavailable volumes retry with increasing delays up to 30 minutes. Stopping a watch invalidates its outstanding scan. Registry transactions and drive checks still apply.

Each pass compares local metadata for the whole tracked folder. Short-lived changes between passes and edits that preserve size and timestamps may go undetected. Monitoring never runs Git, queries GitHub, reads source contents, or moves project files.

### Review changes

The Storage tab displays the global pending count. Tray alerts follow the existing notification setting and omit project names and paths. **To review** clears the text search and shows pending projects in the chosen scope. The Review column preserves the latest unreviewed change even after an unchanged scan. The Last state column and cards describe the latest registry observation.

- New, modified, missing and returned events queue one item per project, including changes found by manual refresh while watching. History retains all recorded changes.
- A missing Git marker is a prompt to check backups manually. Missing projects may have moved. Neither signal proves data loss.
- **Mark reviewed** acknowledges the selected event without clearing history or a newer event. Stopping a watch keeps pending reviews. Forgetting a folder removes its watch, records and reviews.

Run `python -B -m unittest -v test_project_monitor test_project_registry test_qt_development`. On Windows, use a disposable workspace, enable a one-minute watch, close the registry, edit a script and verify the Storage count and tray behavior. Restart the app, review the change, then test disconnection and reconnection with a removable drive.

## 05.07 · Development project risk assessment

Open **Risk assessment** from the project dashboard or **Storage → Project registry**. The assessment includes the current filtered selection across pages. Search or narrow it by priority and finding. Select a row to review all its findings and suggested next steps. The strongest finding determines the project’s priority.

- **Protect first** covers uncommitted work or evidence from a live comparison that the corresponding GitHub branch is absent, behind local work or diverged. Preserve wanted changes before cleanup.
- **Investigate** includes missing Git markers or remotes, cached signs of unpublished work and registry alerts. A missing path at the last complete scan may reflect a moved project or disconnected drive.
- **Verify** means further evidence is needed. Offline, incomplete or failed checks cannot establish current alignment.
- **Tips aligned** requires matching same-name branch tips from a live comparison and a checked worktree with no higher-priority finding. Ignored assets, other branches and external files may still need separate backups.

The dialog reads the existing snapshot. It does not scan folders, contact GitHub, modify files or acknowledge alerts. Refresh the underlying dashboard or registry and reopen the assessment to see new evidence.

## 05.08 · Intelligent project protection planning

Open **Risk assessment** from the project dashboard or registry, select a row and choose **Protection plan**. Previous and Next follow the filtered queue across pages. Each checklist uses the existing snapshot. Reopen the assessment after refreshing the underlying evidence.

- For a local project, preserve the files and Git data before changing branches. Uncommitted edits, detached work and branch differences add specific steps. A matching branch still needs a restore test.
- For a missing project or an unseen checkout, locate other copies and recover to a separate folder. When a registry scan is incomplete, resolve access and refresh before relying on historical observations.
- For a ZIP candidate, keep the original intact and inspect a separate copy. For a nested project, check the parent workspace and external dependencies.

Checks are temporary reminders for each row. Closing the plan clears them. The planner never copies files, runs Git, verifies a restore, dismisses alerts or authorizes cleanup. Keep the originals until you independently verify the restored files and history.

## 05.09 · Intelligent project backup engine

From **Risk assessment → Protection plan**, choose **Preview backup** for an available local project directory. Choose a destination and backup scope. Starting analysis closes the reviews and clears temporary checks. Select a trusted private folder on a separate drive, outside the project. A same-volume warning means both copies could be lost together. Different volumes can also share one physical disk.

1. Save edits and pause writers. Full project preview reads the entire folder, including hidden and ignored files, build outputs, .env and in-tree Git history. A loose-source project includes its whole folder. External Git directories, linked worktree data outside the root and unhydrated LFS content are outside the snapshot. Check the paths and file list carefully. No encryption is added.
2. **New** means content to copy, **Reuse** means an existing object passed SHA-256 verification and **Shared** means another path in this snapshot has identical bytes. Allow extra space for the index and filesystem allocation. Preview writes nothing.
3. Choose **Create snapshot** and confirm. The engine rereads the source, checks new and reused content, and publishes a timestamped JSON index only after verification. Pause and stop are available during processing. This is a file copy, not an atomic filesystem snapshot. Failed or stopped jobs can leave verified, unreferenced objects available for reuse. A process crash may also leave incomplete staging data.
4. Keep the entire **Library Sorter Project Backups** directory together. Snapshots share immutable content under **objects**. Deleting an object can break multiple snapshots. Use independent storage and test restores. A checksum detects damage but cannot authenticate an untrusted backup.
5. Use **Storage → Project registry → Restore snapshot** even without the original project. Select your trusted JSON index under **snapshots**, choose a separate parent outside the vault and confirm. Recovery verifies bytes and publishes a new uniquely named folder. Review external references and Git configuration before opening it. Keep the originals until you have checked the recovered project.

The engine stops on unsupported entries, including symlinks, junctions, special files, nonportable names and nested vaults. Limits are 250,000 entries and a 128 MiB index. Regular file contents, relative names and empty directories are covered. File mode and modification time restoration depend on the filesystem. Windows ACLs, alternate streams, extended attributes and hard-link relationships are outside scope. Use a stable trusted local filesystem, without concurrent changes to the source or vault.

## 05.10 · Intelligent backup management dashboard

Open **Storage → Project registry → Backup dashboard**. Select **Library Sorter Project Backups** or its parent. No tracked workspace or original drive is required. Since 05.55, the dashboard also accepts the source-only vault and combines both scopes when you choose their parent. Use **Change vault** for another disk.

- **All snapshots** lists history newest first. Search by project path, snapshot ID or issue. **Latest per project** groups readable indexes by recorded source path and vault. **Latest over 30 days** shows projects whose newest dated snapshot is more than 30 whole days old. Dates are taken from UTC filenames. A recent snapshot cannot establish that a workspace is unchanged. Renamed folders can appear separately. Projects without readable indexes cannot be dated by source.
- **Logical size** adds every file in every readable index, including repeated versions. **Stored content** counts accessible referenced objects once across the vault. Indexes, unused objects, staging data and filesystem overhead are excluded from stored content. The separate free-space figure comes from the destination volume. Summary cards cover the entire vault regardless of filters.
- **Refresh** checks index hashes, record structure, paths, object availability and sizes. **Unchecked** means file contents have not been fully hashed for this snapshot in this run. **Verify selected** hashes one snapshot and flags other snapshots sharing any detected damaged object. **Verify all** checks every referenced object once. **Verified** records a successful SHA-256 comparison for this scan only. Refreshing starts a new scan. Invalid indexes are isolated so other snapshots remain visible.
- **Restore copy** asks for a destination and confirmation. Recovery checks the bytes again in a new folder. It is disabled for known damage and invalid indexes. Inspect the first reported issue and check an alternate backup. Verification never removes objects. Retention requires a separate preview and confirmation. Treat the entire vault as private and restore only trusted snapshots.

## 05.11 · Intelligent automated backup scheduling

Open **Storage → Project registry → Backup schedules → New schedule** and choose one trusted local project and private backup destination. You can also start from an existing **Protection plan → Preview backup**. Inspect the complete folder and click **Schedule…**. Choose hourly, every six hours, daily or weekly. **Back up now and enable** creates a verified initial snapshot before saving an active schedule. The ordinary **Create snapshot** action stays one-time.

**Scope.** The approval covers future files under the selected folder, including Git history, ignored assets and possible secrets. No encryption is added. Use separate private storage. Schedule records contain local paths, volume and folder identifiers, timestamps and the last snapshot filename in project-schedules.sqlite3. They are independent of the discovery registry. Forgetting a tracked discovery root does not cancel backup schedules. Remove the schedule explicitly before repurposing a project.

**When checks run.** Library Sorter polls every 30 seconds while running in Command center, Storage or Duplicates, including when hidden in the tray on those pages. Close dialogs and finish active jobs. The desktop worker processes one project at a time. Windows idle mode waits for five minutes without input and uses the existing resource gate. Global idle preferences also apply. No Windows service or system task is installed. After downtime, one due check replaces missed intervals. The interval restarts after a check finishes, fails or is stopped.

**Checks and recovery.** Each run checks the original source, destination and vault identities, hashes the project and verifies existing referenced objects. An unchanged manifest with a valid previous index and complete content needs no new snapshot. File or folder changes, including file timestamps and modes, can create a new snapshot even when bytes are reused. A missing previous index causes a fresh snapshot. Corrupt content, unavailable drives and replaced folders stop the check. Keep the original folder and drive paths stable. Use the backup dashboard for historical verification and test restores separately.

**Controls.** Queue check and Resume make a project due at the next eligible opportunity. Edit timing restarts its interval without unpausing it. Pause and Remove preserve all existing snapshots. To change a path, remove the schedule and review a new enrollment. Review Last result after a failure, reconnect the original device or resolve the problem and queue another check. There is no automatic deletion or retention limit. Monitor free space.

## 05.12 · Intelligent backup retention and storage optimization

Open **Storage → Project registry → Backup dashboard**, choose a snapshot and select **Retention**. The selected source path defines the project. The review includes all its snapshots across dates and dashboard filters. It checks every project in the vault for shared data. Retention runs only when requested. Regular schedules never delete anything.

1. Choose the minimum number of newest snapshots and the age window. Either rule protects a snapshot. The defaults keep the newest five and everything from the last 30 days. The newest snapshot and locally scheduled baselines, including paused schedules, always stay.
2. **Only exact duplicates** is the default. An older index counts as a duplicate when a newer snapshot has the identical verified manifest, including paths, content hashes, modes and timestamps. Choose **Include distinct expired versions** only if you intend to discard older unique recovery points. The rules apply to this review only.
3. **Verify and preview** checks every index and referenced object. Resolve damage, unsupported snapshot entries or future timestamps first. Check each Keep or Remove decision. The duplicate count includes protected duplicates. Reclaimable bytes include marked indexes and unique content referenced only by marked snapshots. Other projects, retained versions and unrelated objects stay untouched.
4. The 30-day estimate extrapolates the rate of newly referenced object bytes and index bytes across the vault over at most 30 days, excluding the baseline. It requires at least seven days of history and a later snapshot in the window. Pruned history, infrequent backups, filesystem overhead and other disk use can skew the estimate. Free-space projections are approximate.
5. Keep an independent backup and stop external writers. **Remove marked snapshots** asks for confirmation of the entire marked set across all pages. The app rechecks the preview under a vault writer lock. Cancel during verification to leave all snapshots intact. Once deletion begins, it is permanent and cannot be canceled. Indexes are removed first, then only the objects they exclusively referenced. A failure can leave a partial cleanup and unused content. Verify the vault before retrying. Successful cleanup reopens the dashboard with full verification.

The writer lock coordinates participating Library Sorter instances only. Never modify the vault externally during a run. If a crash leaves an empty .writer-lock directory, close every writer and verify the vault before removing only that empty directory. Never remove objects by hand.

## 05.13 · Intelligent disaster recovery and restore validation

Open **Storage → Project registry → Backup dashboard → Recovery readiness**. Choose a trusted vault. The review verifies all its readable snapshots against the stored SHA-256 hashes and checks recorded project paths against the local registry and backup schedules. It works without the original drive. It does not scan the source folders, run code, acknowledge alerts or change backup schedules.

**Coverage and restore tests are separate.** The review offers the newest verified recovery point for each exact source path. An older fallback can recover an earlier version if the newest readable snapshot is damaged. Review the date and any missing edits before relying on it. Unknown or future dates require review. A snapshot older than 30 whole days is flagged even if it restores successfully. No exact match means that this vault has no readable index for the recorded path. A renamed path, a parent backup or a different vault may explain the gap. Unreadable indexes cannot reliably be assigned to projects and appear as separate warnings.

1. Select **Test selected** or **Test all available**. The batch covers every available recovery point in the review, including rows hidden by the filters. It tests one snapshot per project. Choose private local scratch storage outside the vault and project trees. Confirm the scope and allow room for the largest restore plus filesystem overhead.
2. The app uses the real restore engine. It reconstructs one temporary project at a time and then independently enumerates directories, including empty ones, and checks paths, sizes and SHA-256 file contents against the index. Permission mode and modification time differences are flagged separately. A Git pointer file warrants a check for external data.
3. Temporary copies may contain secrets. The app adds no encryption. It cleans up its private test directory on completion, failure or normal cancellation. A crash or cleanup error can leave temporary files. Individual restore failures do not stop other projects. Changed vault or scratch folder identities stop the batch. Check the failure details before retrying.
4. A pass applies to the tested snapshot and filesystem at that time. It cannot prove that recent source edits, external Git history, dependencies or a working build are present. Results last until refresh or close. Use **Restore copy** for a separate, persistent recovery after confirmation. For other versions return to the backup dashboard. Keep originals and independent backups until you validate the recovered project.

## 05.14 · Intelligent project migration and portability

Select a local folder in **Project dashboard → Portability**, or select a project in
**Backup dashboard → Recovery readiness → Portability**. Confirm the read. The second route
uses the selected verified snapshot, which can be an older fallback. Check its date first.
The source PC can be offline. The review checks the index again and hashes the configuration
objects it reads. Run a fresh recovery trial to validate all other objects.

| Result | Next step |
| --- | --- |
| Incomplete | Review missing or unreadable evidence and any listed blockers. |
| Resolve first | Preserve external Git storage or fix incompatible paths before transfer. |
| Review required | Check the listed dependencies, private settings or tool requirements. |
| Ready for trial | Restore separately and test on the destination. |

Search the package list by ecosystem or name. **Save checklist** writes a new UTF-8 text file
in a chosen folder outside the project and backup vault. Keep the checklist with the transfer
records. It omits source paths, remote URLs, scripts and raw configuration. Private package
names may still identify internal work. Keep credentials in protected storage. The review
does not sanitize backups.

### Scope

- Reads common Node, Python, Cargo, Unity and .NET declarations. CMake and Dockerfile
  markers indicate tools only. Counts represent distinct declarations or lockfile names.
  Versions are simple numeric constraints when available. Lockfile contents, transitive
  dependencies, installed tools, interpreter discovery and build success are outside this check.
- Flags Git worktrees, alternates, submodules, LFS rules, local configuration concerns,
  long paths and Windows naming conflicts. Remote presence cannot establish reachability,
  unpushed history or authorization. Private settings files such as .env are flagged by name.
- Skips common output and virtual environment trees, embedded vaults and most Git internals.
  Review custom sources under these directories manually. Local scans reject linked entries.
  Limits are 100,000 entries, 256 KiB per declaration, 16 MiB total declaration data and
  250 distinct package entries. Unsupported build conventions may escape detection.
- The review runs no commands from the project, contacts no remotes and moves no project files.

### Migration rehearsal

Keep the original. Make a current backup, verify its integrity and run **Test selected**.
Use **Restore copy** in a separate location, install matching tools, restore protected settings
and inspect scripts before building. Confirm Git history, external assets, tests and a normal
launch on the destination before considering retirement of the original.

## 05.15 · Intelligent destination environment compatibility

On the **destination PC**, open a local project or verified recovery snapshot in
**Portability → Check destination**. Select an existing local folder outside the project
and vault. This measures space on the selected volume. Tool versions always come from the
running computer, even when the selected folder is on an external disk.

Review the executable paths before approving. Decline if any location is unfamiliar.
The check looks for relevant tools on absolute PATH entries, skips project-local tools
and shell scripts on Windows, then asks before running the listed version commands.
It uses a temporary working directory, a reduced environment and a five-second timeout
per tool. Python uses isolated mode. Trusted tools may still initialize their own settings.
No installation, project build, restore or remote login is requested.

| Result | What to do |
|---|---|
| Blocked | Resolve a version mismatch, space shortage or existing portability blocker. |
| Review | Check missing or unreadable tools, complex version ranges and incomplete evidence manually. |
| Matched | The measured value satisfies this individual check. |

Select a row for details. **Check again** repeats discovery and space checks using the
same portability report. Reopen Portability after changing project declarations or snapshots.

- Checks Python, Node.js, Rust, Cargo, the active .NET SDK, Git, Git LFS, Docker CLI and CMake
  as applicable. Missing PATH entries do not prove that software is absent. Unity editors,
  .NET targeting support and compilers require manual checks.
- Supports numeric comparisons and simple combined ranges. Bare versions match the given
  components. Rust's declared version is a minimum. Alternative ranges and unsupported
  expressions need manual review. The active SDK can differ from one selected by a project.
- Local sizing includes generated files and Git objects. Linked or inaccessible entries,
  nested vaults or more than 250,000 entries can leave the total unknown. Snapshot sizing
  sums every indexed file, including duplicate content. Allow extra space for filesystem
  allocation, build output and dependencies.
- Ready for trial still requires a separate restore, dependency installation and a real build.
  The check does not test write access, licenses, packages, service connectivity or drivers.

## 05.16 · Intelligent migration package builder

Open **Portability → Preview package** from a local project or a verified snapshot.
Approve a local read of eligible files. A verified snapshot can be packaged with its source
offline. Keep the vault attached throughout the operation.

1. Review **Included** and **Excluded**. Each excluded directory counts as one item.
   Search and paging only change what you see. **Exclude file** removes an included file
   from the plan. **Include file** reverses a manual exclusion. Automatic exclusions stay
   locked. If those files matter, transfer them separately using appropriate private storage.
2. Choose **Build ZIP**, select a trusted private folder outside the project and vault,
   then confirm the full file count. Allow space for the uncompressed inputs plus overhead.
3. The builder checks each selected file against the preview digest during compression,
   then reopens the temporary ZIP and checks every member before publishing a new
   Migration-*.zip. Changed or missing inputs fail the build. Files added after preview
   stay out. Repeat the preview after editing. An existing ZIP is never replaced.
4. Move the ZIP privately to the receiving PC. Verify its origin and follow RESTORE.txt.
   Extract into a new folder, compare checksums, reconnect protected settings and test
   in isolation. Keep the original and an independent backup until the trial succeeds.

| ZIP member | Purpose |
|---|---|
| project/ | Selected files with relative paths, including eligible manifests and locks |
| ENVIRONMENT.txt | Portability checklist regenerated from included declarations |
| SHA256SUMS | SHA-256 for all project files and both guides |
| RESTORE.txt | Manual restoration and validation steps |

### Privacy and scope

**The ZIP is unencrypted.** No automatic upload takes place. Screening uses names and
common byte signatures, including private keys, some tokens and credential-bearing URLs.
It may miss credentials in source, binaries, alternate encodings or custom configurations.
Inspect contents before sharing. Do not distribute a package you have not reviewed.
Checksums detect damage. They cannot establish who created a package.

Source control history, common private settings, caches, build outputs, archives and some
databases are excluded. Check for needed source under names such as bin, target or dist.
Only regular files are packaged. Empty folders, original timestamps and full filesystem
permissions are omitted. Links, nested mounts, unsafe paths and case collisions in eligible
inputs can stop the review. The entry cap is 250,000. The package does not install tools,
download dependencies, restore history or guarantee a successful build.

## 05.17 · Intelligent migration package importer

On the receiving computer, open **Storage → Import ZIP**. Select a trusted 05.16 migration
package, a private local parent folder outside backup storage and a new folder name.
Keep the ZIP and destination connected during review and import.

1. The preview checks the directory layout, file names, both guides and each project file
   against SHA256SUMS. The file list shows all source paths. Searching only changes the view.
2. Check the project size, available space and destination name. Choose **Change destination**
   if the name is in use or the volume lacks space. Allow extra room for filesystem overhead.
3. Optionally use **Check this PC**. Requirements come from packaged declarations.
   Review the executable paths before authorizing version checks. Select a result for details.
   A tool mismatch can prevent a build. You can still copy the files to inspect them.
4. Choose **Import copy** and confirm the new location. The importer rechecks the ZIP fingerprint,
   streams project files into private staging, verifies each written file and publishes the
   completed directory with an exclusive rename. Errors and cancellation before publication
   discard staging. No merge or overwrite option is available.
5. The selected folder contains the contents of project/. RESTORE.txt, ENVIRONMENT.txt and
   SHA256SUMS stay in the ZIP. Review scripts and settings before opening an IDE or building.
   Recreate any required execution permissions, external assets and protected configuration.
   Keep independent backups and Git history until the project has passed a real trial.

### Integrity and limits

Checksums detect corruption. A sender who can change the ZIP can also replace the checksums.
Confirm its origin separately. Import runs no packaged commands, installs no dependencies and
does not preserve executable bits. Version checks are a separate opt-in action.

The importer accepts the builder's single-volume, comment-free ZIP and ZIP64 layout.
It rejects unsafe paths, special file types, encrypted entries, duplicate or incomplete
checksum lists, conflicting folder names and case or Unicode normalization collisions.
Limits include 250,000 project files, 512 GiB total logical data, 64 MiB each for the
central directory and metadata files, 128 path components and 4,096 UTF-8 bytes per path.
Actual destination filesystem limits may be lower. Exclusive folder publication requires
Windows, Linux with renameat2 or macOS with renamex_np and a supporting filesystem.

## 05.18 · Intelligent post-migration validation

After a successful import, Library Sorter reopens the published files and compares them to
the package inventory verified during import. Stopping this read-only check leaves the
imported project in place. Close editors and pause builds for a consistent comparison.

For an independent review, select **Storage → Validate copy**, choose the original migration
ZIP and then the restored project folder itself. This verifies the ZIP again. **Validate again**
also checks that the package fingerprint still matches the previous review. To deliberately
use another baseline, start a new review from Storage.

| File result | Interpretation |
|---|---|
| Files match | All packaged files match by exact relative path, size and SHA-256. |
| Review additions | All packaged files match. New files or directories also exist. |
| Files differ | A file is missing, changed or has a structural conflict. |
| Incomplete | Some paths could not be checked. Review inaccessible entries and any confirmed differences. |

Additional folders count once without a recursive inventory. Dependency metadata is checked
separately. Installed environments and Git history can legitimately appear as additions.
Linked files, mounted folders and inaccessible paths require review. Comparison stops after
500,000 entries. A live directory can change during a scan. Repeat the review if work continued.

### Dependency evidence

The baseline uses packaged declarations, including optional and development dependencies.
The validator reads project-root node_modules package.json metadata and Python distribution
metadata in .venv or venv under common Windows and Unix layouts. It checks simple numeric
constraints and complete three-component npm caret and tilde ranges. Other ecosystems,
ambiguous versions and unsupported formats require manual review. Python environment discovery
is bounded to 10,000 entries. **Not detected** means the local metadata was absent. Check
external environments, workspace packages or nonstandard installs before making changes.

### Completion report

Use **Save report** to write a new private JSON file outside the project and vault. The report
includes the UTC check time, package SHA-256, counts, relative paths for exceptions, declared
requirements, dependency findings and outstanding checks. It omits absolute locations and
file bodies. Review names before sharing. No report is saved automatically.

No code is executed or repaired. This comparison covers only the package contents. Preserve
the original project, excluded settings, external assets and version history independently.
Confirm the receiving PC's tools and complete a real build, test and launch before cutover.

## 05.19 · Intelligent migration repair planning

After an import or **Storage → Validate copy**, choose **Repair plan**. Select a row to
review the proposed action, its impact, how to verify the result and the findings behind it.
The numbered rows give the recommended order. The cards count grouped steps. The final
verification step is always present, even when every packaged file matches.

| Priority | How to use it |
|---|---|
| Hold | Resolve incomplete checks, structural conflicts or portability blockers before repairs. |
| Review | Protect local work and investigate uncertain evidence. |
| Repair | Consider a specific change in an isolated working copy after the preceding checks. |
| Verify | Validate again and perform a separate build, test and launch before cutover. |

For example, if a file changed and another is missing, preserve local edits, import the
trusted ZIP once into a fresh reference folder, then compare both trees. Recover confirmed
omissions and merge only reviewed changes into a separate working copy. Keep the original.
Extra files are never proposed for automatic removal. The reference size is an estimate
based on logical file bytes. Import checks current free space separately.

### Tools and evidence

The plan reuses any version checks from the current import. Use **Check tools** to refresh
version evidence after inspecting the executable paths. Declining leaves the plan intact.
An unchecked or undetected runtime calls for review. A confirmed mismatch calls for
selecting a compatible runtime before aligning packages. Local metadata cannot establish
whether an optional dependency is required or installed elsewhere.

**Validation** returns to the same results. **Revalidate** checks the original package
fingerprint and reads the project again. It discards earlier tool evidence. Request fresh
version checks as needed. Planning runs no install, repair, build or deletion commands.

**Save plan** writes a new private JSON file outside the project and vault. The plan records
the package SHA-256, validation and planning times, tool results when available, and every
step with its evidence. The preview shows up to 100 findings per step. Treat the full
export as private because it contains relative paths and package names. A saved plan
is a record of recommendations and grants no authorization to change files.

## 05.20 · Intelligent migration repair execution

1. Close editors, builds and sync tools for the restored project. Keep the original migration ZIP. From **Storage → Validate copy**, choose the ZIP and restored folder, then **Repair plan → Review file repairs**.
2. Check individual missing or changed files. Selection starts empty and persists across pages. Use **Selected only** to inspect all choices before confirming **Repair selected**. The limit is 5,000 files per operation. Resolve a plan on hold manually. Folder conflicts, unreadable paths, dependency installs and configuration tasks stay manual.
3. Review the new validation report. A successful batch verifies the selected files. Unselected differences can remain. No build or project code runs.

The engine checks free space for staged data and backup copies. Leave extra room for filesystem overhead and receipts. It verifies the ZIP, stages selected files, copies and checks existing targets, then writes a pending receipt before modifying the project. It rechecks each target against the reviewed state, holds displaced originals and refuses to replace an intervening file. It validates the project and verifies the selected results and backups before publishing a completed receipt. These checks do not lock the tree against concurrent writers.

### Undo and recovery

Keep the **unencrypted** sibling directory named `Migration-repair-…` private and intact. It may contain sensitive project files in `before/`, `held/` and `incoming/`. To undo later, validate the same project with the same ZIP, open **Repair plan → Roll back files**, choose the original trusted `completed-<sha256>.json` and approve the desired subset. A checksum detects corruption. It cannot authenticate a receipt supplied by another person. Rollback checks for later edits, restores previous contents or withdraws files that were missing, and produces its own backup and validation. Empty parent directories may remain. Rollback receipts cannot be used for redo.

Cancellation or a handled error triggers reverse-order recovery of applied changes where safe. If a conflict prevents recovery, preserve both versions for manual review. A crash or power loss can leave a partial repair. Preserve the project and the entire sibling directory, including `pending.json`, and use the recovery review below before retrying. The pending receipt records intent and cannot establish which changes finished.

## 05.21 · Intelligent interrupted repair recovery

After a restart, close editors and sync tools. In **Storage → Validate copy**, select the same ZIP and restored folder. Validation checks sibling `Migration-repair-…` directories for pending work. Nothing runs at app startup. Keep all backups private and in their original locations. Use only trusted local histories.

When a journal is detected, **Review recovery** replaces **Repair plan**. The check compares the ZIP fingerprint, directory identity, recorded hashes, sizes and modes with the project, backup copies, held originals and staged files.

| State | What it means |
| --- | --- |
| Waiting | The path still has its previous state. |
| In transit | The original is held and the staged replacement has yet to be published. |
| Applied | The path has the intended result and the original is held if one existed. |
| Conflict | Evidence is missing, inconsistent or unsafe. Both directions are disabled. |

**Finish** reaches the intended result. **Reverse** returns to the state before the interrupted operation. For an interrupted rollback, reversing reinstates the repaired files. Review the entire batch and confirm one direction. New repair and rollback jobs are blocked until pending work is reconciled.

Recovery rechecks the evidence under an OS writer lock and uses exclusive moves. A small sibling lock file can remain after exit. The lock only coordinates participating Library Sorter writers. Keep other applications away from the project. Cancellation or another interruption can leave partial progress. Validate again to reconstruct the current state. Recovery checks every target and validates the project before renaming the journal to a completed or reverted receipt. A completed forward repair supports normal selective rollback.

New journals include a SHA-256 digest in the filename. Legacy 05.20 `pending.json` journals lack that original checksum. Neither format authenticates the source. If several journals or unreadable candidates are found, inspect the paths in the validation message tooltip. Preserve all copies and reconcile ambiguous histories manually. Missing journals, filesystem damage and loss of unflushed data after power failure may require a separate backup.

## 05.22 · Intelligent migration history & recovery dashboard

1. Import a ZIP or choose **Storage → Validate copy**. In the validation report, select **Track migration** and confirm. Each record binds a restored folder identity to a package fingerprint.
2. Open **Storage → Migrations**. Search paths and ZIP fingerprints, or filter by pending recovery, repair receipts, unavailable copies or warnings. **Refresh** checks tracked locations and sibling repair folders. It does not scan every drive or run project code.
3. Compare the last saved result with current access. **Available** means the folder identity and local ZIP path passed access checks. Use **Revalidate** for a fresh full comparison against the original ZIP fingerprint.
4. If pending work appears, use **Revalidate for recovery → Review recovery**. Reconcile ambiguous or corrupt histories manually. Pending work takes priority over new rollback attempts.
5. For a completed repair, select a trusted receipt and choose **Check rollback**. The app revalidates the copy and checks the receipt, file versions and needed backups. Only the subsequent file review can approve changes. Previously reversed, already restored or edited files can limit or prevent rollback.

### Local storage and limitations

The app keeps an unencrypted SQLite timeline in `migration-history.sqlite3` under its local Reports folder. It stores project and ZIP paths, directory identity, package fingerprint, UTC timestamps, counts, validation results and receipt paths. It does not copy project contents into the database. **Forget** removes the tracked record and events without touching the copy, ZIP, journals or backups.

The timeline begins when tracking is approved. Subsequent completed desktop validations, repairs, rollbacks and recovery outcomes append summaries. Interrupted operations are detected from journals on refresh. Earlier receipts can appear through discovery without reconstructing earlier validation results. Receipt dates are file modification times. Missing or malformed sibling histories can trigger warnings even when their owner cannot be identified. Treat an incomplete history as a reason to inspect the original evidence.

If the ZIP moves, validate it at the new location and track again to update the saved path for the same fingerprint and copy. A replacement folder or different package has a separate history. If the local database is unavailable, keep the original project, ZIP and repair folders and use **Validate copy** directly.

## 05.23 · Intelligent migration health monitoring

Select a tracked copy in **Storage → Migrations**. **Check now** runs once. For background checks choose **Hourly**, **Daily** or **Weekly**, then **Set interval** and confirm. Monitoring defaults to **Off**. Choose **Off → Set interval** to stop without clearing the last result. **Forget** removes the copy's schedule and local history.

The first scheduled check runs when Library Sorter is open and free. Close the dashboard to let background checks start. The desktop checks one migration at a time, yields to the project registry and pauses for jobs and dialogs. Interrupted checks restart from the beginning when free. Due times persist across restarts. After a tracked validation or repair, the next scheduled check becomes due immediately. Large ZIPs and projects can require substantial disk reads.

| Finding | Next step |
| --- | --- |
| Interrupted | Revalidate for recovery. Review the pending journal before starting a repair. |
| Unavailable, Folder changed or ZIP unavailable | Reconnect the drive. Validate a replacement location separately. |
| Validation failed | Check the original ZIP fingerprint and access to the project. Preserve both copies. |
| Files differ or Additions | Revalidate to see affected paths. Local edits and extra files can be intentional. |
| Receipt review or Backup review | Inspect the history folder. Use Check rollback with a trusted receipt for a full preflight. |
| Healthy | The packaged files matched and the checks found no outstanding issues at the displayed time. |

The dashboard shows the last health result alongside current path access. **Refresh** reloads summaries. **Check now** reads the ZIP and compares the project, checks pending journals, and checks available completed repair receipts for stale versions and damaged pre-repair copies. Missing evidence can only be flagged if a record of it remains. Health checks do not authenticate receipts, guarantee rollback, install dependencies, run builds, repair files or delete anything.

The Storage badge combines project and migration alerts. Filter **Health alerts** to review findings. **Acknowledge** clears the badge for the current finding while preserving its details. The same finding stays quiet until it changes or clears. A clean check clears the alert. Scheduled tray alerts omit paths. The local unencrypted migration database retains the latest summary, time, schedule and a fingerprint of the findings. Health checks do not append duplicate validation events.

## 05.24 · Intelligent migration evidence retention & cleanup

Select a tracked copy in **Storage → Migrations** and choose **Evidence retention**. Keep the original ZIP available outside the evidence folders. Resolve pending recovery and receipt warnings first. Only review trusted local folders. Close editors and sync tools before starting.

The default review protects the newest operation and all receipts modified within 30 days. Change either limit for this review only. Zero disables that limit. Receipt modification time is a proxy for age. Copying evidence may affect the order. Repeated receipts have the same operation type and journal digest. Even identical receipts are kept because each may identify a separate operation.

| Evidence | Treatment |
| --- | --- |
| Completed repair or rollback | The displaced original in `held/` is eligible only when its size, SHA-256 and recorded permission mode match the verified copy in `before/`. |
| Reversed repair | A staged replacement in `incoming/` is eligible only if it matches the original package entry and recorded mode. |
| Reversed rollback | Keep staged local versions. |
| Receipts, rollback copies in `before/`, unknown files and project contents | Keep. No recursive removal. |
| Pending, conflicting, changed or inaccessible evidence | Stop and review. |

Inspect each row for eligible file paths. No operations are selected initially. Selecting an operation includes every eligible file listed for that row. The estimated total uses logical sizes. Actual disk space released can differ. **Remove selected** asks for confirmation and permanently unlinks those files. Displaced originals can have unique timestamps, access rules, alternate streams or other filesystem metadata outside the recorded version. Keep them if any of that matters.

The app rebuilds the preview under the project writer lock, checks receipt and file identities and verifies retained copies again. Other programs do not share this lock. Cancellation ends at the final verification boundary. Interruption may leave some redundant payloads removed. Reopen the preview to check what remains. Cleanup is manual and never triggered by scheduled health checks.

## 05.25 · Intelligent migration lifecycle management

Open **Storage → Migrations → Lifecycle**. Choose the source project folder for a new migration or resume a saved case. This workflow requires the source, backup vault, ZIP and destination to be accessible locally on the reviewing machine. Keep editors, sync tools and builds idle during verification. Opening a lifecycle can involve hashing the entire source, backup, package and destination.

| Stage | Completion criteria |
| --- | --- |
| Discovery | Identify a project marker or source files at the chosen root. Remember its folder identity. |
| Protection | Create a full snapshot or select a trusted snapshot index. Match the source tree, metadata and hashes and check stored objects. |
| Package | Review exclusions and build a private ZIP from the verified snapshot. Alternatively link a tracked copy. Each packaged file must match a path and digest in the snapshot. |
| Migration | Import into a separate folder or link an existing tracked destination for the matching ZIP. The guided import saves local validation history. |
| Validation | Read the package and compare the tracked copy. The next two stages address unresolved findings. |
| Recovery | Resolve interrupted operations and review missing or damaged repair evidence. |
| Repair | Resolve all file findings, including additions, and portability gaps or blockers. Open validation to access the existing repair and recovery reviews. |
| Retirement | Review omissions, confirm the independent backup and restore test, verify private settings and external assets, then confirm dependencies, build, tests and launch. Final verification runs again before sign-off. |

**Record sign-off** saves a timestamp for the three manual confirmations. The app does not run project code, prove that a build succeeded or delete any source files. A snapshot or ZIP can contain sensitive material. Keep them private. Review omitted files even when package verification succeeds. The omission list covers files in the source snapshot, so check external resources separately. Run builds that generate new files in a separate test copy to keep the validated copy clean.

After repairs, reopen **Lifecycle** to refresh progress. If import completed but validation stopped, use **Validate copy**, track the destination and choose **Link tracked copy**. Reopening recomputes the stages. A prior sign-off is historical and cannot override current failures. If the source changes, protect a fresh snapshot and rebuild or relink the package. Replacing a snapshot resets downstream links in the case and leaves existing files alone.

Cases are stored in the local unencrypted migration history database. Each linked snapshot is protected from Library Sorter backup retention on this installation, including after sign-off. **Forget lifecycle** releases that case's pin and preserves the tracked copy. Forgetting the tracked copy removes linked cases and releases their pins. Neither action removes project files, snapshots or ZIPs. External cleanup tools and other installations do not observe these pins.

## 05.26 · Intelligent cross-device migration handoff

Use this route when the source and destination have separate Library Sorter databases. Both PCs need 05.26. Neither machine needs network access or a shared drive.

1. **Source PC.** Open **Storage → Migrations → Lifecycle**. Verify the backup snapshot and migration package. Before local import, select **Cross-device handoff → Export folder**. Choose private storage outside the project and backup vault. Keep the displayed record fingerprint.
2. **Transfer.** Carry the entire new folder privately. Keep `handoff.json` and `project.zip` together under those names. The ZIP contains unencrypted project data. The JSON contains a transfer ID, schema, record type, package digest and counts. It omits paths and filenames.
3. **Destination PC.** Open **Storage → Migrations → Receive handoff** and select the JSON. Compare the full record fingerprint with the sender over a separate trusted channel. Stop if it differs. Choose **Import ZIP** for a fresh copy or **Verify existing copy** for an earlier restore. Keep the transfer folder outside the restored project and available for later validation.
4. **Review.** Open validation to investigate file discrepancies or unresolved recovery. After repairs, receive the same handoff again and verify the existing copy. Check settings, dependencies, build and launch manually. Use a separate working copy for tests that generate extra files. Confirm both reviews, then choose **Export completion receipt** outside the restored project. The app repeats validation before writing the receipt.
5. **Return.** Send the completion JSON back and communicate its fingerprint independently. On the source PC, reopen the same lifecycle and choose **Cross-device handoff → Review returned receipt**. Compare the receipt fingerprint, review omitted files, confirm the destination tests and test an independent backup restore before signing off. The app rechecks the source and package and records the decision locally. It never deletes the source.

Only the latest export for the current lifecycle revision can be accepted. Exporting again supersedes the previous transfer even for the same ZIP. A lost receipt can be generated again by rechecking the existing destination. A different ZIP, changed source, stale transfer or reused receipt requires review.

Checksums detect changes. The records are unsigned and cannot establish who created them. The completion record includes the request fingerprint, destination check time and manual confirmation. It has no automatic expiration. **Reported** stages describe a past check on another PC. For current evidence, validate again on that PC.

## 05.27 · Native Windows migration end-to-end verification

On Windows, run **Migration-Audit.cmd** from the checkout with Python 3.10 or newer. No project selection, administrator access or additional packages are required. For unattended runs use `python -I -B audit.py --windows-migration --ci`. The audit creates disposable folders under the user profile and writes a new `migration-audit-*.txt` under `%LOCALAPPDATA%\LibrarySorter\Reports`. Keep error reports private because tracebacks can include local paths.

The audit creates a synthetic project with Unicode filenames, binary bytes, an empty file and a deliberate omission. It restores the full backup independently, builds the smaller transfer, disconnects the sender folder, restores on a separate local database and checks the exact files. It edits one file and removes another, checks that receipt creation fails, repairs, rolls back, repairs again and returns completion evidence. After disconnecting the receiver it reopens the source case, signs off and checks that all original bytes remain. Additional checks exercise a late case-insensitive collision, a wrong fingerprint, an exclusive Windows ZIP lock and retry, and the lifecycle and handoff regression suites.

Exit 0 means all selected checks passed. Exit 1 indicates a failure or error. Exit 2 indicates incomplete coverage, including skipped checks or a non-Windows host. Manual approvals are simulated for the fixture. No transferred code runs.

**CI.** The Windows migration verification workflow runs the full local exercise on separate Windows Server 2022 jobs with Python 3.10 and 3.14. Only the synthetic ZIP and handoff JSON cross via a one-day artifact. The receiving job checks the fingerprint from the source job output, verifies restored bytes and generates a matching receipt. The cross-job step ends there. Source acceptance runs in each single-host audit.

**Physical PC check.** Before relying on the workflow with real projects, use the 05.26 procedure above with disposable files on two PCs. Compare both fingerprints independently, test build and launch manually, return the receipt, confirm the source shows Reported, and compare original files. Record both Windows versions, commit, transfer medium and any failures. A CI pass does not exercise a physical drive, desktop dialogs or a real project's dependencies.

## 05.28 · Intelligent development environment reconstruction

In **Post-migration validation**, choose **Environment setup**. For an offline handoff, verify the restored copy and select **Open validation** first. Opening the plan rechecks the ZIP fingerprint, destination identity, files and local dependency metadata. A replaced folder or ZIP requires a new validation.

- **Hold** identifies file differences, interrupted repairs, incomplete discovery, incompatible checked tools or conflicting manager evidence. Protect edits and resolve these findings before setup.
- **Unchecked** means the local version has not been queried. **Check this PC** shows the executable paths for approval before running supported version probes. Declining leaves the plan open. Tools absent from the search path and unsupported version expressions require review.
- **Prepare** describes a suggested setup step. **Matched** applies to a version check only. **Review** and **Manual** identify decisions such as editor selection, external sources and launch tests.

Search by folder, package, version or status. A dot denotes the project root or a project-wide check. Node.js and Python manager suggestions use adjacent manifests and lockfile names. The plan compares supported Node packageManager pins with those filenames. Check workspace inheritance yourself. A lockfile name does not establish that its contents are current. The planner also identifies Cargo, NuGet, Unity, Docker and CMake setup work when their markers are present.

Runtime constraints are checked against the same PC, with declaring folders shown for context. Use isolated environments when components require different versions. Dependency detection covers root Python environment and node_modules metadata. Nested package installations, external environments, compiler workloads and editor installations need separate checks.

**Save plan** writes a private JSON checklist outside the project and backup vault. It includes the ZIP fingerprint, timestamp, relative folders, package names, constraints and findings. Reopen the plan after changes. The planner never installs dependencies, runs project scripts, writes project files or signs off a migration. Build and launch a separate working copy before accepting a handoff.

## 05.29 · Intelligent dependency installation and environment provisioning

Open **Post-migration validation → Environment setup → Set up Python**. Choose a component if prompted and select private local storage outside the restored copy and backup vault. The app uses its current Python version. It revalidates the project, ZIP and destination before proceeding. Setup holds must be resolved first.

1. Review the complete list of exact versions. The first installer supports pip components with a requirements.txt containing simple numeric name==version pins, comments and blank lines. Include all required dependencies. Ranges, URLs, options, includes, markers, duplicate names, packaging tool replacements and more than 250 pins require manual setup. Other managers remain advisory.
2. Choose **Local wheels** to use a trusted folder with one matching wheel per pin. Alternatively, approve **Download from PyPI** to share the displayed names and versions and download binary wheels without dependency resolution. Never send private names. Downloaded files remain in a separate Wheels- folder even if installation is declined.
3. Select each package and compare its SHA-256 with a trusted source. Hashes detect changes after preview and do not authenticate publishers. Only approve trusted wheels. A virtual environment does not sandbox code. Keep the environment in a private folder and avoid concurrent writers.
4. Confirm **Create environment** to create a new Python- folder. Setup rechecks hashes, stages the reviewed wheels, installs offline without resolving extra packages and checks distribution versions, recorded files, available hashes and required dependencies. Unsupported active extras, incompatible builds and missing dependencies can prevent completion. The app never runs project builds or launches the project.
5. Select the returned interpreter in your editor. The environment contains a private provision.json receipt. Use the interpreter in place because virtual environments contain absolute paths. Build and test a separate working copy. The external environment does not change root dependency metadata, handoff approval or migration sign-off.

Cancellation or a handled error triggers cleanup of the new environment. Existing environments are never updated. After a hard interruption treat any incomplete folder as unverified and start a new review. Local wheels and the original project remain untouched.

## 05.30 · Intelligent multi-ecosystem environment provisioning

From **Environment setup → Locked packages**, select a prepared component, private output location outside the project and vault, and a source. Resolve holds first. Review each version, expected digest and destination before approving. The source project and its lockfile must already be trusted. A matching hash establishes that the bytes match the lockfile. It cannot establish that the code is safe to execute.

| Lockfile | Local archive example | Output for a disposable working copy |
| --- | --- | --- |
| npm v2/v3, Yarn Classic or pnpm v9 | demo-1.2.3.tgz or scope-demo-1.2.3.tgz | Flat node_modules tree. No command shims, install scripts or native compilation. |
| packages.lock.json beside one .csproj | sample.1.2.3.nupkg | Local feed and NuGet.Config. Use dotnet restore --locked-mode --configfile with the generated config path after reviewing the project. |
| Cargo.lock beside Cargo.toml | sample-1.2.3.crate | vendor and .cargo/config.toml. Keep both together alongside a working copy and check with cargo metadata --locked --offline. Requires Python 3.11+ for parsing. |

Local mode needs all archives in one folder. Public mode sends package names and versions to registry.npmjs.org, api.nuget.org or static.crates.io after approval. Avoid public mode for private names. URLs from projects are not followed. No SDKs, global package stores or restored files are changed. Builds, restore commands and launches remain manual.

Support is deliberately limited to simple, checksum-backed registry layouts. Use the original package manager in a separate trusted environment for complex workspaces, nested Node versions, custom sources and build steps. Manifest and lockfile limits are 256 KiB each and at most 500 packages. The engine checks package identities and SHA-512 (Cargo uses SHA-256), stages output, revalidates migration evidence and publishes a fresh folder with provision.json. Treat this as dependency preparation. Confirm the application works separately.

Run python -B -m unittest test_migration_multi for offline fixtures. With Python 3.11+, Node, the .NET SDK and Cargo installed, python -B -m unittest -v migration_consumers exercises the generated outputs using disposable packages.

## 05.31 · Intelligent environment build and launch readiness verification

Choose **Environment setup → Build checks** on a validated restore. Select one entry, optionally point to a trusted 05.29 or 05.30 environment containing provision.json in its root, and review the tool and arguments. The receipt must match the migration fingerprint and component. A fresh hash pins package files between review and staging. Receipts do not authenticate their authors or detect tampering predating review.

Only approve trusted projects, dependencies and tools. A temporary working directory is not a sandbox. Builds alone can execute arbitrary code with your user permissions, write outside the copy, access the network or spawn background processes. Use a disposable VM for unfamiliar projects. No project runs during discovery or review. Launch requires an additional opt-in. Each command runs in the entry's folder with no interactive input, inherited PATH and limited environment variables.

| Entry | Check | Optional one-shot launch |
| --- | --- | --- |
| .py | Compile the selected file using the current Python | Run the file with local modules and optional copied site-packages, without site hooks |
| .js, .mjs, .cjs | Node syntax check | Execute the file directly, without npm scripts |
| Cargo.toml | Locked offline Cargo build | Locked offline cargo run |
| .csproj | Restore with a private package cache and local or empty feed, then build | Run without rebuilding or using launch profiles |

Use adjacent manifests, a single default binary and a clean destination for dependency folders. Complex workspaces, custom scripts, arguments and services require manual verification. Choose the provisioned folder for projects that need prepared packages. Allow space for the full migration, dependencies and build output on the temporary drive.

A nonzero exit or timeout stops later stages. Checks have 180 seconds each and launch has 30 seconds. Process cleanup is best effort. Timeouts do not prove failure or health. A zero exit only confirms that command completed. Review functionality separately before retiring the source. **Save receipt** writes a private JSON record with relative entry, hashes, times and exit codes. Child output is discarded.

Run python -B -m unittest test_migration_readiness for Python coverage and python -B -m unittest migration_launch_checks for disposable Node, .NET SDK and Cargo fixtures.

## 05.32 · Intelligent build failure diagnostics and repair planning

Open **Environment setup → Build checks** and review the trusted command sequence as in 05.31. A failed command or timeout opens **Repair plan**. Check **Commands and inputs** for the selected entry, package location and executable. No repair, package installation or retry runs automatically.

The runner drains combined standard output and error, keeping at most the first and last 32 KiB per command for classification in memory. A truncated sample is flagged. Only predefined signals, explanations and steps enter the receipt alongside the existing relative entry, hashes, times and statuses. Child output, module names from errors and suggested shell commands are never copied into a plan. Keep receipts private.

Python and Node patterns cover syntax, import and missing file errors. Cargo and .NET checks include locked dependency resolution, linker, SDK and compiler issues. This is a heuristic. Output may be misleading, localized or incomplete. A timeout takes precedence over text, and an unknown failure calls for private reproduction. Success and skipped stages do not generate repairs. Failures before a command runs, including stale migration evidence, remain separate validation errors.

Apply any reviewed changes in a separate working copy. If source files changed, create and validate a new migration before repeating checks. Do not discard the original based on a suggested fix.

Run python -B -m unittest test_migration_diagnostics for classification and privacy coverage. The migration_launch_checks suite also exercises deliberately failing Node, Rust and .NET fixtures on Windows.

## 05.33 · Intelligent build repair execution and automatic revalidation

After a failed **Environment setup → Build checks** run, select **Try repair** for supported diagnoses. Choose one change per trial.

* For dependency, import or feed failures, select a different matching provisioned folder from 05.29 or 05.30. No downloads or global installs occur during repair preparation.
* For compiler, syntax, import, module format or missing module failures, select an existing source in the restored component and a corrected UTF-8 file with the same extension (.py, .js, .mjs, .cjs, .rs or .cs, up to 128 KiB). Review the escaped line diff. The trial uses the reviewed bytes even if the replacement file is edited later.

Other diagnoses remain manual. Run only trusted code. A disposable copy does not sandbox builds or prevent access to other files and the network. Review tool and package inputs, approve the trial and confirm the commands. A failed launch requires another explicit launch approval. Otherwise launch is optional. Verification restarts at the first stage and stops at the first failure.

**Save comparison** records both checks and the input fingerprints, without raw logs or corrected source contents. A later failure, regression or continued failure blocks acceptance. Build-only success leaves launch untested. A successful exit cannot establish functional correctness.

**Keep clean copy** requires separate confirmation. It recreates the project from the verified ZIP, stages the reviewed packages and applies the correction in a fresh Repaired- folder. It never promotes the executed directory, overwrites the restored project or reruns code. Python checks use the copied _packages folder via the 05.31 runner. Configure the equivalent import path in your editor. For .NET an empty local NuGet.Config is created when no feed is supplied. Preserve the original until you have tested the new working copy.

Run python -B -m unittest test_migration_build_repair and, with Node installed, python -B -m unittest migration_launch_checks.Launch.test_node_package_repair.

## 05.34 · Intelligent build repair history and recovery management

Choose tracking on the repair approval screen. It defaults on for previously tracked migrations and off for others. First-time tracking asks to store the original project and ZIP locations. The local migration database also stores trial timestamps, failure signals, before and after stages, exit codes, relative source names, input fingerprints and any kept copy path. It excludes raw logs, corrected source contents and diffs. **Forget** on the migration removes its linked history and leaves files in place. Previously unrecorded trials cannot be reconstructed.

From **Migration history & recovery**, select the original copy and open **Build history**. Search by entry, failure, outcome or action. Suggestions require the same tracked copy, migration fingerprint, entry, tool and tool hash, initial dependency fingerprint, failure stage, category and signal. A full launch pass ranks above a build-only pass for each action. These are historical observations, not proof of causation or permission to apply a change.

* **Unfinished** means the trial began without a recorded result. Check whether a job is active before restarting. Cancelled checks and stopped checks remain distinct from failed builds.
* **Check publication** means the output location and expected contents were recorded before the final rename but confirmation is missing. Choose **Verify copy** to hash the folder. Only a full match confirms publication. Missing or changed files are left alone. Checks cover names, directory structure and file bytes, not timestamps, permissions or application health.
* **Restart review** checks the original tracked restore and ZIP again, asks for any previously used baseline package folder and discovers the current tool. Review the inputs before approving execution. Select the repair again if the failure recurs. Historical data never replays a command or stores a source patch.

Run python -B -m unittest test_migration_build_history for persistence, interruption, cancellation, matching and isolation checks.

## 05.35 · Intelligent cross-project repair knowledge base

Open **Migration history & recovery → Repair knowledge** for local patterns across tracked migrations. Search by tool, stage, signal, action or result and filter for repeated issues or conflicting outcomes. Existing 05.34 repair trials contribute automatically. For a tracked project, optionally select **Record recognized failure signals** before running Build checks to include observations without a completed trial, such as SDK incompatibilities. Each observation keeps the latest timestamp for that signature. Unknown failures and timeouts have no specific signature.

After a recognized failure, **Compare projects** excludes the current restored path and ZIP fingerprint. Matching requires the same tool family, stage, category and failure signal. The view separates identical executable hashes and package setup mode from different modes or executables. Setup mode means the presence or absence of prepared dependencies. It does not establish identical packages, versions or operating systems.

Within each match group, actions with more distinct ZIPs passing launch come first. Counts distinguish repeated attempts from unique ZIP fingerprints. Two revisions of one project can be two ZIPs. Build-only passes, regressions, later failures and continued failures stay separate. Incomplete, cancelled and stopped trials never count as successes. Inconsistent evidence is excluded. Observations without matching trials carry no repair outcome.

The view reads the local migration database on demand. It does not open project files, copy patches, recommend a specific package from another project or execute commands. Forgetting a tracked migration removes its contributions on the next load. Recheck any proposed change independently on the intended project.

Run python -B -m unittest test_migration_knowledge for matching, scope, privacy and outcome checks.

## 05.36 · Intelligent predictive build failure prevention

Open **Build risks** in the migration import preview or the build review. Select a finding to see its scope, evidence and suggested first check. **Check this PC** adds destination tool results after the usual approval. Restarting a check from repair history refreshes the forecast. Import and execution confirmations include counts. All existing setup holds, integrity checks and trust approvals still apply.

- **Conflict** identifies inconsistent declarations, such as two unconditional numeric pins for one normalized Python package, competing managers, or direct npm dependencies outside supported version ranges in an adjacent v2/v3 package lock. A checked runtime mismatch also appears here.
- **Review** covers incomplete setups, unverified lock entries, inspection gaps and declared packages without a prepared folder. Check parent workspaces, optional dependencies and overrides. The analysis uses the verified ZIP pass, with a 256 KiB per-file and separate 16 MiB total budget for npm locks. It does not resolve transitive packages.
- **History** requires a recognized failure at the same tool and stage in at least two distinct other ZIPs. The same digest or destination path is excluded. Import matches tool families. Build review also requires the same executable fingerprint and prepared/unprepared mode. Repeated trials cannot increase the ZIP count. Related snapshots can still come from one project. A build-only pass gives no evidence of a successful launch.

Build review uses the selected component, looking up the nearest Python or Node declaration for nested entries. ZIP-wide inspection gaps remain visible. The Python interpreter running the check is compared with supported numeric requirements. Other tool versions depend on the separate destination check. Findings are heuristics without calibrated probabilities. No findings means only that the available rules found nothing. No project commands, installations or repairs are triggered by opening this view.

## 05.37 · Intelligent preventative repair planning

From import preview, build review or a restarted check, open **Build risks → Plan repairs**. Select a numbered step for its evidence, prerequisites, proposed action and verification criteria. The list is a suggested working order. Independent steps can be reviewed separately. Existing approval and integrity checks remain in control.

The planner groups related findings by rule, component and tool. Review incomplete inspection and manager ownership first. Reconcile conflicting pins and locks in a separate source copy before preparing packages. A tool mismatch can affect setup in multiple folders, while a manager conflict applies within its own component. Prior failures only produce optional checks. Even an empty forecast includes fresh preflight and a disposable trial. Check launch separately when needed.

**Save private plan** writes a new JSON file to a selected local folder outside the migration target, prepared environment and backup vault. It includes ZIP identity, relative names, available tool and environment fingerprints, evidence, step numbers and prerequisites. Keep it private. The file omits absolute project paths, raw logs and source contents. It records a point-in-time recommendation with no execution authority. Refresh the plan after changing inputs or running destination checks. No commands are run, dependencies installed or source files modified by planning.

## 05.38 · Intelligent preventative repair execution

From import or build review, open **Build risks → Plan repairs**. Choose an independent conflict and **Review repair**. Trials use the live, verified ZIP. JSON plans have no execution authority. Steps with unresolved prerequisites, history, runtime changes and installation remain manual.

- **Python pins** supports a single conflicting distribution with up to 20 unconditional numeric version choices in requirements.txt. Choose the existing pin to keep. Only the competing lines are removed. Review complex files and line continuations manually.
- **npm lock drift** accepts a trusted UTF-8 package-lock.json replacement (v2/v3, up to 128 KiB). Review the entire proposed file privately. Check sources, package integrity and transitive changes yourself. Only direct numeric constraints and available root dependency declarations are compared. No package manager runs.

**Run disposable trial** requires approval. It rechecks the ZIP fingerprint and any restored baseline, applies the reviewed bytes to a temporary copy, rebuilds the package and verifies every project file against the expected hashes. Before and after counts cover static ZIP findings only. The temporary copy is discarded. No destination probes, historical predictions, installs, builds or launches run during the trial.

**Save verified ZIP** requires separate approval. It repeats the trial and publishes a new unencrypted ZIP only if the chosen conflict clears with no new findings and the repeated results match. Choose a private local destination outside the project, prepared dependencies and backup vault. Other existing findings can remain. The original ZIP and restored project stay unchanged. To roll back, close the trial or use the original ZIP again. Reopen the new ZIP in import preview, repeat destination checks and prepare new dependency receipts for its fingerprint before testing a build.

## 05.39 · Intelligent preventative repair history and recovery

Select **Record ZIP paths** in a preventative trial or save to keep a local receipt. The option starts off for each new trial and follows the tracked trial into its save review, where it can be changed. Earlier and untracked operations cannot be reconstructed. The local migration database stores paths, declaration name, timestamps, fingerprints, outcome and counts. It excludes replacement bytes, diff text and raw errors. A save links to its recorded trial. Search by fingerprint to locate later repairs of the same ZIP.

Open **Migration history → Preventative history** and choose **Check files**. The dashboard lists recorded outcomes and the last file check. Opening the dashboard alone does not read the ZIPs. A separate SQLite lock prevents reconciliation or forgetting while a tracked operation is active. The operating system releases the lock if the process exits.

- An unfinished trial or save without a publication target becomes **Interrupted**. Review the verified original to start again.
- Immediately before publishing a new ZIP, the app commits its destination and expected fingerprint. A matching, valid file lets **Check files** recover the receipt after an interrupted save. A changed or unavailable file stays pending. Reconnect removable storage and check again.
- **Review original** and **Review corrected** require a successful check. Import preview checks the fingerprint again before showing the package. Reconciliation never reruns project code, applies a stored repair, moves files or removes temporary directories left by an abrupt exit.
- **Forget receipt** removes the selected record only. Related records can still reference the same ZIP. Forgetting a tracked migration copy and forgetting a preventative receipt are independent.

A verified ZIP establishes file identity. Review its provenance and run a trusted build separately.

## 05.40 · Intelligent unified project recovery center

Open **Storage → Recovery center**. Select a row to see the recommended next step, the highest priority in each related workflow and the selected record’s evidence. Search by project, path, status or ZIP fingerprint. The filters narrow the queue while the totals cover the full report.

- **Urgent** flags damaged snapshots and unfinished work. A job may still be running. Check its status before retrying.
- **Review** flags problems such as unavailable vaults, paused schedules, receipt warnings and failed checks.
- **Unchecked** includes snapshots with only index and object size checks, unverified ZIP receipts and build trials still awaiting launch checks.
- **Recorded** describes past evidence. Revalidate before relying on a copy.

The report counts each project once at its highest priority. It uses full paths, tracked copy IDs and lifecycle links. A preventative receipt links by ZIP path and fingerprint only when the evidence identifies a single project. Unresolved ZIPs count separately. Build history shows pending attempts and the latest completed result per tracked copy and input signature. Older attempts remain accessible in build history.

**Refresh** rereads local records and performs quick checks of scheduled and lifecycle-linked vaults. Use **Add vault** for other backup locations in this session. **Verify vaults** reads file contents across the included vaults. **Verify snapshot** checks one snapshot in the backup dashboard. A subsequent quick scan reports unchecked snapshots again. Unavailable sources can leave gaps. An empty queue does not establish that a project is protected.

Review opens the corresponding history or schedule. The center does not automatically restore files, retry repairs, publish copies, start builds or launch projects.

## 05.41 · Intelligent recovery readiness assessment

Open **Storage → Recovery center → Assess readiness** and choose a vault or its parent. The app verifies the vault and checks the newest verified recovery point for each exact source path. Registered and scheduled paths without a match appear as gaps. Other vaults, unregistered work and renamed paths can change the result. Check any coverage warnings. From the existing Recovery readiness screen, **Assessment** reuses that session’s verification and restore results.

| Evidence | Points | Scope |
| --- | ---: | --- |
| Verified snapshot | 30 | Index and stored file hashes |
| Latest verified | 10 | No newer damaged copy, date checks pass, age at most 30 whole days |
| Live comparison | 25 | Exact file paths, SHA-256 content and folder inventory |
| Restore passed | 20 | Temporary restore, contents and metadata checks |
| Versioned runtime | 10 | All detected runtime labels include versions and static inspection has no gaps |
| Adjacent lockfiles | 5 | Every supported manifest has a recognized adjacent lockfile |

Unknown or inapplicable checks earn zero. The weights are a review heuristic. The score measures recorded evidence only. A missing verified copy or failed restore is critical regardless of score. Source differences, external inputs, blocking setup issues and old or fallback copies raise difficulty. A declared version can be a range. Lockfile presence does not prove a package can be obtained or that the lock is valid. Even a score of 100 cannot confirm physical independence, service access, installation, build or launch.

**Compare source** asks you to select the original project directory. Pause edits during hashing. Differences include source-only files, changed content, backup-only files and folder counts. Up to ten relative filenames per category are shown. Comparison excludes permissions and timestamps. **Test restore** asks for a separate private scratch location and confirmation before writing temporary files. Neither action executes project code. Refresh to repeat verification after changes. Comparisons and drills are session-only.

Before retiring a PC, keep a separate off-device copy and verify the restored project on the destination. Check external Git data, keys, services and private packages independently.

## 05.42 · Intelligent recovery drill orchestration

1. Open **Storage → Recovery center → Assess readiness** and choose a vault. Select a verified project and click **Schedule drill**.
2. Choose an empty, private local folder outside the vault, known projects and app data. Allow room for the full project. Choose daily, weekly or every 30 days and review the confirmation. Approval covers future snapshots at that exact project path. Private files and secrets are restored without additional encryption. Use trusted storage.
3. Close dialogs. The first drill is queued immediately. The app checks for due work every 30 seconds while open, including in the tray, on Command center, Storage or Duplicates. Scans, backups, other jobs and idle controls can delay it. Only one drill runs at a time. Missed intervals collapse into one run. The next interval starts after completion.
4. Open **Storage → Recovery center → Recovery drills** for history, **Queue now**, **Pause**, **Resume** or **Remove**. Removal also clears this schedule’s receipts after confirmation. It leaves the vault and original intact.

Each run verifies the vault, inspects setup declarations and adjacent dependency locks, and restores only the enrolled project’s newest verified snapshot into temporary storage. It compares paths, empty folders, file sizes, hashes and metadata. It skips live source comparisons, package installation, network access to dependency providers and execution of restored code. An older verified fallback can pass a drill while still missing recent work.

The local SQLite history records paths, recovery point, start time, total elapsed time including verification and cleanup, coverage, finding, outcome and evidence score. The maximum is 75 because live comparison is excluded. This duration estimates the drill workload only. A lower score, loss of latest coverage, a new setup blocker, a worse restore result or unavailable storage flags a decline against the previous scored drill. A stop does not count as a decline. Open Assessment for a full manual comparison.

A changed or unavailable location, unexpected scratch contents or a cleanup error pauses the schedule. An abrupt exit can leave an unfinished receipt and temporary private data. Check that no drill is running and inspect scratch storage before resuming. Library Sorter does not delete unknown leftovers. If the enrolled folder identity changed, remove and enroll again after reviewing the new location.

## 05.43 · Intelligent recovery analytics and reliability forecasting

Open **Storage → Recovery center → Recovery drills → Analytics**. Each schedule keeps its own history, including when two vaults protect the same project. Search by project, vault or warning. **Recovery drills** returns to the selected enrollment. Refresh reads the local SQLite database in read-only mode. It never connects to vaults or starts drills.

The table covers the last 12 attempts per enrollment in receipt order. **Latest** counts passes on the latest verified recovery point divided by completed outcomes. A pass with setup warnings counts if the latest copy was verified. An older fallback, metadata mismatch, missing copy, failed restore or blocked storage check does not count as a latest-copy pass. Stopped, interrupted, unfinished and unknown results are excluded from that fraction and remain visible. Evidence bars show scores out of 75, oldest first. See the selected project for timestamps, exact outcomes and recommendations.

**Next drill** estimates another latest-copy pass under similar conditions. It uses only completed outcomes from the last 12 schedule intervals within that window. The smoothed fraction is (latest-copy passes + 1) / (eligible results + 2). Eight passes in ten eligible results gives 75%. This heuristic reduces extreme estimates from small samples. Repeated checks can be correlated. It cannot predict disk failure, live-source loss or build success.

The estimate requires five eligible outcomes across at least three UTC dates. It is withheld for paused schedules, unknown statuses, inconsistent clocks, incomplete latest attempts, results older than two intervals or a latest result without a current pass.

- **Act now** covers the most recent completed failure or an unfinished or interrupted latest attempt. Stopping a later drill does not clear an earlier failure.
- **Review** covers recurring failures (at least two in five results), worsening latest-copy pass counts, lower median scores, setup blockers, fallback coverage, stale evidence and receipt problems.
- **Watch** includes pauses, warnings, an estimate below 75% and slower drills. **Learning** indicates insufficient evidence. **Stable** means no current warning met these thresholds.
- Trend checks compare the latest three observations with the preceding three. A score decline of five or more median points triggers review. Timing uses successful full drills, including vault checks and cleanup. A median increase must reach both five seconds and 25%. Vault growth can increase elapsed time even when restore speed is unchanged.

## 05.44 · Intelligent adaptive recovery scheduling

Open **Storage → Recovery center → Recovery drills → Analytics → Adaptive scheduling**. Filter by frequency recommendation and select a row. **Review change** displays the project, vault, current and proposed intervals, storage estimate and reasons. Confirm to update only that enrollment. Opening or refreshing the view never changes timing or runs a backup or drill.

- Activity counts Modified events over seven days from a complete registry scan within seven days. Each event represents observed change between scans. Multiple saves between scans can count once. Missing or stale registry records cannot establish inactivity.
- For recent changes or an Act now or Review result on the same source and vault, suggest backups at least daily. Three or more changes suggest every six hours. Faster backup settings stay intact.
- Suggest weekly drills for active work, daily for at least three changes or an Act now or Review result. Editing mode or a median of at least ten minutes across the last three successful drills limits proposed increases to daily backups and weekly drills. Existing faster intervals stay intact.
- Only drills can slow down. Require Stable analytics, 30 days without a registry event, clean latest-copy passes throughout the displayed history and at least eight eligible passes across seven UTC dates spanning seven current intervals. Suggest daily to weekly or weekly to every 30 days. Longer intervals delay detection of damage.
- The review checks enrolled folder identities and snapshot indexes and sizes once per vault. A changed location, unreadable index, missing or damaged latest snapshot, nonempty scratch folder or low space puts the affected change on hold. Budget the largest recorded project snapshot plus 256 MiB on scratch storage for drills or the backup vault for backups. This conservative estimate cannot predict actual incremental writes or future project growth.

On approval the app regenerates the proposals and checks the schedule generation before writing. If the recommendation changed, refresh and review again. The next run keeps its deadline or moves earlier to fit a shorter interval. Existing idle settings, pause state and history are preserved. No enrollment, restore or content cleanup occurs.

## 05.45 · Intelligent recovery policy management

Open **Storage → Recovery center → Policies**. Filter by path, policy or issue and select projects individually or use **Select visible**. Review the affected paths before confirming. Assignments use the exact source path across vaults. Reassign after moving a project. Unassigning removes these extra constraints and leaves existing schedules in place.

| Preset | Maximum backup interval | Maximum drill interval | Newest snapshots kept | Days kept | Minimum score out of 75 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mission-critical | 1 hour | 1 day | 30 | 90 | 75 |
| Active development | 6 hours | 7 days | 10 | 45 | 65 |
| Experimental | 24 hours | 7 days | 5 | 30 | 55 |
| Dormant | 168 hours | 30 days | 5 | 90 | 60 |
| Long-term archive | 168 hours | 30 days | 12 | 365 | 65 |

Use **New from policy** to customize these starting points. Editing a custom policy affects every assigned project. Only unused custom policies can be deleted. Refresh after another window changes the local catalog.

**On target** reflects local schedule records and current drill receipts. Review missing, paused, mismatched or overdue protection and check the latest drill score. This view does not verify live files, count retained copies or guarantee a successful restore. Set up missing schedules separately. **Adaptive scheduling** applies policy interval limits to recommendations. Each timing change still needs approval.

Retention previews protect both the newest required snapshots and all snapshots within the age window. Stricter manual settings still apply. A policy cannot recreate lost copies. Cleanup requires separate confirmation and rechecks the policy before removal. Assigning a policy alone starts no jobs and deletes no data.

## 05.46 · Intelligent recovery policy compliance & drift monitoring

Open **Storage → Recovery center → Policies → Compliance** to record a check. **Check now** repeats it. Search by source path, policy or finding. Select a row for observations and a suggested next step. **History** shows the last 2,000 closed findings. The monitor never repairs projects, changes schedules or removes backups.

**Enable monitoring** opts this installation into hourly checks while the desktop app is running and eligible for idle scheduling, including in the tray. Busy jobs, modal windows and other pages can delay checks. After restart the first eligible idle check can run immediately. New gaps and incomplete coverage trigger tray notices when available. Pause monitoring to stop background checks while keeping history.

- Critical covers missing, paused, unverified or overdue backups. Other gaps rise to High after 24 hours between observations. Mission-critical gaps and low scores already start at High or above.
- Each exact project path, policy definition and issue type has one open record. Multiple vaults contribute to the same project finding. A changing low score updates the detail. A cleared issue starts a new record if seen again.
- Duration measures the span of observations, including any gaps in monitoring. A complete check closes absent issues as Cleared, Policy changed or Unassigned. Incomplete checks preserve the previous results.
- Only assigned projects and the local schedule and drill evidence from 05.45 are evaluated. Verify snapshots separately. The monitor cannot establish actual retention coverage or detect events between checks.
- The local recovery-drift.sqlite3 database contains project paths, policy definitions and observation history. The recovery-drift.enabled marker stores the opt-in.

## 05.47 · Intelligent recovery policy remediation planning

Choose **Storage → Recovery center → Policies → Compliance → Repair plans**. Opening or refreshing the queue records a compliance observation and checks scheduled storage for affected projects. Incomplete coverage stops planning. Each project appears once, ordered by its highest priority finding and then observation age.

1. Select a project. Review findings, storage checks and the ordered steps. A missing enrollment, paused schedule, changed identity, unavailable estimate or insufficient space blocks approval. Resolve the prerequisite in Backup schedules or Recovery drills and refresh.
2. Check capacity for each destination and scratch folder separately. Estimates use the largest indexed project snapshot in that vault plus a 256 MiB reserve per run. They cannot predict future growth, simultaneous jobs or actual restore success.
3. Approve a pending plan to save a local review in recovery-plan-reviews.sqlite3. Revoke it from the same screen. Both operations repeat the checks. A different policy, finding episode, schedule generation or estimate requires review again. Free space can fluctuate while still sufficient.
4. Carry out any schedule changes separately in **Adaptive scheduling**. Verify backup coverage before running drills. Recheck compliance afterward. An approval records intent only and grants no permission to execute repairs.

## 05.48 · Intelligent recovery policy remediation execution

In **Storage → Recovery center → Policies → Compliance → Repair plans**, approve a current plan and choose **Review changes**. Select one existing backup or drill interval that exceeds its policy maximum. Review the project path, vault, timing and space estimate. **Apply change** requires a separate confirmation for each action.

The app repeats planning, checks persisted approval and checks both schedules for intervening edits. The selected interval becomes shorter. The existing deadline stays in place if earlier. Scheduled jobs may run sooner. Reopen Compliance to check remaining issues and review a fresh plan before applying another correction. Enrollment, resuming paused jobs, running drills, restoring files and removing snapshots remain separate operations.

Each verified change and its receipt commit in one SQLite transaction inside the affected schedule database. A cancellation before commit rolls back both. After an interruption, open **Receipts** from Compliance or Repair plans to check the outcome before retrying. SQLite recovers uncommitted writes on reopening. Local receipts include paths, schedule settings and identifiers.

**Roll back** requires a separate confirmation and restores the earlier interval and due time with a fresh generation. This may reintroduce a policy gap or make the job immediately due. Rollback is unavailable after the schedule changes, including a job claim or execution. It cannot reverse work already performed by a job. Successful rollback records a linked receipt.

## 05.49 · Intelligent recovery remediation history & effectiveness analytics

Open **Storage → Recovery center → Policies → Compliance → Receipts → Effectiveness**. Search by project path, vault or correction receipt. Filter by policy, schedule or outcome. The cards summarize the filtered rows. **Refresh** reads existing evidence. **Run compliance check** records another observation.

- **Cleared / assessed** counts corrections whose interval gap cleared and has no observed return, divided by cleared, recurring and still-open corrections. A dash means there are no assessed corrections.
- **Median to clear** measures time from the correction to the first observed clearance, including later recurrences. Observation cadence affects this metric.
- **Recurring** means the same project, policy definition and interval gap appeared again after clearance. Drill findings cover the project across vaults. If several corrections address one episode, only the latest eligible correction is assessed.
- **Pending** awaits another observation. Rollbacks, unassignments, policy changes, superseded corrections and ambiguous or expired evidence are excluded from the denominator. Rollbacks appear under the original receipt.
- New corrections save the finding ID, first observation, policy definition and check count atomically with the existing receipt. Older receipts require an unambiguous time match. Drift history retains 2,000 closed findings, so older outcomes can become unknown.

This report measures observed interval compliance. It cannot establish causation, continuous coverage or successful recovery. Review repeated gaps against capacity, schedule edits and vault coverage before changing policy. Recommendations do not edit settings.

## 05.50 · Intelligent recovery policy optimization

Open **Storage → Recovery center → Policies → Optimize** or **Effectiveness → Optimize**. Select an assigned policy. Review the recorded outcomes and the two suggested limits, then try other backup and drill intervals. **Current limits** resets the preview. **Suggested limits** restores the recommendation.

- Policies with more recurring or still-open corrections appear first. Counts describe retained correction outcomes for currently assigned sources under the same policy definition. They are not counts of all active violations. Inconclusive outcomes and other policy revisions are excluded from these counts.
- The latest relevant recurring or open correction prompts investigation. Missing, paused, storage-blocked or noncompliant schedules also take precedence over tightening. Pending checks and rollbacks warrant review. When at least two distinct projects and a strict majority support a faster cadence in Adaptive scheduling, the preview can suggest one step tighter. Each source votes once per schedule type regardless of vault count. Recommendations never relax a limit.
- The cards estimate additional runs over 30 days if every eligible slower schedule met the preview limits. Each schedule contributes the difference between its target and current average run counts. Fractional values are averages. Existing faster schedules stay unchanged. The estimates exclude blocked and missing rules and ignore downtime, contention, actual job duration and incremental storage growth.
- **Save policy copy** requires a unique name and confirmation. The new profile inherits readiness and retention settings. Manual previews with weaker limits show a warning. Saving never assigns projects or retimes jobs. Use Policies and Adaptive scheduling to review those changes separately.

## 05.51 · Unified development intelligence integration and system audit

See the [integration report, tool map and release checks](development-audit.md).

## 05.52 · Real-world development intelligence pilot and acceptance testing

See the [pilot instructions, findings and physical acceptance checklist](development-pilot.md).

## 05.53 · Development intelligence pilot diagnostics and acceptance remediation

See [diagnosing and rechecking a pilot](development-pilot.md#diagnosing-and-rechecking-a-pilot).

## 05.54 · Development backup compatibility

Choose **Preview backup** from the protection plan, pick a private destination outside the project and select a scope. For a nested project, the dialog looks for common workspace markers in its parents. Review the exact source path. A component preview covers only that component.

- **Full project** is the default. **Analyze files** previews regular files and lists unsupported links, junctions, cloud placeholders and other blocked entries without following them. A blocker disables creation and scheduling. Inaccessible paths, invalid names, mount points, nested vaults and read errors can still stop analysis.
- **Source only** skips selected directory names at any depth. The defaults are `.next`, `node_modules`, `.venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache` and `.ruff_cache`. Matches use exact spelling. The scanner does not prune directories within included `.git` trees. A link at the exclusion boundary itself remains a blocker. Ordinary files, hidden files, ignored files and secrets outside the exclusions remain included without encryption.
- The preview shows each omitted root, entry count, estimated logical bytes and unknowns. The estimate visits up to 250,000 excluded entries across all roots, without hashing excluded files. Links, unreadable paths and unmeasured entries contribute zero bytes. This estimate does not predict incremental storage savings. Directory names alone cannot prove files are replaceable. Check for vendored changes, nested projects and local data. Use **Change scope** to include any directory you need. Keep dependency manifests and lockfiles and verify you can rebuild separately.
- Acknowledge the exclusions, choose **Create snapshot**, then confirm. Source-only indexes record rules and omissions in **Library Sorter Source Backups**. Select that vault or its parent in **Backup dashboard** to review exclusions, verify and restore. Restore recreates only included files. No dependencies are installed. The regular full vault still uses version 1. Source-only version 2 requires this update. Automated schedules, retention, migration and full recovery readiness remain limited to full snapshots.

### Pilot regression check

On a disposable Next.js copy with a junction under `.next/node_modules`, preview **Full project**. Expect a blocked path and disabled creation. Choose **Change scope → Source only** and analyze again. Confirm the excluded root, included source, lockfiles and private destination. No vault should be created during preview. After an approved test snapshot, restore into a separate directory and compare included file hashes. Confirm the junction target and omitted output are absent. An unchanged second preview should show zero new content.

## 05.55 · Backup Reliability & Recovery Intelligence

Open **Storage → Project registry → Backup dashboard**. Pick the parent such as
`D:\Development Backups` to discover both standard vaults immediately inside it.
Pick a specific vault to restrict the review. An inaccessible sibling produces an
incomplete scan warning. Reconnect missing drives and check permissions. If a writer
lock remains after a crash, check for active writers and verify the existing snapshots.
Preserve the vault for inspection. The app never removes a stale lock automatically.

- **Verify all** checks both scopes in the selected view, including filtered-out rows.
  Stored bytes are counted once per object within each vault. The same bytes in two
  vaults occupy space twice. Retention and recovery readiness remain full-vault tools.
- **History** shows up to five recent dashboard verification results or failures per
  snapshot path in UTC. The desktop saves these and the last successful picker locations
  in `%LOCALAPPDATA%\LibrarySorter\backup-dashboard.ini`. Delete that file while the app
  is closed to reset preferences. A different drive can reuse the same path. Refresh
  starts a fresh scan and past results never grant current verified status.
- Select a snapshot and choose **Files and changes…**. The default baseline is the
  nearest readable, undamaged earlier snapshot of the same source in this vault.
  Change the baseline or choose **No comparison** to browse all included files.
  Names are relative and content comparisons use indexed SHA-256 values. Timestamp
  and mode changes are ignored. Renames appear as deletion and addition. Exclusions
  can also explain an apparent deletion. Verify both snapshots to check stored bytes.
- Search or filter, select a file, then choose **Restore file…**. Deleted files use
  the earlier version. For a modified file use **Restore earlier version…** to recover
  the old bytes. Confirm the displayed snapshot and a private destination. The app
  hashes the restored file before publishing its relative path in a fresh folder.
  It never replaces an existing project file. Protect secrets in unencrypted copies.
- Rebuild guidance uses root manifest names from the selected snapshot. Inspect
  trusted scripts, runtime versions and required services before installing anything.
  Use an isolated copy to rebuild omitted dependencies and outputs, then test startup.
  Hash verification alone cannot confirm the application works.

See the [development backup roadmap](backup-roadmap.md) for acceptance and remaining work.

## 05.56 · Intelligent Project Consolidation & Workspace Cleanup

Open **Storage → Development hub → Workspace consolidation**. Choose **Review projects**
and select the parent of trusted local checkouts. The first pass reads working files,
including ignored and private files, and runs local Git commands. Configured Git filters
can run. No GitHub login, network fetch, commit, branch change or automatic move is
requested. Cached origin refs can be stale. Review **Scan notes** before drawing
conclusions about missing copies.

### Review a group

- Discovery includes Git markers and top-level manifest projects. Loose source folders,
  ZIPs and nested non-Git components are outside the independent project list. Hidden
  and generated directories have discovery limits. A truncated scan blocks quarantine.
- GitHub groups use normalized origin names. Ordinary projects without Git group by
  exact relative working-file paths, SHA-256 digests, sizes and modes. Unknown Git
  origins stay separate. Folder names and matching branch tips alone never prove identity.
- The suggested primary favors independent locations over linked checkouts, then
  main or master, recent working-file timestamps and shallower paths. Select **Use as
  primary** to change the comparison for this session. This choice does not relocate
  anything. Confirm which copy your editor, build scripts and services actually use.
- Review **Only here**, **Modified** and **Only in primary**. The detail pane shows up to
  200 paths per category. File comparisons include ignored files outside generated
  folders. Branch evidence highlights ahead, diverged and missing cached refs.
  Check the actual remote separately before publishing or retiring any project.
- Matching bytes are logical file sizes compared to the primary. The potential total
  excludes blocked comparisons and counts each secondary separately. Hard links,
  compression, storage allocation and overlapping trees can distort estimates.
  Generated estimates cover common caches, node_modules, venv and .venv. A newer
  dependency input than the directory timestamp suggests a rebuild check. Directory
  timestamps cannot establish installed package versions or prove safe removal.

### Check a full backup and quarantine one copy

1. Keep all applications and file writers paused. Test an independent full restore.
   Select a secondary and choose **Check full backup…**. Pick the trusted full project
   vault or its immediate parent. A source-only backup cannot qualify.
2. The check reopens both projects and compares complete working trees, including
   generated files, hidden files and empty directories. Git administration data can
   differ between independent clones. The selected copy's own Git data must be
   covered by the full backup. Local edits, branch or ref differences, worktrees and
   their hosts, unsupported links, hard links, nested Git markers, incomplete trees and
   other blockers keep the action unavailable. Preserve blocked projects for manual review.
3. The selected path must have a matching full index with identical folders and file
   records. Each referenced object is checked by size and SHA-256. A previous dashboard
   verification cannot authorize the move. Review both paths and the index. Confirm and
   type the exact secondary folder name. Canceling leaves the project in place.
4. Library Sorter rechecks coverage under a vault lock, writes the receipt, and renames
   the entire secondary folder beside its original location as `.library-sorter-hold-<id>`.
   Nothing is merged or purged. **This frees 0 B.** External references and scheduled
   jobs using the original path can break. There is no filesystem freeze, so keep other
   writers paused through completion. A verified backup covers regular file contents.
   External dependencies, permissions and application startup require independent checks.

### Restore a held workspace

Choose **Workspace consolidation → Receipts and restore**. Review the original and held
locations. Select **Restore original** and confirm. The app checks the receipt hash,
volume and folder identity, and tree fingerprint before an exclusive rename. If the
original path is occupied, held data changed or the drive is missing, preserve both
locations and investigate. Receipts stay under the local Reports folder in
`Workspace receipts`. Keep them private. Receipt hashes detect accidental changes and
do not authenticate an untrusted receipt.

After interruption, inspect the receipt and both locations. **Original in place** can
mean the move never happened or was undone. Check for active writers before investigating
any remaining lock. No background task clears these locks or purges held projects.

## 05.57 · Intelligent Git Worktree Management & Dependency Reclamation

Open **Storage → Development hub → Git worktrees → Review worktrees**. Select a trusted
parent containing your main checkout and the linked worktrees you want to review.
You can also open **Git worktrees** from Workspace consolidation. The scan reads
working files and invokes local Git. Configured filters may run. No fetch, push,
branch deletion, force removal or prune is performed. Keep backup storage private.

### Understand a worktree family

- Each registered host heads its own group. An independent clone with an identical
  GitHub origin has separate Git storage and appears separately. The 05.56 comparison
  view also prefers a host when suggesting a primary. A suggestion does not establish
  which branch your application uses.
- Select the local **Integration branch** whose history should contain finished work.
  The initial choice is main, master, then develop when present. Without one, select
  a local branch. **Merged** means the tip is reachable from that baseline. A squash
  or rebase can obscure original ancestry. Shallow histories block retirement.
- **All local branches** includes branches without a checkout. **Cached origin**
  compares the same branch name against local origin refs. Ahead, Behind, Diverged,
  Same tip and No cached ref reflect the last locally available evidence. Check the
  actual remote yourself before retirement. A 90-day commit age prompts review only.
  It does not establish last use or authorize removal.
- **Detached HEAD** lists local, remote-tracking and tag references containing the
  commit. If there are none, preserve the commit before switching. A reachable tip
  says nothing about uncommitted files. Detached worktrees remain protected.
- Review **Scan notes** and each row for missing, locked, outside-scope, unsafe or
  prunable locations. A missing registration is never pruned automatically.

### Measure dependency storage

Generated folders include common caches, virtual environments and build outputs.
The scan hashes readable regular files without following links. The per-checkout
Repeated column counts bytes whose SHA-256 and size occur in another checkout
in this scan. Do not sum this column. **Extra logical copies** is scoped to one
family. For each content digest it subtracts the largest occurrence count in any
one checkout from the family total. It does not count repetition within one checkout
alone. Partial measurements can undercount content. Repeated content can still be
required by every checkout.

The details show estimated file allocation where available. Compression, filesystem
sharing and snapshot overhead affect the actual space freed. Shared hard links,
unsupported links and unmeasured allocations block dependency release.

### Approve one action

Stop writers, review the exact source and choose private backup storage outside the
projects, preferably on a different drive. Approving the first prompt creates a new
full snapshot of the selected target. This can include secrets without encryption.
Review the verified index and impact, confirm removal separately and type the exact
phrase. Cancel to retain the backup without removing anything. After confirmation,
the app rechecks Git, content, directory identities and backup objects under a writer
lock. Keep writers stopped throughout. There is no atomic filesystem freeze.

- **Preview dependency cleanup…** selects one ignored dependency or cache folder.
  Release requires Windows. Supported names include node_modules, .next, .venv, venv,
  .nuxt, .turbo and the standard source-backup Python caches. Tracked or non-ignored
  files, detected private settings, nested Git data, modified checkouts and unsupported
  entries block release. Build, dist, target and coverage are measurement-only.
  Each reviewed file is checked again by Windows handle before deletion. No directory
  sweep is used. A failure can leave a partially cleared directory. Recover from the
  backup and inspect the result before trying again.
- **Preview retirement…** requires a clean linked checkout on a named local branch
  merged into the chosen integration branch, with a matching same-name cached tip.
  Main, master, develop, the baseline, hosts, independent clones, locked worktrees,
  detached checkouts, submodules, unsafe index entries, ignored files, generated
  folders and local changes are protected. Git performs a single unforced worktree
  removal. The local branch and host remain. The file snapshot is scoped to the
  checkout. It does not preserve shared Git storage, private worktree reflogs or
  external services. Back up important repository history separately.

### Recover from a receipt

Open **Git worktrees → Recovery receipts**. The app writes a hashed JSON receipt in
the Reports folder under **Worktree receipts** before starting removal. A receipt
records intent and the backup index. Check the actual paths after interruption.
Preserve the entire vault and trust only your own receipts and repositories.

- **Recover files** restores into a new folder and excludes the stale root .git
  pointer. Review the contents before reconnecting dependencies. This also works
  when the original branch has moved.
- **Recreate checkout** uses Git worktree add for retirement receipts. It requires
  the original host identity, an unoccupied path and the same branch tip. Git creates
  the registration and index without checking out files. The app restores verified
  snapshot bytes so changed Git filters or line endings cannot rewrite the copy.
  If interrupted after registration, inspect the new checkout and recover separately.
  A changed Git configuration can still cause Git to report working changes.

See the [development roadmap](backup-roadmap.md) for pilot acceptance.

## 05.58 · Shared Dependency Intelligence & Environment Reconstruction

Open **Storage → Development hub → Git worktrees**, review a trusted parent,
select the repository family and click **Environments…**. Select a baseline in
**Compare from** and a target row. Comparison runs locally, using Git's existing
trusted-folder rules. Library Sorter never invokes npm, Node or installation scripts.
Git filters configured by a trusted project can still run.

- Compare npm v2/v3 package paths, versions and integrity entries. The first 100
  differences are shown. A shared input set requires identical root manifest,
  lockfile, project npm and Node settings, operating system, machine architecture
  and Node executable bytes on PATH. The executable is hashed as data. This
  describes the current machine and cannot identify which runtime built a tree.
- Automatic recovery covers clean, ignored, regular root node_modules trees with
  matching hidden npm lock records and installed package versions. Optional
  packages may be absent. Other managers, monorepo workspaces, links, missing
  evidence, local packages and unsupported trees require manual review.
  Package metadata cannot prove installed code is authentic or functional.
- **Preview cache…** shows logical size and new content. Choose the same private
  backup parent for each checkout to deduplicate SHA-256 objects in the full
  project vault. Approve only trusted data. Files can contain secrets and are
  stored without encryption. This action alone leaves the checkout intact.
- **Preview idle cleanup…** requires a linked checkout meeting the 90, 60 or
  30 day commit-age threshold. Confirm independently that it is idle. Stop
  writers. A new verified snapshot and local environment reference precede a
  separate typed 05.57 removal approval on Windows. A receipt supports manual
  recovery. Compare estimated allocation with signed source-drive free-space
  changes during removal and since backup started. Concurrent writes, allocation
  and same-drive vault costs can affect the readings.
- After a rescan, **Reconstruct…** uses the latest matching local reference
  under the reports directory for the same checkout identity, branch, commit
  and input set. Review the snapshot path. Recovery checks each file in a
  temporary sibling, rechecks the checkout and publishes only to an absent
  node_modules folder. Each recovered file is an independent copy. Keep the
  reports and the entire vault private. References do not pin snapshots against
  retention. If a reference, runtime or snapshot changes, use Backup dashboard
  to recover a trusted snapshot separately or review a fresh install manually.

This pilot shares stored bytes across snapshots. It does not rewrite active
installations, symlink checkouts, install missing dependencies from the network
or infer safe deletion from matching package versions.

## 05.59 · Live GitHub Synchronization & Publication Audit

Open **Storage → Development hub → Git worktrees**. Review a trusted parent
containing the host and its linked checkouts. Select the family, choose
**Live GitHub audit…** and confirm the displayed GitHub.com repository.
The audit uses the GitHub CLI on PATH. Check `gh auth status --hostname github.com`
first. For private repositories sign in with an account that has read access.
A non-GitHub origin disables the button.

The audit reads the selected origin's branch names and tips twice through
the paginated GitHub API. No local commit IDs, paths or file contents are
included in these requests. Results stay in memory and show the UTC check
time. A failed request or inconsistent inventories discard publication claims.
**Check again…** repeats the live check. If registrations or branch tips
changed, rescan Git worktrees first. The audit never pushes, fetches objects,
updates Git refs, deletes files or enables cleanup. Configured Git filters may
still run on trusted checkouts. Pause writers for a consistent review.

| Signal | Interpretation |
| --- | --- |
| Fully published | The exact HEAD is reachable from at least one live branch. Read **Published through** to see one witness, including for detached HEAD. |
| Local changes | Git sees tracked edits, staged changes or untracked paths. Review the local paths even if the commit is published. |
| Ahead of GitHub / Diverged | Counts compare only the branch with the same name. Another GitHub branch may already contain the local commits. |
| Local only | No checked live branch covers this commit. Preserve it. Review the per-row unpublished commit count before changing branches. |
| Unknown | History, access, index visibility or checkout inspection is incomplete. Preserve the work and investigate. |

**Unpublished** counts commits reachable from that row and absent from every
live branch. Rows can overlap. Do not add their counts. A missing value is
unknown. Counts for uncovered commits are omitted above 500 unique live tips.
The history check walks up to 50,000 commits per 100-tip group. Shallow or
grafted history accepts only exact tips. Missing local objects or truncated
history can still prove positive matches but cannot establish local-only status.
If necessary, refresh history separately in a trusted checkout and rescan.

Select **Other local branches** to include work without an active checkout.
**Remote-only names** shows GitHub branches without same-name local branches.
The lower pane shows up to 100 paths per category. Ignored counts include
collapsed directories. Git status codes distinguish staged and unstaged
changes, untracked paths (??) and ignored paths (!!). Stashes are counted
separately for the whole repository. The scope excludes tags, other remotes,
reflog-only commits, unregistered folders, unsaved editor buffers and verification
of Git LFS objects or submodule repositories. No status is a complete backup
or permission to remove a worktree.
