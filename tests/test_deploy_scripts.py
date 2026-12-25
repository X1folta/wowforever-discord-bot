"""Reihenfolge in deploy.sh und fetch_model.sh, die Skripte laufen nur auf dem Server (ADR-039)."""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent / "scripts"


def test_deploy_checks_the_model_before_the_bot_is_recreated():
    text = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
    check = text.index("python -m wowbot.encoder --check")
    assert text.index("docker compose build bot") < check < text.index("--force-recreate")
    assert "scripts/fetch_model.sh" in text


def test_deploy_warns_after_login_when_class_armor_is_empty():
    text = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
    warning = text.index("SELECT count(*) FROM cm_class_armor")
    assert text.index('grep -q "Eingeloggt als"') < warning < text.index("Deploy fertig")
    assert "python -m wowbot.ingest.cmangos_world" in text[warning:]


def test_fetch_model_downloads_without_touching_the_running_bot():
    text = (SCRIPTS / "fetch_model.sh").read_text(encoding="utf-8")
    assert "docker compose run --rm --no-deps -T bot python -m wowbot.encoder\n" in text
    assert "--check" not in text and "up -d" not in text and "restart" not in text


def test_fetch_model_local_uses_the_venv_and_no_docker():
    text = (SCRIPTS / "fetch_model.sh").read_text(encoding="utf-8")
    local = text[text.index('"--local"'):text.index("exit 0")]
    assert '"$python" -m wowbot.encoder' in local and "docker" not in local
    assert local.index("PYTHON") < local.index("VIRTUAL_ENV") < local.index(".venv/Scripts/python.exe")


def test_knowledge_dump_and_update_carry_the_same_tables_with_source_versions():
    dump = (SCRIPTS / "db_dump.sh").read_text(encoding="utf-8")
    dumped = set(re.findall(r"-t (\w+)", re.search(r"^  wissen\) args=\((.*)\) ;;$", dump, re.M).group(1)))
    update = (SCRIPTS / "db_update_knowledge.sh").read_text(encoding="utf-8")
    restored = {name.removeprefix("public.") for name in re.search(r'^tables="(.*)"$', update, re.M).group(1).split()}
    truncated = set(re.search(r'TRUNCATE (.*) CASCADE', update).group(1).replace(",", "").split())
    assert dumped == restored and "source_versions" in dumped
    # chunks leert TRUNCATE über den Fremdschlüssel auf entities mit.
    assert truncated | {"chunks"} == dumped


def _pick_python(tmp_path, **env):
    bash = shutil.which("bash")
    if not bash or "GNU bash" not in subprocess.run([bash, "--version"], capture_output=True, text=True).stdout:
        pytest.skip("braucht GNU bash")
    text = (SCRIPTS / "local_update.sh").read_text(encoding="utf-8")
    function = re.search(r"^pick_python\(\) \{\n.*?^\}\n", text, re.M | re.S).group(0)
    clean = {k: v for k, v in os.environ.items() if k not in ("PYTHON", "VIRTUAL_ENV")}
    result = subprocess.run([bash, "-c", function + "pick_python"], cwd=tmp_path, env={**clean, **env},
                            capture_output=True, text=True, check=True)
    return result.stdout.strip()


def test_local_update_prefers_python_then_the_active_venv_then_dot_venv(tmp_path):
    windows = tmp_path / "aktiv" / "Scripts"
    windows.mkdir(parents=True)
    (windows / "python.exe").write_bytes(b"")
    (windows / "python.exe").chmod(0o755)
    venv = str(tmp_path / "aktiv").replace("\\", "/")
    assert _pick_python(tmp_path, PYTHON="/opt/py", VIRTUAL_ENV=venv) == "/opt/py"
    assert _pick_python(tmp_path, VIRTUAL_ENV=venv) == f"{venv}/Scripts/python.exe"
    assert _pick_python(tmp_path, VIRTUAL_ENV="/srv/venv") == "/srv/venv/bin/python"
    assert _pick_python(tmp_path) == ".venv/bin/python"
    (tmp_path / ".venv" / "Scripts").mkdir(parents=True)
    (tmp_path / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
    (tmp_path / ".venv" / "Scripts" / "python.exe").chmod(0o755)
    assert _pick_python(tmp_path) == ".venv/Scripts/python.exe"
