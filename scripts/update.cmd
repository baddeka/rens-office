@echo off
rem Rens Office on Windows: moves this copy to the newest release, after asking. "Rens Office.bat"
rem calls it, and starts afresh when it sets RENS_OFFICE_RESTART.
rem Only tagged releases (v1.2.3) are offered, never whatever is on main, and nothing changes
rem without a yes: what changed is shown first. RENS_OFFICE_UPDATE=yes updates without asking,
rem RENS_OFFICE_UPDATE=no never checks. A copy that already has the newest release stays as it is.
rem cmd reads this file as it runs, so the step that replaces it ends it on the same line.
rem 1 and 2 answer too: with the keyboard on another alphabet, the Y and N keys only beep.
set "RENS_OFFICE_RESTART="
if /i "%RENS_OFFICE_UPDATE%"=="no" exit /b 0
where git >nul 2>nul || (echo Git was not found, so the office starts as it is, without updating.& exit /b 0)
echo Checking for a new release...
git fetch --quiet --tags origin 2>nul || (echo Could not check for updates ^(no internet?^). Starting the version that is here.& exit /b 0)
set "LATEST="
for /f "delims=" %%t in ('git tag --list "v[0-9]*" --sort^=-version:refname') do if not defined LATEST set "LATEST=%%t"
if not defined LATEST (echo No release yet, so this version stays.& exit /b 0)
git merge-base --is-ancestor %LATEST% HEAD 2>nul && exit /b 0
echo.
echo Rens Office %LATEST% is out. What changed:
git --no-pager log --no-decorate --format="  - %%s" -n 15 HEAD..%LATEST%
if /i not "%RENS_OFFICE_UPDATE%"=="yes" (
  choice /c Y1N2 /m "Update now? Y or 1 is yes, N or 2 is no"
  if errorlevel 3 (echo Keeping this version.& exit /b 0)
  if not errorlevel 1 (echo Keeping this version.& exit /b 0)
)
git -c advice.detachedHead=false checkout --quiet %LATEST% && (echo Updated to %LATEST%.& set "RENS_OFFICE_RESTART=1"& set "RENS_OFFICE_UPDATE=no"& exit /b 0)
echo Could not update ^(local changes?^). Starting the version that is here.
exit /b 0
