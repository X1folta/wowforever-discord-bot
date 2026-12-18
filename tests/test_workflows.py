"""Regeln für die GitHub-Workflows (ADR-038), als Text geprüft, ohne YAML-Parser."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"


def workflow_files() -> list[Path]:
    return sorted(WORKFLOWS.glob("*.yml"))


def test_there_is_a_ci_workflow():
    assert CI in workflow_files()


@pytest.mark.parametrize("path", workflow_files(), ids=lambda path: path.name)
def test_actions_are_pinned_to_a_commit(path):
    uses = re.findall(r"^\s*(?:-\s*)?uses:\s*(\S+)", path.read_text(encoding="utf-8"), re.M)
    # Ein Tag kann umgehängt werden, ein Commit nicht.
    assert all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) for ref in uses), uses


@pytest.mark.parametrize("path", workflow_files(), ids=lambda path: path.name)
def test_permissions_are_set_and_read_only(path):
    text = path.read_text(encoding="utf-8")
    block = re.search(r"^permissions:\n((?:  .*\n)+)", text, re.M)
    assert block, "permissions fehlt auf oberster Ebene"
    assert "contents: read" in block.group(1) and "write" not in block.group(1)


def test_ci_runs_on_push_and_pull_request_without_secrets_or_goldset():
    text = CI.read_text(encoding="utf-8")
    assert re.search(r"^on:\n(?:  .*\n)*  push:", text, re.M) and re.search(r"^  pull_request:", text, re.M)
    assert "secrets." not in text and "ANTHROPIC" not in text
    # Das Goldset kostet Geld und braucht den API-Key.
    assert "run_eval" not in text and "goldset.jsonl" not in text and "wowbot.goldset" not in text


def test_ci_runs_both_test_sets_and_builds_the_image():
    text = CI.read_text(encoding="utf-8")
    assert 'pytest -m "not db"' in text and 'pytest -m "db and not gamedata"' in text
    assert "tests/ci_seed.sql" in text and "apply_schema" in text
    assert re.search(r"docker build\b", text) and "docker push" not in text


def test_ci_database_matches_docker_compose_and_is_pinned():
    compose = re.search(r"image:\s*(pgvector/pgvector:\S+)", (ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    ci = re.search(r"image:\s*(pgvector/pgvector:[^@\s]+)@sha256:[0-9a-f]{64}", CI.read_text(encoding="utf-8"))
    assert compose and ci and ci.group(1) == compose.group(1)


def test_ci_installs_the_same_cpu_torch_as_the_dockerfile():
    pattern = r"pip install torch==(\S+) --index-url https://download\.pytorch\.org/whl/cpu"
    docker = re.search(pattern, (ROOT / "Dockerfile").read_text(encoding="utf-8"))
    ci = re.search(pattern, CI.read_text(encoding="utf-8"))
    assert docker and ci and ci.group(1) == docker.group(1)
