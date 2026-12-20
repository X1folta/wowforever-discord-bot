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


def test_ci_and_image_install_only_the_project_dependencies_without_torch():
    # Seit ADR-039 bettet ONNX Runtime ein, torch und sentence-transformers sind weg.
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "torch" not in pyproject and "sentence-transformers" not in pyproject
    for text in ((ROOT / "Dockerfile").read_text(encoding="utf-8"), CI.read_text(encoding="utf-8")):
        assert "torch" not in text
    assert CI.read_text(encoding="utf-8").count('pip install -e ".[dev,mcp]"') == 2


DEPLOY = WORKFLOWS / "deploy.yml"
DEPLOY_SECRETS = {"DEPLOY_HOST", "DEPLOY_USER", "DEPLOY_SSH_KEY", "DEPLOY_KNOWN_HOSTS", "DEPLOY_PORT"}


def jobs(text: str) -> dict[str, str]:
    """Text jedes Jobs unter jobs:, für Prüfungen pro Job."""
    body = text[text.index("\njobs:\n") + 7:]
    parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def test_deploy_runs_only_by_hand():
    text = DEPLOY.read_text(encoding="utf-8")
    trigger = re.search(r"^on:\n((?:  .*\n)+)", text, re.M).group(1)
    assert trigger.strip() == "workflow_dispatch:"


def test_deploy_checks_branch_and_ci_before_asking_for_approval():
    deploy_jobs = jobs(DEPLOY.read_text(encoding="utf-8"))
    check, deploy = deploy_jobs["check"], deploy_jobs["deploy"]
    assert "refs/heads/main" in check and "workflows/ci.yml/runs?head_sha=$GITHUB_SHA" in check
    assert '"completed success"' in check and "secrets." not in check and "environment:" not in check
    assert "needs: check" in deploy and "environment: production" in deploy


def test_deploy_uses_only_its_secrets_and_a_known_host():
    text = DEPLOY.read_text(encoding="utf-8")
    assert set(re.findall(r"secrets\.(\w+)", text)) == DEPLOY_SECRETS
    deploy = jobs(text)["deploy"]
    assert "StrictHostKeyChecking=yes" in deploy and "BatchMode=yes" in deploy
    # Auf dem Server startet der Schlüssel nur ci_deploy.sh, die SHA ist das einzige Argument.
    assert re.search(r'"\$DEPLOY_USER@\$DEPLOY_HOST" "\$GITHUB_SHA"\n', deploy)


@pytest.mark.parametrize("path", workflow_files(), ids=lambda path: path.name)
def test_no_hosts_or_addresses_in_workflows(path):
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)
    assert not re.search(r"[\w-]+@[\w-]+\.[a-z]{2,}", text.replace("@sha256", ""))
