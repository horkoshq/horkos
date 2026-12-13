<!-- Written by `horkos sample manifest --situations` from the sample repo's story in server/src/horkos/sample/history.py. Don't edit it: run `just sample-manifest`. -->

| Situation | What it shows | Before | After |
| --- | --- | --- | --- |
| `clean` | The branch is reviewed and has not changed since. | `feature/clean` | `feature/clean` |
| `shifted` | Rebased onto a newer main with no conflict: same patches, new hashes. | `feature/clean` | `feature/clean-shifted` |
| `content-changed` | Rebased with a conflict resolved by hand: the patch content changed. | `feature/conflict` | `feature/conflict-resolved` |
| `amended` | Only the tip's message was amended: same tree, same parent. | `feature/reword` | `feature/reword-amended` |
| `sensitive-diff-changed` | Made again with only the change under migrations/, a sensitive path, different. | `feature/migration` | `feature/migration-changed` |
| `binaries` | Made again with only a binary file's bytes different. | `feature/binary` | `feature/binary-changed` |
| `signed` | Two commits signed with the sample's SSH test key. | none | `feature/signed` |
| `first-build` | A branch with no earlier review: nothing to compare against. | none | `feature/first` |
