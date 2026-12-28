import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "check_repo.py"
spec = importlib.util.spec_from_file_location("check_repo", SCRIPT)
check_repo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_repo)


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
def test_45_private_or_large_files_are_found_even_after_removal(tmp_path, name, content, bad):
    def git(*args):
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True, capture_output=True)

    git("init")
    (tmp_path / name).write_bytes(content)
    git("add", "-A")
    git("commit", "-m", "add")
    git("rm", name)
    git("commit", "-m", "remove")
    assert bool(check_repo.problems(str(tmp_path))) == bad
