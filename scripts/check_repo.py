"""Look through every file in the whole git history for things that must not become public."""

import subprocess
import sys

MAX_BYTES = 1_000_000
PRIVATE_PATH = b"/" + b"Users/"  # split, so this file does not find itself
FORBIDDEN = (".gpkg", ".env", ".docx", ".pdf", ".pem", ".key")


def git(*args: str, repo: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, input=data).stdout


def problems(repo: str = ".") -> list[str]:
    found = []
    # Names come from the log: rev-list gives only one name for files with equal content. -m also shows files added in a merge.
    paths = git("log", "--all", "-m", "--name-only", "--format=", "-z", repo=repo).decode().split("\0")
    for path in sorted({p.strip("\n") for p in paths}):
        name = path.rpartition("/")[2].lower()
        if name.endswith(FORBIDDEN) or name.startswith(".env"):
            found.append(f"{path}: this file type must not be public")
    names = dict(line.partition(" ")[::2] for line in git("rev-list", "--objects", "--all", repo=repo).decode().splitlines())
    everything, start = git("cat-file", "--batch", repo=repo, data="\n".join(names).encode() + b"\n"), 0
    for path in names.values():  # each object is one line "sha type size", its content and a line end
        head = everything.index(b"\n", start)
        kind, size = everything[start:head].split()[1:]
        content, start = everything[head + 1:head + 1 + int(size)], head + int(size) + 2
        if kind != b"blob":
            continue
        if len(content) > MAX_BYTES:
            found.append(f"{path}: {len(content) / 1e6:.1f} MB, limit is 1 MB")
        if PRIVATE_PATH in content:
            found.append(f"{path}: holds a path on a private computer")
    return found


if __name__ == "__main__":
    result = problems()
    print("\n".join(result) or "Nothing private or too large in the history.")
    sys.exit(bool(result))
