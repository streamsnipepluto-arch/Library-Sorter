@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".git" (
  echo This is a ZIP copy. See READ-FIRST.txt for the one-time Git setup.
  pause
  exit /b 1
)
where git >nul 2>&1 || (
  echo Git for Windows is required. Install it and reopen this updater.
  pause
  exit /b 1
)
echo Close Library Sorter and any running tests before updating.
choice /c YN /n /m "Update this installation from GitHub? [Y/N] "
if not "%errorlevel%"=="1" exit /b 0
git symbolic-ref --quiet HEAD | findstr /x /l "refs/heads/main" >nul || goto local
git diff --quiet HEAD -- || goto local
echo Checking GitHub for updates...
git fetch --no-write-fetch-head --refmap= origin refs/heads/main:refs/remotes/origin/main || goto failed
git merge-base --is-ancestor HEAD refs/remotes/origin/main || goto local
rem Parse the whole final block before Git can replace this script.
(
  git -c merge.autoStash=false merge --ff-only --no-edit refs/remotes/origin/main
  if errorlevel 1 (
    echo Update stopped. Check the Git message above.
    pause
    exit /b 1
  )
  echo Library Sorter is up to date with the fetched main branch.
  git log -1 --oneline
  echo Ready. Run Test.cmd to check this build or Start.cmd to open Library Sorter.
  pause
  exit /b 0
)
:local
echo Update stopped. Use a clean main branch without local edits or extra commits.
git status --short --branch
pause
exit /b 1
:failed
echo Could not fetch the update. Check your connection and GitHub sign-in.
pause
exit /b 1
