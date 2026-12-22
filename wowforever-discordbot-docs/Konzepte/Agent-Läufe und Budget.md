---
tags:
  - typ/konzept
  - schicht/daten
  - thema/llm
---

# Agent-Läufe und Budget

Jede Anfrage an den Bot ist ein Run in `agent_runs`: eine Frage, ein Verwalter-Auftrag oder eine Hintergrundaufgabe. Ein Run sammelt alle LLM-Aufrufe der Anfrage, auch das Umschreiben einer Nachfrage.

```mermaid
stateDiagram-v2
  [*] --> proposed: Verwalter plant
  [*] --> over_budget: Budget erreicht
  [*] --> executed: Frage beantwortet
  [*] --> failed: Fehler oder LLM nicht erreichbar
  proposed --> approved: Klick auf Ausführen
  proposed --> rejected: Klick auf Abbrechen
  proposed --> expired: nach 5 Minuten
  approved --> executed
  approved --> failed
  executed --> undone: Rücknahme in 30 Minuten
```

**Kosten:** `MeteredLLM` rechnet jeden Aufruf mit dem Preis aus [[config.py]] ab. Bei Haiku 5.5 hängt der Preis von der Länge des einzelnen Prompts ab.

**Budget:** Pro Person und Tag (Schweizer Zeit) zählt die Summe aller Runs. Ist sie erreicht, sagt der Bot ohne LLM-Aufruf ab, gespeichert als `over_budget`. `rejected` bleibt der Ablehnung durch einen Admin vorbehalten, alte Budget-Absagen zog `schema.sql` einmal um. Admins und Hintergrundaufgaben zählen nicht.

**Spur:** Ein Fragen-Run speichert in `trace` Route, Graph-Muster mit Parametern und jedes SQL mit Zeilenzahl oder Fehler, siehe [[ADR-027 Spur pro Frage in agent_runs]]. [[recent_runs.sh]] zeigt sie auf dem Server.

**Nutzen:** Kosten pro Person und Anfrageart, Fehlerquote des Anbieters und Freigaben sind mit SQL oder `/protokoll` sichtbar.

Code: [[agent_runs.py]], Entscheidung: [[ADR-015 Agent-Läufe mit Protokoll und Tagesbudget]]
