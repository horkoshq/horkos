#!/usr/bin/env bash
# Runs a command with a Secret Service on a Linux CI runner: gnome-keyring, started in the D-Bus
# session the caller runs this in, with its login keyring unlocked by a throwaway password that's
# made here and never kept. The real keychain tests in server/tests/secrets/test_keychain_real.py
# use it. CI runs it as:
#
#   dbus-run-session -- scripts/ci/with-unlocked-keyring.sh <command> [<argument>...]
#
# The keyring README's headless recipe: "dbus-run-session -- sh", then
# "echo 'somecredstorepass' | gnome-keyring-daemon --unlock". gnome-keyring-daemon(1): --unlock
# reads "a password from stdin, and use[s] it to unlock the login keyring or create it if the
# login keyring does not exist"; --components=secrets starts only the Secret Service. Sources,
# checked 13 Dec 2026: https://github.com/jaraco/keyring#using-keyring-on-headless-linux-systems
# and https://manpages.ubuntu.com/manpages/noble/man1/gnome-keyring-daemon.1.html
#
# It runs only on GitHub's Ubuntu runners, never on a contributor's machine, where it would
# unlock, or create, their own login keyring.
set -euo pipefail

if [[ $# -eq 0 ]]; then
  echo "usage: dbus-run-session -- $0 <command> [<argument>...]" >&2
  exit 2
fi
if [[ "${GITHUB_ACTIONS:-}" != "true" || -z "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then
  echo "error: this runs only in GitHub Actions, inside dbus-run-session." >&2
  exit 2
fi

password="$(openssl rand -hex 16)"
# The daemon prints the variables that point at it, such as GNOME_KEYRING_CONTROL.
eval "$(printf '%s' "$password" | gnome-keyring-daemon --unlock --components=secrets)"
unset password
export GNOME_KEYRING_CONTROL
"$@"
