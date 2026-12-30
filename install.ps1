# Installs Rens Office on Windows and starts it. Paste into PowerShell:
#
#   irm https://raw.githubusercontent.com/baddeka/rens-office/HEAD/install.ps1 | iex
#
# It gets what's missing (Git, uv, which brings its own Python, and Claude Code), puts the office in
# your user folder under rens-office, adds a Rens Office shortcut to the desktop and the Start menu,
# asks you to sign in to your Claude account once, and opens the office. Run it again any time: it
# only updates what is there.

$ErrorActionPreference = 'Continue'
$Repo = if ($env:RENS_OFFICE_REPO) { $env:RENS_OFFICE_REPO } else { 'https://github.com/baddeka/rens-office' }
$Dir = if ($env:RENS_OFFICE_DIR) { $env:RENS_OFFICE_DIR } else { Join-Path $HOME 'rens-office' }

function Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Have([string]$Name) { [bool](Get-Command $Name -ErrorAction SilentlyContinue) }
function Update-SessionPath {
  # Installers add to the saved PATH; this window only sees it once it is read again.
  $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
  $user = [Environment]::GetEnvironmentVariable('Path', 'User')
  $env:Path = (Join-Path $HOME '.local\bin') + ";$user;$machine"
}

function Install-RensOffice {
  Update-SessionPath

  if (-not (Have 'git')) {
    Step 'Installing Git (Claude Code needs it on Windows too)'
    if (Have 'winget') {
      winget install --id Git.Git --exact --source winget --accept-package-agreements --accept-source-agreements
      Update-SessionPath
    }
    if (-not (Have 'git')) {
      Write-Host 'Install Git from https://git-scm.com/download/win, then run this again.'
      return
    }
  }

  if (-not (Have 'uv')) {
    Step 'Installing uv, which brings its own Python'
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
    Update-SessionPath
  }

  if (-not (Have 'claude')) {
    Step 'Installing Claude Code'
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://claude.ai/install.ps1 | iex'
    Update-SessionPath
  }

  if (Test-Path (Join-Path $Dir '.git')) {
    Step "Rens Office is already in $Dir; it asks before installing a new release when it starts"
  } elseif (Test-Path $Dir) {
    Write-Host "$Dir already exists and is not Rens Office. Move it away, or set RENS_OFFICE_DIR, and run this again."
    return
  } else {
    Step "Downloading Rens Office into $Dir"
    git clone --quiet $Repo $Dir
    if ($LASTEXITCODE -ne 0) {
      Write-Host 'Could not download Rens Office. Check the internet connection and run this again.'
      return
    }
    # The newest release, not whatever is on main; with no release yet, main as it is.
    $latest = git -C $Dir tag --list 'v[0-9]*' --sort=-version:refname | Select-Object -First 1
    if ($latest) {
      git -C $Dir -c advice.detachedHead=false checkout --quiet $latest
      if ($LASTEXITCODE -eq 0) { Write-Host "Release $latest" }
    }
  }

  Step 'Adding Rens Office to the desktop and the Start menu'
  # WScript.Shell, the usual way, fails when a folder's name has letters outside this Windows' own encoding.
  $shell = New-Object -ComObject Shell.Application
  foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
    if (-not $folder) { continue }  # this computer has no such folder
    # An empty file in place of a shortcut from an older setup, which would pass its own arguments to the office.
    New-Item -ItemType File -Force -Path (Join-Path $folder 'Rens Office.lnk') | Out-Null
    $link = $shell.NameSpace($folder).ParseName('Rens Office.lnk').GetLink
    $link.Path = Join-Path $Dir 'Rens Office.bat'
    $link.WorkingDirectory = $Dir
    $link.Description = 'Rens Office'
    $link.Save()
  }

  Step 'Starting Rens Office'
  # The launcher sets up Python, asks you to sign in to Claude if nobody is, and opens the office.
  & (Join-Path $Dir 'Rens Office.bat')
}

Install-RensOffice
