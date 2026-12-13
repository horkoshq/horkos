This key pair is a published test key: never trust it, never use it for anything real.

`test_signing_key` and `test_signing_key.pub` are an Ed25519 SSH key pair made once, on purpose,
for the sample repo that `horkos sample create` builds. Its comment says so: "horkos sample repo
test key, do not trust". The private half is published in this repository and in every horkos
package, so anyone can sign anything with it, and a signature made with it proves nothing.

What it is for: the sample repo's signed commits. They must have the same SHA on every machine,
so they must be signed with the same key everywhere, and that key has to ship with the code.
Ed25519 signatures carry no timestamp or randomness, so the same commit signed twice has the same
signature.

Where it is trusted: only inside a sample repo. The builder writes the public key into that
repo's own `.git/allowed_signers`, so `git verify-commit` passes there and nowhere else. A test
fails if the public key appears in any other allowed signers file in this repository. Never add
it to your own `gpg.ssh.allowedSignersFile`.

gitleaks and the `detect-private-key` hook are told to skip `test_signing_key`, by path only, in
`.gitleaks.toml` and `.pre-commit-config.yaml`.
