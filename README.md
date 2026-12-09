# WoW-Forever-Wissensbot

Discord-Bot, der Fragen zu World of Warcraft: Forever auf Deutsch und Englisch beantwortet. Er antwortet nur aus geprüften Daten, nennt die Quelle und sagt ab, wenn er keine belegbare Antwort hat. Der Bot läuft produktiv auf einem kleinen VPS und wird von einer Gilde in einer Gaming-Community genutzt.

## Kennzahlen

Letzter Goldset-Lauf, 72 Fälle durch den echten Graphen:

| Kennzahl | Wert |
|---|---|
| Alle Prüfungen bestanden | 64 von 72 (89 %) |
| Richtige Route | 100 % |
| Erwartete Entität unter den Treffern | 87.5 % |
| Absage genau dann, wenn erwartet | 97 % |
| Mittlere Latenz | 4.1 s |
| Kosten für den ganzen Lauf | 0.065 USD |

Das Set ist klein und teils selbst geschrieben. Was es findet und was nicht, steht in [Evaluation mit Goldset](<wowforever-discordbot-docs/Konzepte/Evaluation mit Goldset.md>).

## Architektur

```mermaid
flowchart LR
  Q[QuestieDB] --> E[Export im isolierten Container]
  C[CMaNGOS] --> I
  E --> I[Ingest und Fakten]
  W[Warcraft Wiki API] --> L[Wiki-Lauf]
  I --> DB[(Postgres mit pgvector)]
  L --> DB
  U[Discord /frag] --> B[Bot]
  B --> G[LangGraph]
  G --> DB
  G --> H[Claude Haiku]
  G --> B
```

Ein LangGraph-Zustandsgraph analysiert jede Frage und wählt die Route:

- **Suche:** Vektor (bge-m3), Volltext und Namen per Trigramm, kombiniert mit Reciprocal Rank Fusion
- **SQL:** Haiku schreibt ein SELECT, der Code prüft und führt es aus
- **Beides:** zuerst SQL, dann Suche

Orte werden im Code gegen die Daten aufgelöst, nicht vom Modell geraten. Ohne belegbare Quelle sagt der Code ab, nicht nur der Prompt. Details: [Abfrage-Ablauf](<wowforever-discordbot-docs/Architektur/Abfrage-Ablauf.md>), [Ingest-Ablauf](<wowforever-discordbot-docs/Architektur/Ingest-Ablauf.md>).

## Absicherung

Das Modell gilt als nicht vertrauenswürdig, ebenso Nutzerfragen und Spieldaten.

- **Text-to-SQL:** Parser lässt nur ein SELECT auf eine Positivliste von Views zu, höchstens 30 Zeilen, Transaktion `READ ONLY` mit 3 Sekunden Zeitlimit, eigene Leserolle. Siehe [Text-to-SQL-Absicherung](<wowforever-discordbot-docs/Konzepte/Text-to-SQL-Absicherung.md>).
- **Fremdcode:** Der Export führt Lua-Code aus einem fremden Repo aus, deshalb in einem Container ohne Netzwerk mit schreibgeschütztem Dateisystem.
- **Nutzermeldungen:** Jeder darf Korrekturen melden, erst die Freigabe eines Admins macht daraus einen Fakt, der in den Prompt gelangt.

## Evaluation

`eval/run_eval.py` schickt das Goldset durch den echten Graphen und prüft Route, Recall, Absagen, Inhalte, SQL und Zählwerte. Dazu kommen Latenz und Kosten pro Lauf. `eval/compare.py` vergleicht zwei Läufe Fall für Fall und endet mit Exit-Code 1, sobald ein gemeinsamer Fall schlechter wird. Massgeblich sind Rückschritte, nicht der Mittelwert: Einmal stieg der Gesamtwert von 0.909 auf 0.915 und verdeckte drei Rückschritte.

## Entwicklung mit Claude Code

Das Projekt entsteht mit Claude Code als Coding-Agent. Die Arbeitsregeln liegen im Repo statt nur im Prompt:

- PreToolUse-Hook `.claude/hooks/guard.py`: Commits und Pushes werden abgelehnt, ändernde Docker-Befehle brauchen eine Rückfrage. Mit 21 Fällen getestet.
- Skill `goldset`: nennt die Kosten, holt die Freigabe ein, startet den Lauf und vergleicht mit dem letzten Stand.

Siehe [ADR-013](<wowforever-discordbot-docs/Entscheidungen/ADR-013 Projektregeln als Hooks und Skill.md>).

## Dokumentation

Die Obsidian-Notizen in `wowforever-discordbot-docs/` enthalten Architektur, Konzepte und 13 Architekturentscheide. [Fehler und Lehren](<wowforever-discordbot-docs/Fehler und Lehren.md>) sammelt echte Fehler aus der Entwicklung mit Ursache und Lösung.

## Stack

Python 3.11, LangGraph, Anthropic API (Claude Haiku), PostgreSQL 17 mit pgvector, sentence-transformers (bge-m3), sqlglot, discord.py, Docker Compose, pytest.

## Starten

```bash
cp .env.example .env   # Tokens und Passwort eintragen
docker compose up -d db bot
docker compose --profile tools run --rm ingest
```

Betrieb auf einem Server: [DEPLOY.md](DEPLOY.md).

## Datenquellen

QuestieDB (GPL), CMaNGOS-Weltdatenbank (GPL-3.0), Warcraft Wiki über die MediaWiki-API (CC BY-SA 4.0). Wowhead-Daten werden bewusst ausgeschlossen. Rohdaten und Blizzard-Icons sind nicht im Repo.

## Lizenz

Der Code steht unter der [MIT-Lizenz](LICENSE). Die genutzten Daten behalten ihre eigenen Lizenzen (GPL, GPL-3.0, CC BY-SA 4.0) und sind nicht Teil des Repos.
