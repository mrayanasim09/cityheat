import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "check_repo.py"
spec = importlib.util.spec_from_file_location("check_repo", SCRIPT)
check_repo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_repo)


@pytest.fixture
def git(tmp_path):
    def run(*args):
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)
    run("init", "-b", "main")
    return run


@pytest.mark.parametrize("name, content, bad", [
    ("ok.txt", b"fine", False),
    ("border.gpkg", b"x", True),
    ("BORDER.GPKG", b"x", True),
    (".env.local", b"x", True),
    ("server.pem", b"x", True),
    ("server.key", b"x", True),
    ("report.pdf", b"x", True),
    ("notes.md", b"see " + check_repo.PRIVATE_PATH + b"someone/file", True),
    ("big.bin", bytes(1_000_001), True),
])
def test_45_private_or_large_files_are_found_even_after_removal(git, tmp_path, name, content, bad):
    (tmp_path / name).write_bytes(content)
    git("add", "-A")
    git("commit", "-m", "add")
    git("rm", name)
    git("commit", "-m", "remove")
    assert bool(check_repo.problems(str(tmp_path))) == bad


@pytest.mark.parametrize("way", ["copy", "rename", "merge"])
def test_45_private_name_is_found_when_the_content_is_not_new(git, tmp_path, way):
    """Git stores equal content once, so the name must be looked up on its own."""
    (tmp_path / ("sérver.KEY" if way == "rename" else "a.txt")).write_bytes(b"same")
    git("add", "-A")
    git("commit", "-m", "first")
    if way == "merge":
        git("checkout", "-b", "side")
        git("commit", "--allow-empty", "-m", "side")
        git("checkout", "main")
        git("merge", "--no-ff", "--no-commit", "side")
    if way == "rename":
        git("mv", "sérver.KEY", "a.txt")
    else:
        (tmp_path / "sérver.KEY").write_bytes(b"same")
        git("add", "-A")
    git("commit", "-m", "second")
    assert check_repo.problems(str(tmp_path)) == ["sérver.KEY: this file type must not be public"]
