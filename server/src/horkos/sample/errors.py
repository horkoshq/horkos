"""SampleError: why the sample repo could not be built, what to do about it, and the exit code.

Every failure the sample package knows about is one of these, so `horkos sample create` prints an
`error:` line and its `fix:` lines instead of a traceback: git missing or too old, ssh-keygen
missing, a folder that is not empty, or a git command that failed.
"""

from horkos.output import ExitCode


class SampleError(Exception):
    """The sample repo could not be built or changed. `fix` holds one line per thing to try."""

    code = "sample.failed"

    def __init__(
        self, what: str, fix: tuple[str, ...] = (), exit_code: ExitCode = ExitCode.FAILED
    ) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix
        self.exit_code = exit_code
