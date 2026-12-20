"""Reihenfolge in deploy.sh und fetch_model.sh, die Skripte laufen nur auf dem Server (ADR-039)."""

from pathlib import Path

SCRIPTS = Path(__file__).parent.parent / "scripts"


def test_deploy_checks_the_model_before_the_bot_is_recreated():
    text = (SCRIPTS / "deploy.sh").read_text(encoding="utf-8")
    check = text.index("python -m wowbot.encoder --check")
    assert text.index("docker compose build bot") < check < text.index("--force-recreate")
    assert "scripts/fetch_model.sh" in text


def test_fetch_model_downloads_without_touching_the_running_bot():
    text = (SCRIPTS / "fetch_model.sh").read_text(encoding="utf-8")
    assert "docker compose run --rm --no-deps -T bot python -m wowbot.encoder\n" in text
    assert "--check" not in text and "up -d" not in text and "restart" not in text


def test_knowledge_dump_and_update_carry_the_same_tables_with_source_versions():
    import re

    dump = (SCRIPTS / "db_dump.sh").read_text(encoding="utf-8")
    dumped = set(re.findall(r"-t (\w+)", re.search(r"^  wissen\) args=\((.*)\) ;;$", dump, re.M).group(1)))
    update = (SCRIPTS / "db_update_knowledge.sh").read_text(encoding="utf-8")
    restored = {name.removeprefix("public.") for name in re.search(r'^tables="(.*)"$', update, re.M).group(1).split()}
    truncated = set(re.search(r'TRUNCATE (.*) CASCADE', update).group(1).replace(",", "").split())
    assert dumped == restored and "source_versions" in dumped
    # chunks leert TRUNCATE über den Fremdschlüssel auf entities mit.
    assert truncated | {"chunks"} == dumped
