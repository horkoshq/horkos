#!/usr/bin/env bash
# Tests for check-commit-msg.sh. Feeds it sample messages and checks that each passes or fails.
# Run it with `just hooks-test`.
set -euo pipefail

checker="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check-commit-msg.sh"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

failures=0
count=0

# expect <pass|fail> <name>, with the commit message on stdin.
expect() {
  local want="$1" name="$2" got output line
  count=$((count + 1))
  cat >"${work_dir}/msg"
  if output="$("$checker" "${work_dir}/msg" 2>&1)"; then
    got=pass
  else
    got=fail
  fi
  if [[ "$got" == "$want" ]]; then
    echo "ok    ${name}"
  else
    failures=$((failures + 1))
    echo "FAIL  ${name}: wanted ${want}, got ${got}"
    while IFS= read -r line; do
      echo "      ${line}"
    done <<<"$output"
  fi
}

expect pass "signed off" <<'EOF'
feat(server): add the queue endpoint

Signed-off-by: Jane Doe <jane@example.com>
EOF

expect fail "not signed off" <<'EOF'
feat(server): add the queue endpoint

Adds the endpoint the web UI polls.
EOF

expect fail "sign-off only in a comment line" <<'EOF'
fix: keep the sort order

# Signed-off-by: Jane Doe <jane@example.com>
EOF

expect fail "sign-off only in the diff below the scissors line" <<'EOF'
fix: keep the sort order

# ------------------------ >8 ------------------------
# Do not modify or remove the line above.
+Signed-off-by: Jane Doe <jane@example.com>
EOF

expect fail "AI co-author" <<'EOF'
fix: keep the sort order

Signed-off-by: Jane Doe <jane@example.com>
Co-Authored-By: Claude <noreply@anthropic.com>
EOF

expect fail "AI co-author, lowercase trailer" <<'EOF'
fix: keep the sort order

Signed-off-by: Jane Doe <jane@example.com>
Co-authored-by: Cursor Agent <cursoragent@cursor.com>
EOF

expect fail "bot co-author" <<'EOF'
fix: keep the sort order

Signed-off-by: Jane Doe <jane@example.com>
Co-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>
EOF

expect pass "human co-author" <<'EOF'
fix: keep the sort order

Signed-off-by: Jane Doe <jane@example.com>
Co-authored-by: John Roe <12345+jroe@users.noreply.github.com>
EOF

expect fail "Generated with line" <<'EOF'
fix: keep the sort order

🤖 Generated with [a coding tool](https://example.com)

Signed-off-by: Jane Doe <jane@example.com>
EOF

expect pass "merge message" <<'EOF'
Merge branch 'fix/queue-board-sort-order' into main

# Please enter a commit message to explain why this merge is necessary.
EOF

expect pass "revert message" <<'EOF'
Revert "fix: keep the sort order"

This reverts commit 0123456789abcdef0123456789abcdef01234567.
EOF

expect fail "merge-like subject on a normal commit" <<'EOF'
Merge the two queue tables
EOF

echo
if [[ $failures -gt 0 ]]; then
  echo "${failures} of ${count} tests failed."
  exit 1
fi
echo "All ${count} tests passed."
