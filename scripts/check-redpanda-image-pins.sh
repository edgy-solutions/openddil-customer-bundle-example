#!/usr/bin/env bash
# Fails when a tracked Compose file names a Redpanda image without a fixed
# version.
#
# Rules, for every `image:` line that names redpandadata/redpanda,
# redpandadata/connect or redpandadata/console (any registry):
#   - a digest (@sha256:...) passes;
#   - otherwise the tag must be a full version, X.Y.Z or vX.Y.Z: no tag,
#     `latest`, a short tag such as `v26.1`, and a tag built from a
#     variable all fail;
#   - the broker (redpandadata/redpanda) must be below 26.3. No Redpanda
#     component goes to 26.3 or later (the licence order of 17 December
#     2026). Connect and Console number their own releases; for them the
#     check only holds the tag fixed, so a bump is a reviewed change.
#
# Usage: scripts/check-redpanda-image-pins.sh [file ...]
# With no files it checks every tracked docker-compose*.yml / compose*.yml
# (every such file under the current directory when git is not there).
set -euo pipefail

compose_re='(^|/)(docker-)?compose[^/]*\.ya?ml$'
if [ "$#" -gt 0 ]; then
  files=("$@")
elif command -v git >/dev/null 2>&1 && git rev-parse --show-toplevel >/dev/null 2>&1; then
  cd "$(git rev-parse --show-toplevel)"
  mapfile -t files < <(git ls-files | grep -E "$compose_re" || true)
else
  # No git (a slim CI image): run from the repo root and walk the tree.
  mapfile -t files < <(find . \( -name .git -o -name node_modules \) -prune -o -type f -print \
    | sed 's#^\./##' | grep -E "$compose_re" || true)
fi

bad=0
checked=0
for f in "${files[@]}"; do
  [ -f "$f" ] || continue
  while IFS= read -r hit; do
    n=${hit%%:*}
    ref=${hit#*:}
    ref=${ref#*image:}
    ref=${ref%%#*}
    ref=$(printf '%s' "$ref" | tr -d " \t\"'")
    checked=$((checked + 1))
    why=""
    case "$ref" in
      *@sha256:*) ;;
      *'$'*) why="tag set from a variable" ;;
      *)
        last=${ref##*/}
        if [ "${last#*:}" = "$last" ]; then
          why="no tag"
        else
          tag=${last##*:}
          if [ "$tag" = "latest" ]; then
            why="tag latest"
          elif ! printf '%s' "$tag" | grep -Eq '^v?[0-9]+\.[0-9]+\.[0-9]+$'; then
            why="tag $tag is not a full version"
          elif [ "${last%%:*}" = "redpanda" ]; then
            v=${tag#v}
            major=${v%%.*}
            rest=${v#*.}
            minor=${rest%%.*}
            if [ "$major" -gt 26 ] || { [ "$major" -eq 26 ] && [ "$minor" -ge 3 ]; }; then
              why="broker $tag is 26.3 or later"
            fi
          fi
        fi
        ;;
    esac
    if [ -n "$why" ]; then
      echo "$f:$n: $ref: $why" >&2
      bad=$((bad + 1))
    fi
  done < <(grep -nE '^[[:space:]]*(-[[:space:]]*)?image:.*redpanda-?data/(redpanda|connect|console)' "$f" || true)
done

if [ "$bad" -gt 0 ]; then
  echo "FAIL: $bad of $checked Redpanda image references are not pinned (see above)" >&2
  exit 1
fi
echo "OK: $checked Redpanda image references pinned in ${#files[@]} Compose files"
