import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).parent.parent / ".claude" / "hooks" / "guard.py"
spec = importlib.util.spec_from_file_location("guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


@pytest.mark.parametrize("command", [
    "git commit -m 'x'",
    "git -C /c/repo commit -am fix",
    "cd repo && git add . && git commit -m x",
    "git push origin main",
    "git -c user.name=x push",
])
def test_git_writes_are_denied(command):
    assert guard.decide(command)[0] == "deny"


@pytest.mark.parametrize("command", [
    "docker compose up -d db",
    "docker compose --profile tools run ingest",
    "docker compose -f docker-compose.yml restart bot",
    "docker-compose down",
    "docker compose build bot",
    "docker restart wowbot-db-1",
    "docker run --rm hello-world",
])
def test_container_changes_need_approval(command):
    assert guard.decide(command)[0] == "ask"


@pytest.mark.parametrize("command", [
    "git status --short",
    "git log --oneline --grep commit",
    "git diff --stat",
    "docker compose ps",
    "docker compose logs --tail 50 bot",
    "docker compose exec -T db psql -U wowbot -c 'select 1'",
    "echo commit && echo push",
    ".venv/Scripts/python.exe -m pytest -q",
])
def test_reading_commands_stay_free(command):
    assert guard.decide(command) is None


@pytest.mark.parametrize("command", [
    "cat > DEPLOY.md <<'EOF'\nZuerst docker compose build bot, dann git push\nEOF",
    'cat <<"EOF" | head\ngit commit -m x\nEOF\necho fertig',
    "tee notes.txt <<EOF\ndocker run --rm x\nEOF",
    "cat > a.sh <<-EOF\n\tgit push\n\tEOF",
    "grep -c x <<EOF\ngit push\nEOF\ncat <<'B'\ndocker compose up -d\nB",
])
def test_data_heredocs_are_free(command):
    assert guard.decide(command) is None


@pytest.mark.parametrize("command, decision", [
    ("git commit -F - <<'EOF'\nfeat: x\nEOF", "deny"),
    ("cat > msg <<'EOF'\nx\nEOF\ngit commit -F msg", "deny"),
    ("bash <<'EOF'\ngit push\nEOF", "deny"),
    ("bash -c 'git push'", "deny"),
    (".venv/Scripts/python.exe - <<'EOF'\nimport os\nos.system('git push')\nEOF", "deny"),
    ("ssh server <<EOF\ndocker compose restart bot\nEOF", "ask"),
    ("cat <<EOF\nx\n", None),
    ("cat <<EOF\ngit push", None),
    ("cat <<< 'git push'", "deny"),
])
def test_heredocs_with_code_or_commands_around_them_stay_checked(command, decision):
    result = guard.decide(command)
    assert (result[0] if result else None) == decision


def test_hook_speaks_the_claude_code_protocol():
    event = {"tool_name": "Bash", "tool_input": {"command": "git push"}}
    out = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(event), capture_output=True, text=True, check=True)
    decision = json.loads(out.stdout)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse" and decision["permissionDecision"] == "deny"
    other = subprocess.run([sys.executable, str(GUARD)], input=json.dumps({"tool_name": "Read", "tool_input": {}}),
                           capture_output=True, text=True, check=True)
    assert other.stdout == ""
