# Rens Office on macOS and Linux: moves this copy to the newest release, after asking.
# Sourced by rens-office.sh, which calls rens_update with its own arguments.
#
# Only tagged releases (v1.2.3) are offered, never whatever happens to be on main, and nothing
# changes without a yes: what changed is shown first. RENS_OFFICE_UPDATE=yes updates without
# asking, RENS_OFFICE_UPDATE=no never checks. A copy that already has the newest release, or is
# ahead of it, stays as it is.

rens_update() {
  [ "${RENS_OFFICE_UPDATE:-ask}" = no ] && return 0
  if ! command -v git >/dev/null 2>&1; then
    echo "Git was not found, so the office starts as it is, without updating."
    return 0
  fi
  echo "Checking for a new release..."
  if ! git fetch --quiet --tags origin 2>/dev/null; then
    echo "Could not check for updates (no internet?). Starting the version that is here."
    return 0
  fi
  latest=$(git tag --list 'v[0-9]*' --sort=-version:refname | head -n 1)
  if [ -z "$latest" ]; then
    echo "No release yet, so this version stays."
    return 0
  fi
  if git merge-base --is-ancestor "$latest" HEAD 2>/dev/null; then
    return 0  # this copy already has it
  fi

  echo
  echo "Rens Office $latest is out. What changed:"
  git log --no-decorate --format='  - %s' "HEAD..$latest" | head -n 15
  case "${RENS_OFFICE_UPDATE:-ask}" in
    yes) answer=y ;;
    *)
      if [ ! -t 0 ]; then
        echo "Not updating without a yes: start the office in a terminal, or set RENS_OFFICE_UPDATE=yes."
        return 0
      fi
      printf 'Update now? [Y/n] '
      read -r answer || answer=n
      ;;
  esac
  # Enter is a yes; whatever is not clearly one, in any language, changes nothing.
  case "$answer" in
    "" | [yY]* | 1 | д | Д | да | Да | ДА) ;;
    *) echo "Keeping this version."; return 0 ;;
  esac

  if git -c advice.detachedHead=false checkout --quiet "$latest"; then
    echo "Updated to $latest."
    # The launcher on disk is the new one now; start it afresh rather than read on in the old one.
    RENS_OFFICE_UPDATE=no exec sh ./rens-office.sh "$@"
  fi
  echo "Could not update (local changes?). Starting the version that is here."
}
