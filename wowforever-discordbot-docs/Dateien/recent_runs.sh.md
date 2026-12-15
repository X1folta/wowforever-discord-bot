---
tags:
  - typ/datei
  - schicht/betrieb
  - thema/sql
code: "scripts/recent_runs.sh"
---

# scripts/recent_runs.sh

Zeigt die letzten N Fragen aus `agent_runs` mit Route, Graph-Muster und Parametern, Graph-Status, jedem SQL-Versuch mit Zeilenzahl oder Fehler und dem Anfang der Antwort. Liest nur: Die Sitzung läuft mit `default_transaction_read_only`. Rolle und Datenbank kommen aus der Umgebung des db-Containers, wie bei den Update-Skripten.

```bash
bash scripts/recent_runs.sh 20
```

Siehe [[ADR-027 Spur pro Frage in agent_runs]] und [[Betrieb und Deployment]].
