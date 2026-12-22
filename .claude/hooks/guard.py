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
# <<EOF, <<-EOF, <<'EOF', <<"EOF", aber kein Here-String <<<.
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][\w-]*)\2(?!<)")
# Ein Heredoc für diese Programme ist Code, sein Inhalt wird weiter geprüft.
INTERPRETERS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd", "python", "py", "node",
                "perl", "ruby", "ssh", "source", "eval", "xargs"}


def _runs_code(prefix: str) -> bool:
    words = re.findall(r"[^\s'\"]+", SEPARATORS.split(prefix)[-1])
    names = (re.split(r"[\\/]", word)[-1].lower().removesuffix(".exe").rstrip("0123456789.") for word in words)
    return any(name in INTERPRETERS for name in names)


def without_data_heredocs(command: str) -> str:
    """Entfernt den Inhalt von Heredocs, die nur Daten sind, etwa cat > datei <<EOF. Die Zeile mit << bleibt."""
    lines, kept, i = command.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        for match in HEREDOC.finditer(line):
            tag, tabs = match.group(3), match.group(1) == "-"
            body = []
            # Ohne Endmarke liest auch die Shell bis zum Ende.
            while i < len(lines) and (lines[i].lstrip("\t") if tabs else lines[i]) != tag:
                body.append(lines[i])
                i += 1
            i += 1
            if _runs_code(line[:match.start()]):
                kept += body
    return "\n".join(kept)


def decide(command: str) -> tuple[str, str] | None:
    """Gibt (Entscheidung, Grund) zurück oder None, wenn der Befehl frei ist."""
    for part in SEPARATORS.split(without_data_heredocs(command)):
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
