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
