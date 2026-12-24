#!/bin/sh
# Creates or renews the draft release for the version in manifest.json.
# Needs GH_TOKEN, GH_REPO and SHA, the tested commit that is checked out.
set -eu

version=$(jq -r .version custom_components/kea_roost/manifest.json)
if ! printf '%s' "$version" | tr '\n' ' ' | grep -Eqx '[0-9]+\.[0-9]+\.[0-9]+'; then
  echo "::error::The version in manifest.json is not of the form 1.2.3"
  exit 1
fi
tag="v$version"
if git rev-parse -q --verify "refs/tags/$tag" > /dev/null; then
  echo "::notice::$tag is released. Raise the version in manifest.json for the next release."
  exit 0
fi

notes=$(mktemp)
"$(dirname "$0")/release-notes.sh" "$tag" > "$notes"

# a newer commit on main renews the draft itself
if [ "$(gh api "repos/$GH_REPO/commits/main" --jq .sha)" != "$SHA" ]; then
  echo "::notice::main has moved on, its newest commit renews the draft."
  exit 0
fi

# The draft is updated in place, so that a failure cannot lose it. A draft has no tag
# yet and is only found by its id.
drafts=$(gh api "repos/$GH_REPO/releases?per_page=100" --jq '.[] | select(.draft) | .id')
first=$(printf '%s\n' "$drafts" | head -n 1)
if [ -z "$first" ]; then
  gh release create "$tag" --draft --target "$SHA" --title "$tag" --notes-file "$notes"
  exit 0
fi
gh api --method PATCH "repos/$GH_REPO/releases/$first" -f tag_name="$tag" \
  -f target_commitish="$SHA" -f name="$tag" -F body=@"$notes" --silent
for id in $(printf '%s\n' "$drafts" | tail -n +2); do
  gh api --method DELETE "repos/$GH_REPO/releases/$id" --silent
done
