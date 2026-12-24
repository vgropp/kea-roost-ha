#!/bin/sh
# Prints the notes of the next release from the commit subjects since the last one.
# The first argument is the next version, for the link to all changes. Updates of
# dependencies are left out: only the tests have any.
set -eu

last=$(git tag --list 'v[0-9]*.[0-9]*.[0-9]*' --sort=-v:refname | head -n 1)
subjects=$(git log "${last:+$last..}HEAD" --no-merges --format='%s (%h)' | grep -vE '^[a-z]+\(deps\)!?:' || true)

section() {
  lines=$(printf '%s\n' "$subjects" | sed -nE "s/^$2:[[:space:]]*/- /p")
  if [ -n "$lines" ]; then
    printf '## %s\n\n%s\n\n' "$1" "$lines"
  fi
}

section 'Breaking changes' '[a-z]+(\([^)]*\))?!'
section 'Features' 'feat(\([^)]*\))?'
section 'Fixes' 'fix(\([^)]*\))?'
section 'Documentation' 'docs?(\([^)]*\))?'

if [ -n "$last" ]; then
  printf '**Full changelog:** https://github.com/%s/compare/%s...%s\n' "$GH_REPO" "$last" "$1"
fi
