---
tags:
  - typ/entscheidung
  - schicht/daten
  - thema/llm
---

# ADR-015 Agent-Läufe mit Protokoll und Tagesbudget

**Kontext:** Tokens und Latenz standen bisher nur in `answers`. Verwalter-Aufträge, Haiku und Begrüssung liefen ohne Spur, Kosten waren pro Person nicht zu sehen, und jede Person konnte beliebig viele LLM-Aufrufe auslösen. Die Preise im Eval-Skript waren fest eingetragen.

**Entscheidung:**
- Tabelle `agent_runs`. Genau ein Run pro Anfrage, egal wie viele LLM-Aufrufe sie braucht. Das Umschreiben einer Nachfrage im Thread gehört zum Run der Frage. `kind` ist `question`, `steward` oder `system`. Status: `proposed`, `approved`, `rejected`, `expired`, `executed`, `failed`, `undone`.
- `MeteredLLM` umhüllt das LLM und schreibt Tokens, Kosten und Fehlversuche in einen `Meter`, den eine ContextVar durch alle Graph-Knoten trägt. Antworten verweisen über `answers.run_id` auf ihren Run.
- Kosten pro Aufruf aus der Preistabelle in `config.py`, mit Quelle und Abrufdatum als Kommentar. Haiku 5.5 hat zwei Stufen: bis 100 000 Prompt-Tokens 0,10 / 0,50 USD pro Million, darüber 0,50 / 2,50. Massgeblich ist die Länge jedes einzelnen Aufrufs. Ein Modell ohne Preis bricht schon beim Start ab, damit nie ein Run mit 0 USD entsteht.
- `DAILY_BUDGET_USD` (Standard 0,20) pro Person, gezählt ab Mitternacht Schweizer Zeit über alle Runs der Person. Ist es erreicht, folgt eine freundliche Absage ohne LLM-Aufruf, gespeichert als `over_budget` (bis 22.12.2026 als `rejected`, gleich wie die Ablehnung eines Verwalter-Auftrags). Admins sind ausgenommen.
- Im eigenen Thread gibt es pro Person und Tag nur eine Absage, danach bleibt der Bot still. `/frag` und Erwähnungen sagen weiter ab, sonst bliebe eine angefangene Slash-Antwort hängen. Jede Anfrage steht trotzdem im Protokoll.
- Haiku und Begrüssung laufen als `system` ohne `requested_by` und zählen zu keinem Budget.
- `/protokoll` zeigt Admins die letzten Runs mit Art, Status, Person und Kosten.

**Folgen:** Kosten pro Person, pro Tag und pro Art sind per SQL abfragbar. Eval und Bot rechnen mit derselben Preistabelle. Ein neues Modell braucht zuerst einen Preis.

**Grenzen:**
- Das Budget prüft vor der Anfrage. Eine teure Anfrage kurz vor der Grenze darf sie überschreiten.
- Preisänderungen müssen von Hand in `config.py` nachgezogen werden.

Code: [[config.py]], `src/wowbot/agent_runs.py`, [[schema.sql]], [[commands.py]], [[bot-main.py]]
