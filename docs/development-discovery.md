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
