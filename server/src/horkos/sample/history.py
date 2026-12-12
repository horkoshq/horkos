"""The story of Acme Platform: the sample repo's whole history, told in order.

Read `tell_story` top to bottom: each step is one thing that happened to the project, and the
comment above it says why the protocol needs it. Main grows for a while and is tagged. Feature
branches start from an older main, then main moves on, and each branch is rebased, amended or
rewritten in the one way its situation needs.

A situation compares two refs: `before`, the ref a review was given on, and `after`, the ref as
it stands later. Both stay in the repo, so each rewrite is made on a new branch named after the
old one plus what happened to it: feature/clean, then feature/clean-shifted. The names follow
the protocol's situations: first build, clean, shifted, content changed, amended, a changed
sensitive diff, binaries and signed.

To add a situation, add a step here with its why comment and a `situation(...)` line, run
`just sample-manifest`, and review every hash that moves in the golden file's diff.
"""

from horkos.sample.builder import SampleRepo
from horkos.sample.content import EXECUTABLE, LOGO, initial_files, logo_png
from horkos.sample.manifest import Situation
from horkos.sample.people import DANA, SAM

HEALTH = 'return {"status": "ok"}'
WITH_VERSION = 'return {"status": "ok", "version": "0.2.0"}'
WITH_REGION = 'return {"status": "ok", "region": "eu-west-1"}'
WITH_BOTH = 'return {"status": "ok", "version": "0.2.0", "region": "eu-west-1"}'

EMAIL_COLUMN = "ALTER TABLE accounts ADD COLUMN email TEXT;\n"
EMAIL_COLUMN_REQUIRED = "ALTER TABLE accounts ADD COLUMN email TEXT NOT NULL DEFAULT '';\n"

LIMITS = '"""Request limits: how many requests a key may make."""\n\nPER_MINUTE = 100\n'
LIMITS_DOC = "# Request limits\n\nEach API key may make 100 requests a minute.\n"

ACME_GREEN = (0x2E, 0x9E, 0x5B)
ACME_TEAL = (0x1E, 0x8C, 0x93)


def tell_story(repo: SampleRepo) -> tuple[Situation, ...]:
    """Build Acme Platform's history in `repo`, a new repository, and return its situations."""
    situations: list[Situation] = []

    def situation(name: str, description: str, before: str | None, after: str) -> None:
        before_ref = None if before is None else f"refs/heads/{before}"
        situations.append(Situation(name, description, before_ref, f"refs/heads/{after}"))

    # 1. Main: the initial project, a few ordinary commits, and the v0.1.0 release tag. The
    #    feature branches start from here, an older main, so main can move on under them.
    for path, content in initial_files().items():
        repo.write(path, content, executable=path in EXECUTABLE)
    repo.commit(DANA, "Start Acme Platform: the API, its Terraform and the first migration")
    repo.edit("api/routes.py", '    return {"fields"', '    return {"count": len(FIELDS), "fields"')
    repo.commit(SAM, "Count the account fields in /accounts/fields")
    repo.delete("docs/notes.md")
    repo.edit(
        "docs/architecture.md",
        "environment.\n",
        "environment.\n\nDeploys run `scripts/deploy.sh` with the environment's name.\n",
    )
    repo.commit(DANA, "Move the deploy notes into the architecture page")
    repo.tag("v0.1.0", "Acme Platform 0.1.0", by=DANA)

    # 2. feature/clean: two commits on the older main, touching files main never touches. The
    #    "clean" case: the branch is reviewed, and nothing has changed since.
    repo.branch("feature/clean", "v0.1.0")
    repo.write("api/limits.py", LIMITS)
    repo.commit(SAM, "Add request limits")
    repo.write("docs/limits.md", LIMITS_DOC)
    repo.commit(SAM, "Document the request limits")
    situation(
        "clean",
        "The branch is reviewed and has not changed since.",
        "feature/clean",
        "feature/clean",
    )

    # 3. feature/conflict: one commit on the older main that edits the same line main will.
    repo.branch("feature/conflict", "v0.1.0")
    repo.edit("api/routes.py", HEALTH, WITH_REGION)
    repo.commit(DANA, "Report the region in /health")

    # Main moves on: the /health line feature/conflict also edits, and the Terraform.
    repo.switch("main")
    repo.edit("api/routes.py", HEALTH, WITH_VERSION)
    repo.commit(SAM, "Report the version in /health")
    repo.edit(
        "infra/terraform/network/main.tf",
        '"hashicorp/aws"\n',
        '"hashicorp/aws"\n      version = "~> 6.0"\n',
    )
    repo.commit(DANA, "Pin the AWS provider in the network root")

    # 4. feature/clean-shifted: feature/clean rebased onto the newer main with no conflict. Same
    #    patches, new parents, new committer date, so new hashes: the "shifted" case.
    repo.branch("feature/clean-shifted", "feature/clean")
    repo.rebase_onto("main", by=SAM)
    situation(
        "shifted",
        "Rebased onto a newer main with no conflict: same patches, new hashes.",
        "feature/clean",
        "feature/clean-shifted",
    )

    # 5. feature/conflict-resolved: feature/conflict rebased onto the newer main, where /health
    #    conflicts; the resolution keeps both fields, so the patch itself changes: the "content
    #    changed" case.
    repo.branch("feature/conflict-resolved", "feature/conflict")
    resolved = repo.file_at("main", "api/routes.py").replace(WITH_VERSION, WITH_BOTH)
    repo.rebase_onto("main", by=DANA, resolve={"api/routes.py": resolved})
    situation(
        "content-changed",
        "Rebased with a conflict resolved by hand: the patch content changed.",
        "feature/conflict",
        "feature/conflict-resolved",
    )

    # 6. feature/reword, then feature/reword-amended: the same commit with only its message
    #    amended. Same tree, same parent, same author: the "amended" case.
    repo.branch("feature/reword", "main")
    repo.edit(
        "infra/terraform/service/main.tf",
        "  type = string\n",
        '  type        = string\n  description = "staging or production"\n',
    )
    repo.commit(SAM, "tf tweak")
    repo.branch("feature/reword-amended", "feature/reword")
    repo.amend_message("Describe the environment variable of the service root", by=SAM)
    situation(
        "amended",
        "Only the tip's message was amended: same tree, same parent.",
        "feature/reword",
        "feature/reword-amended",
    )

    # 7. feature/migration, then feature/migration-changed: the same change to accounts, made
    #    again with only the file under migrations/ different. The "changed sensitive diff" case:
    #    migrations/ is a sensitive path, and what changed is the diff under it, and only that.
    for branch, sql in (
        ("feature/migration", EMAIL_COLUMN),
        ("feature/migration-changed", EMAIL_COLUMN_REQUIRED),
    ):
        repo.branch(branch, "main")
        repo.edit("api/accounts.py", '"name", ', '"name", "email", ')
        repo.write("migrations/0002_add_account_email.sql", sql)
        repo.commit(DANA, "Add an email to accounts")
    situation(
        "sensitive-diff-changed",
        "Made again with only the change under migrations/, a sensitive path, different.",
        "feature/migration",
        "feature/migration-changed",
    )

    # 8. feature/binary, then feature/binary-changed: the same logo commit made again with other
    #    pixels. A text diff shows both as "Binary files differ": the "binaries" case.
    for branch, colour in (("feature/binary", ACME_GREEN), ("feature/binary-changed", ACME_TEAL)):
        repo.branch(branch, "main")
        repo.write(LOGO, logo_png(colour))
        repo.commit(SAM, "Refresh the logo")
    situation(
        "binaries",
        "Made again with only a binary file's bytes different.",
        "feature/binary",
        "feature/binary-changed",
    )

    # 9. feature/signed: two commits signed with the published test key, which only this repo
    #    trusts. The "signed" case: the signature is part of each commit's hash.
    repo.branch("feature/signed", "main")
    repo.write("api/limits.py", LIMITS.replace("100", "120"))
    repo.commit(SAM, "Raise the request limit to 120", signed=True)
    repo.write("docs/limits.md", LIMITS_DOC.replace("100", "120"))
    repo.commit(SAM, "Document the new request limit", signed=True)
    situation(
        "signed", "Two commits signed with the sample's SSH test key.", None, "feature/signed"
    )

    # 10. feature/first: a branch never reviewed before, so there is nothing earlier to compare
    #     against: the "first build" case.
    repo.branch("feature/first", "main")
    repo.write("infra/terraform/service/staging.tfvars", 'environment = "staging"\n')
    repo.commit(DANA, "Add the staging environment's variables")
    situation(
        "first-build",
        "A branch with no earlier review: nothing to compare against.",
        None,
        "feature/first",
    )

    repo.switch("main")
    return tuple(situations)
