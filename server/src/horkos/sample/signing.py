"""SSH signing with the published test key, and the allowed signers file that trusts it.

The sample repo's signed commits must have the same SHA everywhere, and a signature is part of
the commit it signs. That holds because:

- The key ships with the code: data/test_signing_key, an Ed25519 key pair made once and published
  on purpose. It is never to be trusted: see data/README.md.
- An Ed25519 signature is deterministic: RFC 8032, sections 5.1.6 and 8.2. The SSHSIG blob
  ssh-keygen wraps it in holds a magic string, a version, the public key, the namespace, a
  reserved field, the hash algorithm and the signature: no timestamp and no nonce. Signing the
  same commit twice gives the same bytes. Sources, checked 12 Dec 2026:
  https://www.rfc-editor.org/rfc/rfc8032 and
  https://github.com/openssh/openssh-portable/blob/master/PROTOCOL.sshsig
- git strips a CR before each LF of the signature it reads back, so an ssh-keygen that writes
  CRLF on Windows gives the same commit: strip_cr_before_lf in sign_buffer_ssh,
  https://github.com/git/git/blob/master/gpg-interface.c

git signs with `<gpg.ssh.program> -Y sign -n git -f <user.signingKey> <buffer>`, so the runner
names both: the ssh-keygen found here, and a copy of the key that only its owner can read, as
ssh-keygen demands. Source: git-config(1), gpg.ssh.program, user.signingKey and
gpg.ssh.allowedSignersFile, https://git-scm.com/docs/git-config
"""

import os
import shutil
from importlib.resources import files
from pathlib import Path

from horkos.sample.errors import SampleError
from horkos.sample.people import SAM

KEY_NAME = "test_signing_key"
_DATA = files("horkos.sample") / "data"

PUBLIC_KEY = (_DATA / f"{KEY_NAME}.pub").read_text(encoding="utf-8").strip()
"""The test key's public half, with its comment: horkos sample repo test key, do not trust."""

PRINCIPAL = SAM.email
"""Who the allowed signers file says the key belongs to: Sam signs the signed commits."""

ALLOWED_SIGNERS = ".git/allowed_signers"
"""Where the trust lives, relative to the work tree: inside the sample repo's own .git, never in
its tree and never in any config outside it. git runs verify-commit from the top of the work
tree, so the relative path holds from any folder in the repo."""

INSTALL_SSH_KEYGEN = (
    "Linux: install the OpenSSH client, such as: sudo apt install openssh-client",
    "macOS: ssh-keygen comes with macOS, in /usr/bin; check that /usr/bin is on PATH",
    "Windows: ssh-keygen comes with Git for Windows (winget install --id Git.Git), "
    "in its usr\\bin folder",
)


def find_ssh_keygen(git_program: str) -> str:
    """The ssh-keygen git itself would run, as a full path. Raises SampleError.

    Git for Windows ships its own in usr\\bin and puts it first on PATH for the commands it
    starts; the Windows OpenSSH client in System32 may come first on the caller's PATH, and it
    refuses a key file whose access list it doesn't like. So the one next to git wins, then
    PATH. Elsewhere there is no bundled one, and PATH decides.
    """
    git_root = Path(git_program).resolve().parent.parent
    bundled = os.pathsep.join(str(git_root / sub / "usr" / "bin") for sub in (".", ".."))
    found = shutil.which("ssh-keygen", path=bundled) or shutil.which("ssh-keygen")
    if found is None:
        raise SampleError(
            "ssh-keygen is not installed, or not on PATH: the sample repo signs two commits "
            "with it",
            INSTALL_SSH_KEYGEN,
        )
    return os.path.abspath(found)


def install_key(folder: Path) -> Path:
    """Copy the test key's private half into `folder`, readable by its owner only, and return
    its path. ssh-keygen refuses a private key that others can read; the copy in the package is
    world readable, as installed files are."""
    key = folder / KEY_NAME
    private = (_DATA / KEY_NAME).read_bytes().replace(b"\r\n", b"\n")
    descriptor = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(private)
    return key


def signing_config(key: Path, ssh_keygen: str) -> dict[str, str]:
    """The config that makes `git commit -S` sign with `key` through `ssh-keygen`, and makes
    `git verify-commit` check with the same program."""
    return {"gpg.format": "ssh", "user.signingKey": str(key), "gpg.ssh.program": ssh_keygen}


def allowed_signers() -> str:
    """The allowed signers file of a sample repo: Sam, for git signatures, with the test key."""
    return f'{PRINCIPAL} namespaces="git" {PUBLIC_KEY}\n'
