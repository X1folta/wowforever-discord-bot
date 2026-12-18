"""scripts/ci_deploy.sh gegen echte Git-Repos in tmp_path, deploy.sh ist eine Attrappe (ADR-038)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "ci_deploy.sh"
BASH, GIT = shutil.which("bash"), shutil.which("git")


def _gnu_bash() -> bool:
    # Unter Windows kann bash auf WSL zeigen, das sieht die Windows-Pfade nicht.
    if not BASH or not GIT:
        return False
    return "GNU bash" in subprocess.run([BASH, "--version"], capture_output=True, text=True).stdout


pytestmark = pytest.mark.skipif(not _gnu_bash(), reason="braucht GNU bash und git")

STUB = '#!/usr/bin/env bash\necho deployed >> "$(dirname "$0")/../deployed.log"\n'


def git(cwd: Path, *args: str) -> str:
    command = [GIT, "-c", "user.name=CI", "-c", "user.email=ci@example.invalid", "-c", "core.autocrlf=false", *args]
    return subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repos(tmp_path):
    """origin mit zwei Commits, server als Klon auf dem ersten. Liefert (server, erster, zweiter)."""
    origin, server = tmp_path / "origin", tmp_path / "server"
    (origin / "scripts").mkdir(parents=True)
    git(origin, "init", "-q", "-b", "main")
    (origin / "scripts" / "ci_deploy.sh").write_bytes(SCRIPT.read_bytes())
    (origin / "scripts" / "deploy.sh").write_text(STUB, encoding="utf-8", newline="\n")
    git(origin, "add", ".")
    git(origin, "commit", "-q", "-m", "erster")
    first = git(origin, "rev-parse", "HEAD")
    git(tmp_path, "clone", "-q", str(origin), str(server))
    git(server, "config", "core.autocrlf", "false")
    (origin / "neu.txt").write_text("neu\n", encoding="utf-8")
    git(origin, "add", ".")
    git(origin, "commit", "-q", "-m", "zweiter")
    return server, first, git(origin, "rev-parse", "HEAD")


def deploy(server: Path, *args: str, original: str | None = None) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if key != "SSH_ORIGINAL_COMMAND"}
    if original is not None:
        env["SSH_ORIGINAL_COMMAND"] = original
    return subprocess.run([BASH, "scripts/ci_deploy.sh", *args], cwd=server, env=env, capture_output=True, text=True)


def deployed(server: Path) -> bool:
    return (server / "deployed.log").exists()


def test_the_released_commit_is_pulled_and_deployed(repos):
    server, _, second = repos
    result = deploy(server, second)
    assert result.returncode == 0, result.stderr
    assert git(server, "rev-parse", "HEAD") == second and deployed(server)


def test_the_sha_also_comes_from_the_forced_ssh_command(repos):
    server, _, second = repos
    assert deploy(server, original=second).returncode == 0 and deployed(server)


@pytest.mark.parametrize("value", ["", "abc", "A" * 40, "0" * 39, "0" * 41, "0" * 40 + " ; touch boese", "main"])
def test_anything_but_forty_hex_characters_is_refused_before_pulling(repos, value):
    server, first, _ = repos
    for result in (deploy(server, value) if value else deploy(server), deploy(server, original=value)):
        assert result.returncode == 2 and "40 Hex-Zeichen" in result.stderr
    assert git(server, "rev-parse", "HEAD") == first and not deployed(server)
    assert not (server / "boese").exists()


def test_no_deploy_when_head_is_not_the_released_commit(repos):
    # Etwa wenn nach der Freigabe noch jemand gepusht hat.
    server, first, second = repos
    result = deploy(server, first)
    assert result.returncode == 3 and second in result.stderr and not deployed(server)
