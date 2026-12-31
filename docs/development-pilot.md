# 05.52 · Development intelligence pilot

**Storage → Development hub → Run pilot** checks one selected project folder.
Start with a known project, then repeat for a representative workspace on each drive.
Use copies for acceptance testing. Do not install over a working checkout to try a pilot.

## What to verify

1. List a few known repositories, loose scripts, nested projects and locally edited files
   before scanning. Confirm these appear. A consistent report means two scans using the
   same discovery engine agreed on project paths, kinds, language and source counts.
   Both passes can miss the same folder. This is not a byte comparison.
2. Select Git only for trusted checkouts. Cached origin refs can be stale. Live mode
   queries GitHub through your signed-in GitHub CLI. Compare a known branch independently.
   Remote-only counts refer to the selected folder. No Git commits, fetches or pushes
   are requested. Even matching tips do not cover ignored files or submodule content.
3. Investigate every warning in Code projects. Missing recognized source can indicate
   an empty repository, data-only content or unsupported formats. Archives stay closed.
   Review exclusions and coverage limits. A partial scan cannot certify completeness.
4. For a restore trial select a separate existing scratch folder on a trusted drive.
   Only a generated project is backed up. The trial renames its temporary source,
   restores into a fresh folder, compares binary, text and empty files, and checks an
   empty folder. It removes its temporary directories on normal exit. If interrupted
   by a disconnect or crash, review any leftover SorterTrial- or SorterVault- folder.
   Never unplug a drive while writing. A second volume can be on the same physical disk.
5. Save counts only to a new JSON file. It contains counts, statuses, timestamp and
   duration. Paths, repository names, dependencies and content stay out of the report.
   For more than 250 rows, narrow the selection to see additional projects.

For the command line, use Python 3.10+ from a checkout. Omit optional switches to disable
Git, live GitHub queries and the trial respectively.

```powershell
python -I -B development_pilot.py "C:\Projects" --git --live --trial "D:\Scratch"
```

Exit 0 means no inventory review flags within selected checks, 2 means review, 1 means
the run failed. Physical acceptance always remains pending in the automated summary.
The pilot reads source and manifests locally and never adds projects to the registry,
changes schedules, or runs application code. Git may use local repository configuration.

## Acceptance evidence and limits

Four fresh GitHub checkouts in an isolated Linux workspace included one code repository
(476 recognized source files), a metadata-only repository, a ZIP-only repository and an
unborn branch. Three committed branch tips were independently confirmed through GitHub.
All three repositories without recognized source were flagged. A separate full-content
exercise used temporary copies and the project backup engine to snapshot and restore
605 files, including Git metadata. Relative paths and file digests matched before and
after. The trial crossed workspace and memory-backed mounts. It did not test USB hardware.

Before approving a rollout, verify personally expected local projects, GitHub access,
Windows scaling, a physically separate backup drive and a disposable two-PC handoff.
Check recovery from a real backup independently before deleting any originals.
