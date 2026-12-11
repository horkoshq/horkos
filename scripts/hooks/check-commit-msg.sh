#!/usr/bin/env bash
# commit-msg hook. Checks the message git is about to commit:
#   - It must have a Signed-off-by trailer, as "Sign your commits (DCO)" in CONTRIBUTING.md asks.
#     The DCO check on pull requests also checks that the sign-off matches the commit author.
#   - It must carry no tool attribution, as "AI-assisted contributions" in CONTRIBUTING.md asks.
# Merge and revert messages that git writes itself need no sign-off.
#
# Usage: check-commit-msg.sh <file that holds the commit message>
set -euo pipefail

# Lines that count as tool attribution. Each is an extended regular expression, matched against
# every line of the message, ignoring case.
readonly ATTRIBUTION_PATTERNS=(
  '^[[:space:]]*co-authored-by[[:space:]]*:.*noreply@anthropic\.com'
  '^[[:space:]]*co-authored-by[[:space:]]*:.*cursoragent@cursor\.com'
  '^[[:space:]]*co-authored-by[[:space:]]*:.*[+<]copilot@users\.noreply\.github\.com'
  '^[[:space:]]*co-authored-by[[:space:]]*:.*\[bot\]@users\.noreply\.github\.com'
  '^[^[:alnum:]]*generated with '
)

msg_file="${1:?usage: check-commit-msg.sh <commit message file>}"

# Drop everything from the scissors line that `git commit -v` adds, then the comment lines, as
# git does before it records the message.
message="$(
  sed -E '/^[^[:space:]]+ -+ >8 -+$/,$d' "$msg_file" | git stripspace --strip-comments
)"

# Git refuses an empty message itself.
if [[ -z "$message" ]]; then
  exit 0
fi

subject="${message%%$'\n'*}"
errors=0

is_written_by_git() {
  if git rev-parse -q --verify MERGE_HEAD >/dev/null 2>&1; then
    return 0
  fi
  if [[ "$subject" =~ ^Merge\ (branch|branches|remote-tracking\ branch|tag|commit)\  ]]; then
    return 0
  fi
  [[ "$subject" =~ ^Revert\ \".*\"$ ]] \
    && grep -Eq '^This reverts commit [0-9a-f]{7,}' <<<"$message"
}

shopt -s nocasematch

if ! is_written_by_git; then
  signed_off=no
  while IFS= read -r trailer; do
    if [[ "$trailer" =~ ^signed-off-by:\ .+ ]]; then
      signed_off=yes
    fi
  done < <(git interpret-trailers --parse <<<"$message")

  if [[ "$signed_off" == no ]]; then
    errors=$((errors + 1))
    cat >&2 <<EOF
commit-msg: the message has no Signed-off-by trailer.
  Every commit must be signed off under the Developer Certificate of Origin.
  Commit again with \`git commit -s\`, which adds the trailer for you. To reuse the message
  you wrote, run \`git commit -s -e -F ${msg_file}\`.
  If you were amending a commit, run \`git commit --amend -s\`.
  See "Sign your commits (DCO)" in CONTRIBUTING.md.
EOF
  fi
fi

attribution=()
while IFS= read -r line; do
  for pattern in "${ATTRIBUTION_PATTERNS[@]}"; do
    if [[ "$line" =~ $pattern ]]; then
      attribution+=("$line")
      break
    fi
  done
done <<<"$message"

if [[ ${#attribution[@]} -gt 0 ]]; then
  errors=$((errors + 1))
  echo "commit-msg: the message carries tool attribution. Remove these lines:" >&2
  for line in "${attribution[@]}"; do
    echo "  ${line}" >&2
  done
  cat >&2 <<EOF
  Commit messages name no tools and carry no co-author trailers for tools.
  Commit again with the lines removed, or run \`git commit --amend\` to edit the last message.
  See "AI-assisted contributions" in CONTRIBUTING.md.
EOF
fi

if [[ $errors -gt 0 ]]; then
  exit 1
fi
