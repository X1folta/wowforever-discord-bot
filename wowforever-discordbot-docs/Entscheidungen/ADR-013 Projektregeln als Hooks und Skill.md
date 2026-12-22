---
tags:
  - typ/entscheidung
  - thema/agent
  - thema/eval
---

# ADR-013 Projektregeln als Hooks und Skill

**Kontext:** Das Projekt entsteht mit Claude Code als Coding-Agent. Arbeitsregeln wie „der Nutzer committet selbst“ und „Container nur nach Freigabe“ standen nur als Text in der Memory des Agents. Der Agent hielt sich meist daran, einmal hat er aber ohne Rückfrage neu gebaut. Evaluationen liefen jedes Mal etwas anders ab.

**Entscheidung:**
- PreToolUse-Hook `.claude/hooks/guard.py` für Bash und PowerShell. Commits und Pushes werden abgelehnt (deny), ändernde Docker-Befehle lösen eine Rückfrage aus (ask). Lesende Befehle wie `docker compose exec`, `logs` und `ps` bleiben frei. Der Befehl wird an `&&`, `;` und `|` zerlegt, damit verkettete Befehle nicht durchrutschen und Optionen wie `--grep` nicht als Unterbefehl gelten.
- Skill `goldset`: Kosten nennen, Freigabe einholen, Lauf starten, mit `eval/compare.py` gegen den letzten Stand vergleichen. Massgeblich sind Rückschritte bei gemeinsamen Fällen, nicht der Mittelwert.

**Folgen:** Die Regeln liegen im Repo und gelten für jede Session. Der Hook ist mit 21 Fällen getestet und griff im ersten Live-Versuch sofort. Der erste Vergleich zeigte, dass ein steigender Gesamtwert (0,909 auf 0,915) drei Rückschritte bei gemeinsamen Fällen verdeckte.

**Grenzen:**
- Der Hook erkennt Befehlsmuster, keine Absicht. Ein Skript, das intern committet, sieht er nicht. Die Memory-Regel bleibt deshalb bestehen.
- Er versteht kein Shell-Quoting. Ein in Anführungszeichen verpackter Befehl wird abgelehnt, auch in `echo` oder einem Here-String `<<<`. Das ist gewollt, sonst käme er etwa über `bash -c` durch.
- Nachtrag 22.12.2026: Heredocs, die nur Daten sind, etwa `cat > datei <<EOF`, blockierten harmlose Dateiinhalte. `without_data_heredocs` entfernt ihren Inhalt vor der Prüfung, die Zeile mit `<<` und alles nach der Endmarke bleiben geprüft. Füttert der Heredoc eine Shell, Python, ssh oder ein anderes Programm aus `INTERPRETERS`, bleibt der Inhalt geprüft, denn dort ist er Code.

Code: `.claude/settings.json`, `.claude/hooks/guard.py`, `.claude/skills/goldset/SKILL.md`, `eval/compare.py`
