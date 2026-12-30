from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    repo = tmp_path / 'checkout $HOME `false` "quoted" \\path'
    repo.mkdir()
    git = shutil.which("git")
    assert git is not None
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        [git, "init", "-q", str(repo)],
        check=True,
    )
    tools = repo / "tools"
    tools.mkdir()
    source = Path(__file__).resolve().parents[2] / "tools/env.sh"
    shutil.copyfile(source, tools / "env.sh")
    binaries = repo / "bin"
    binaries.mkdir()
    for name in ("uv", "vale", "npm"):
        (binaries / name).symlink_to("/bin/true")
    activation = repo / ".venv/bin/activate"
    activation.parent.mkdir(parents=True)
    activation.write_text("export TEMPLATE_ACTIVATED=yes\n")
    return repo


def test_env_setup_activates_checkout_with_shell_metacharacters(repo: Path) -> None:
    environment = {**os.environ, "PATH": f"{repo / 'bin'}:{os.environ['PATH']}"}

    result = subprocess.run(
        [
            "/bin/sh",
            "-c",
            (
                "/bin/sh tools/env.sh >/dev/null && "
                '. ./.env && printf "%s" "$TEMPLATE_ACTIVATED"'
            ),
        ],
        cwd=repo,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout == "yes"
