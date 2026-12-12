"""A stand-in generator for the `horkos check generated` tests. It needs no shell, so the tests
run the same on Linux, macOS and Windows.

    python gen_tool.py write PATH LINE...    write each LINE to PATH, ending in a newline
    python gen_tool.py append PATH LINE...   add each LINE to PATH
    python gen_tool.py delete PATH           delete PATH
    python gen_tool.py exists PATH           exit 0 if PATH is a file, 1 if not
    python gen_tool.py fail CODE WORD...     print the words, then exit with CODE
    python gen_tool.py count N               print 1 to N, one per line, then exit with 1
    python gen_tool.py tree BEAT_FILE        start a child that keeps adding to BEAT_FILE, wait
"""

import subprocess
import sys
import time
from pathlib import Path


def lines(words: list[str]) -> bytes:
    return "".join(f"{word}\n" for word in words).encode()


def beat(path: Path) -> None:
    while True:
        with path.open("ab") as handle:
            handle.write(b".")
        time.sleep(0.05)


def main(action: str, args: list[str]) -> int:
    if action == "write":
        Path(args[0]).write_bytes(lines(args[1:]))
    elif action == "append":
        with Path(args[0]).open("ab") as handle:
            handle.write(lines(args[1:]))
    elif action == "delete":
        Path(args[0]).unlink()
    elif action == "exists":
        return 0 if Path(args[0]).is_file() else 1
    elif action == "fail":
        print(" ".join(args[1:]), flush=True)
        return int(args[0])
    elif action == "count":
        for number in range(1, int(args[0]) + 1):
            print(number)
        return 1
    elif action == "tree":
        # The grandchild is what a timeout must stop too: it is not the process horkos started.
        subprocess.Popen([sys.executable, __file__, "beat", args[0]])  # noqa: S603
        time.sleep(60)
    elif action == "beat":
        beat(Path(args[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
