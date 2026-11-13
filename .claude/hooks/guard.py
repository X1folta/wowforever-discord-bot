"""PreToolUse-Hook: setzt die Projektregeln für Shell-Befehle von Claude technisch durch.

Commits und Pushes macht nur der Nutzer. Container erstellen, starten oder stoppen braucht seine Freigabe.
"""

import json
import re
import sys

# Optionen vor dem Unterbefehl, etwa "git -C pfad" oder "docker compose -f datei --profile tools".
OPTIONS = r"(?:\s+(?:-[Cc]|-f|-p|--file|--project-name|--profile|--env-file)\s+\S+|\s+--?[\w-]+(?:=\S+)?)*"
GIT_WRITE = re.compile(rf"\bgit{OPTIONS}\s+(commit|push)\b")
COMPOSE_CHANGE = re.compile(
    rf"\bdocker(?:{OPTIONS}\s+compose|-compose){OPTIONS}\s+(up|down|run|start|stop|restart|build|create|rm|kill|pull)\b"
)
DOCKER_CHANGE = re.compile(rf"\bdocker{OPTIONS}\s+(run|start|stop|restart|kill|rm|build|create)\b")
SEPARATORS = re.compile(r"&&|\|\||[;|\n]")
SHELL_TOOLS = {"Bash", "PowerShell"}


def decide(command: str) -> tuple[str, str] | None:
    """Gibt (Entscheidung, Grund) zurück oder None, wenn der Befehl frei ist."""
    for part in SEPARATORS.split(command):
        if match := GIT_WRITE.search(part):
            return "deny", f"git {match.group(1)} macht nur der Nutzer selbst. Bereite die Änderungen vor und nenne ihm den Befehl."
        if match := COMPOSE_CHANGE.search(part) or DOCKER_CHANGE.search(part):
            return "ask", f"docker {match.group(1)} ändert Container und braucht die ausdrückliche Freigabe des Nutzers."
    return None


def main() -> None:
    event = json.load(sys.stdin)
    if event.get("tool_name") not in SHELL_TOOLS:
        return
    result = decide(event.get("tool_input", {}).get("command", ""))
    if result:
        decision, reason = result
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))  # ASCII-Escapes, weil Windows-Pipes sonst die Codepage statt UTF-8 nutzen.


if __name__ == "__main__":
    main()
