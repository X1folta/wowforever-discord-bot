# WoW-Forever-Wissensbot

Discord-Bot, der Fragen zu World of Warcraft: Forever auf Deutsch und Englisch beantwortet. Antworten stammen nur aus den eingelesenen Daten und nennen ihre Quelle, ohne Quelle sagt der Bot ab. Er läuft auf einem VPS und wird von einer Gilde genutzt.

## Funktionsweise

Eine Frage wird per Text-to-SQL, per Hybrid-Suche oder mit beidem beantwortet:

| Beispiel | Weg |
|---|---|
| «Wie viele Quests gibt es im Schlingendorntal?» | SQL auf Views in Postgres |
| «Wer ist Thrall?» | Suche über Quest-, NPC- und Wiki-Texte |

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

Ingest und Abfrage sind getrennt. Der Ingest lädt die Quellen, erkennt Änderungen per Hash und embeddet nur Geändertes. Die Abfrage ist ein LangGraph-Zustandsgraph in `src/wowbot/graph.py`:

1. **analyze:** Haiku bestimmt Sprache, Route, Suchanfragen und genannte Orte als strukturierte Ausgabe.
2. **resolve_places:** Orte werden gegen die Datenbank aufgelöst. Unbekannte Orte führen auf der SQL-Route zur Absage.
3. **run_sql:** Haiku schreibt ein SELECT, `sql_tools.py` prüft und führt es aus. Zwei Versuche.
4. **retrieve:** Vektorsuche (bge-m3), Postgres-Volltext und Trigramme auf Namen, kombiniert per Reciprocal Rank Fusion.
5. **generate:** Haiku antwortet aus dem Kontext. Ohne belegbare Quelle bricht der Code ab.

Antwort, Tokens und Latenz jeder Anfrage werden in `answers` gespeichert. Details: [Abfrage-Ablauf](<wowforever-discordbot-docs/Architektur/Abfrage-Ablauf.md>), [Ingest-Ablauf](<wowforever-discordbot-docs/Architektur/Ingest-Ablauf.md>), [Datenmodell](<wowforever-discordbot-docs/Architektur/Datenmodell.md>).

## Agent-Funktionen

- **Protokoll:** Jede Anfrage ist genau ein Run in `agent_runs` mit Art, Status, Tokens und Kosten. Die Kosten kommen pro Aufruf aus einer Preistabelle in `config.py`. Ein Modell ohne Preis startet nicht. Admins sehen die letzten Runs mit `/protokoll`.
- **Tagesbudget:** `DAILY_BUDGET_USD` pro Person, ab Mitternacht Schweizer Zeit. Danach sagt der Bot ohne LLM-Aufruf ab. Im eigenen Thread nur einmal pro Tag, danach bleibt er still. Admins sind ausgenommen.
- **Verwalter mit Freigabe:** Aufträge wie Event, Umfrage oder Erinnerung laufen als LangGraph-Graph `plan → await_approval → execute → record`. `interrupt()` wartet auf den Klick, ein Postgres-Checkpointer hält den Zustand über Neustarts. Freigeben darf die auftraggebende Person oder ein Admin, nach 5 Minuten läuft der Vorschlag ab. Innerhalb von 30 Minuten lässt sich die Aktion zurücknehmen.
- **Graph-Updates mit Freigabe:** Ein lokal gebauter Graph kommt auf dem Server zuerst in Schattentabellen. Der Bot prüft ihn mit den Graph-Fällen des Goldsets innerhalb einer Kostengrenze und meldet Zeilen, Löschungen über 5 %, Drift bestätigter Fakten und Rückschritte. Ein Admin tauscht per Knopf ohne Frist, zurücknehmen geht ebenso. `/datenstand` zeigt Quellversionen und offene Prüfaufgaben.
- **Schrittanzeige:** `/frag` streamt die Knoten des Graphen und zeigt den aktuellen Schritt, höchstens eine Bearbeitung pro Sekunde.
- **Unsicherheit:** Stützen die Quellen eine Antwort nur teilweise, steht ein Hinweis in der Sprache der Frage darunter.
- **Wiederholungen:** Bei Überlastung, Rate-Limit und Timeout bis zu drei Versuche, jeder Fehlversuch im Log und im Run. Danach eine klare Meldung.

Begründungen: ADR-015 bis ADR-019 in `wowforever-discordbot-docs/Entscheidungen/`.

## Projektstruktur

```
src/wowbot/
  bot/        Discord-Client, Slash-Commands, Rollen, Meldungen
  ingest/     Loader für QuestieDB, CMaNGOS, Wiki und Forever-Client
  db/         schema.sql mit Tabellen, Views und Leserolle
  graph.py    Abfrage als LangGraph-Zustandsgraph
  agent_runs.py  Protokoll, Kosten, Budget und Wiederholungen
  kg.py, kg_queries.py  Wissensgraph: Typen, feste Abfragemuster
  mcp_server.py  Knowledge-MCP-Server per stdio
  retrieval.py, sql_tools.py, places.py, links.py, cards.py
eval/         Goldset, Evaluationslauf und Vergleich
tests/        pytest
scripts/      Dump, Restore, Deploy, Export
wowforever-discordbot-docs/   Obsidian-Notizen und ADRs
```

## Setup

Voraussetzungen: Docker, ein Discord-Bot-Token, ein Anthropic-API-Key und eine lokale Kopie von QuestieDB.

```bash
cp .env.example .env   # Tokens und Passwort eintragen
docker compose up -d db bot
```

### Ingest

Die Schritte bauen aufeinander auf und laufen in dieser Reihenfolge. Nur die Schritte 2 und 6 embedden.

| Schritt | Befehl | Ergebnis |
|---|---|---|
| 1. QuestieDB exportieren | `scripts/export_questiedb.sh <questiedb_dir>` | JSONL in `data/questiedb/forever`, Lua läuft im isolierten Container |
| 2. Entitäten embedden | `docker compose --profile tools run --rm ingest` | `entities`, `chunks`, nur geänderte Einträge |
| 3. Quest-Fakten | `docker compose --profile tools run --rm ingest python -m wowbot.ingest.facts /data` | `entities.facts`, `zones` |
| 4. Wiki-Links und Wiki-Werte | `docker compose --profile tools run --rm ingest python -m wowbot.ingest.wiki_links /data` | `wiki_links`, rund 30 bis 45 Minuten |
| 5. Gebiete | `docker compose exec bot python -m wowbot.ingest.areas` | `areas` |
| 6. Wiki-Texte und Figuren | `python -m wowbot.ingest.wiki_text`, danach `python -m wowbot.ingest.wiki_lore` | Wiki-Abschnitte als `chunks`, lokal mit GPU |
| 7. Spielwerte aus dem Forever-Client | `docker compose exec bot python -m wowbot.ingest.client_world` | Rezepte, Mounts, Namen |
| 8. Spielwerte aus CMaNGOS | `docker compose exec bot python -m wowbot.ingest.cmangos_world` | Lehrer, Ruf, Itemwerte, Instanzen |
| 9. Dropchancen aus CMaNGOS | `docker compose exec bot python -m wowbot.ingest.cmangos_loot` | Drops, rund 450 MB RAM |
| 10. Fraktionen aus dem Forever-Client | `docker compose exec bot python -m wowbot.ingest.client_factions` | `client_faction_templates`, `client_factions`, Grundlage für `attackable_by` |
| 11. Wissensgraph | `python -m wowbot.ingest.graph` | `kg_nodes`, `kg_edges`, `kg_skipped`, liest alle Schritte davor und den CMaNGOS-Dump aus `data/cmangos/` |

Alle Schritte ausser den Wiki-Schritten 4 und 6 samt Dumps mit Manifest macht `scripts/local_update.sh <questiedb_dir>`, siehe [DEPLOY.md](DEPLOY.md).

Die Items aus dem Forever-Client lädt der Bot beim Start selbst, wenn `client_items` leer ist. Neu laden: `python -m wowbot.ingest.client_items`, unabhängig von den anderen Schritten.

Schritt 1 braucht Git Bash unter Windows. Die Schritte 6 und 11 laufen ausserhalb von Docker in einer lokalen Umgebung mit `pip install -e .`. Hintergrund zu den Schritten: [Ingest-Ablauf](<wowforever-discordbot-docs/Architektur/Ingest-Ablauf.md>). Betrieb auf einem Server und Übertragen der Daten per Dump: [DEPLOY.md](DEPLOY.md).

## Tests

```bash
pip install -e ".[dev]"
pytest
```

Die Tests ersetzen LLM, Suche und SQL durch Fakes und brauchen weder API-Key noch Datenbank.

Tests mit der Markierung `@pytest.mark.db` laufen gegen die lokale Datenbank aus `DATABASE_URL` (aus `.env`). Sie prüfen SQL, das nur Postgres ausführen kann, zum Beispiel rekursive Questketten, die Leserolle und die erlaubten Funktionen im Text-to-SQL. Sie schreiben nur in temporäre Tabellen und rollen jede Transaktion zurück. Ist die Datenbank nicht erreichbar, werden sie mit einem Hinweis übersprungen.

```bash
docker compose up -d db
pytest -m db          # nur Datenbanktests
pytest -m "not db"    # ohne Datenbanktests
```

## Knowledge-MCP-Server

[mcp_server.py](src/wowbot/mcp_server.py) stellt den Wissensgraphen als MCP-Server per stdio bereit, zum Beispiel für Claude Code. Er liest nur, über die Rolle `wowbot_reader` in einer `READ ONLY`-Transaktion mit Zeitlimit, und braucht nur `DATABASE_URL`.

| Tool | Zweck |
|---|---|
| `search_entities(text, type?)` | Knoten nach deutschem oder englischem Namen, Apostrophe egal |
| `get_entity(id)` | Knoten mit Eigenschaften und Zahl der Kanten pro Beziehung |
| `neighbors(id, rel?, direction?)` | Kanten eines Knotens mit den Knoten am anderen Ende |
| `find_path(from_id, to_id, max_hops)` | kürzester Weg, höchstens 4 Schritte |
| `quest_chain(quest_id, direction?)` | Vorquests (`prev`), Folgequests (`next`) oder beides, mit den Kanten |

Jeder Knoten und jede Kante trägt `source`, `source_version`, `updated_at` und `trust`. Pro Aufruf kommen höchstens 50 Ergebnisse, `truncated` zeigt, dass es mehr gibt.

Das MCP-SDK ist eine optionale Abhängigkeit, das Bot-Image enthält es nicht. Ohne SDK überspringt pytest die MCP-Tests mit einem Hinweis.

Einbinden in Claude Code, aus dem Repo-Verzeichnis, damit der Server die `.env` findet:

```bash
pip install -e ".[mcp]"
claude mcp add wowbot-knowledge -- .venv/Scripts/python -m wowbot.mcp_server   # Windows
claude mcp add wowbot-knowledge -- .venv/bin/python -m wowbot.mcp_server       # Linux, macOS
```

Startet Claude Code den Server in einem anderen Verzeichnis, `DATABASE_URL` mit `-e DATABASE_URL=...` mitgeben. Die lokale Datenbank muss laufen (`docker compose up -d db`).

## Evaluation

`eval/goldset.jsonl` enthält 72 Fragen. Pro Frage sind erwartete Route, erwartete Treffer und erwartete Absage festgelegt, dazu Inhalte und Zählwerte, die in der Antwort stehen müssen oder nicht stehen dürfen.

```bash
python eval/run_eval.py    # Lauf gegen API und Datenbank, Ergebnis in eval/results/
python eval/compare.py     # vergleicht die zwei neuesten Läufe
```

Ein Eintrag in `contains` darf gleichwertige Schreibweisen in DE und EN haben, offene Lore-Fragen prüfen mit `contains_any` mehrere Fakten. Jede Änderung an Fällen oder Regeln erhöht die Goldset-Version, ältere Läufe werden nicht neu bewertet. Belegläufe für Entscheidungen liegen in `eval/baselines/`.

`compare.py` vergleicht Fall für Fall und endet mit Exit-Code 1, sobald ein vorher bestandener Fall scheitert. Ein Durchschnitt allein verdeckt Rückschritte: Einmal stieg der Gesamtwert von 0.909 auf 0.915, während drei Fälle schlechter wurden.

Letzter Lauf (Goldset Version 2, 14.12.2026, neue Vergleichsbasis):

| Kennzahl | Wert |
|---|---|
| Alle Prüfungen bestanden | 63 von 72 (87.5 %) |
| Route | 100 % |
| Recall der erwarteten Entitäten | 87.5 % |
| Absage korrekt | 100 % |
| Latenz im Schnitt | 4.0 s |
| Kosten für den ganzen Lauf | 0.068 USD |

Das Set ist klein und teilweise selbst geschrieben. Grenzen und offene Punkte: [Evaluation mit Goldset](<wowforever-discordbot-docs/Konzepte/Evaluation mit Goldset.md>).

## Sicherheit

Modellausgaben, Nutzerfragen und Spieldaten gelten als nicht vertrauenswürdig.

- **Text-to-SQL:** Nur ein einzelnes SELECT auf eine Positivliste von Views, höchstens 30 Zeilen, Transaktion `READ ONLY` mit 3 s Timeout, eigene Leserolle. Mehrere Anweisungen lehnt das Extended Protocol ab. Siehe [Text-to-SQL-Absicherung](<wowforever-discordbot-docs/Konzepte/Text-to-SQL-Absicherung.md>).
- **Export:** Führt Lua-Code aus einem fremden Repo aus, deshalb in einem Container ohne Netzwerk und mit schreibgeschütztem Dateisystem.
- **Verwalter:** Das Modell wählt nur eine feste Aktion, ausgeführt wird erst nach Klick der auftraggebenden Person oder eines Admins. Personen kommen nur aus echten Erwähnungen.
- **Kosten:** Tagesbudget pro Person, geprüft vor jedem LLM-Aufruf.
- **Korrekturen:** Nutzer können Antworten melden. In den Prompt gelangen sie erst nach Freigabe durch einen Admin.

## Entwicklung mit Claude Code

Das Repo wird mit Claude Code entwickelt. Die Regeln für den Agent liegen in `.claude/`:

- `hooks/guard.py` (PreToolUse): lehnt Commits und Pushes ab, ändernde Docker-Befehle brauchen eine Bestätigung. Getestet in `tests/test_claude_hooks.py`.
- `skills/goldset`: nennt die Kosten eines Evaluationslaufs, holt die Freigabe ein und vergleicht danach mit dem letzten Lauf.

Begründung: [ADR-013](<wowforever-discordbot-docs/Entscheidungen/ADR-013 Projektregeln als Hooks und Skill.md>).

## Dokumentation

`wowforever-discordbot-docs/` ist ein Obsidian-Vault mit Architektur, Konzepten und 13 ADRs. [Fehler und Lehren](<wowforever-discordbot-docs/Fehler und Lehren.md>) listet Fehler aus der Entwicklung mit Ursache und Lösung.

## Stack

Python 3.11, LangGraph, Anthropic API (Claude Haiku), PostgreSQL 17 mit pgvector, sentence-transformers (bge-m3), sqlglot, discord.py, Docker Compose, pytest.

## Datenquellen

QuestieDB (GPL), CMaNGOS-Weltdatenbank (GPL-3.0), Warcraft Wiki über die MediaWiki-API (CC BY-SA 4.0). Wowhead-Daten werden nicht verwendet. Rohdaten und Blizzard-Icons sind nicht im Repo.

## Lizenz

Der Code steht unter der [MIT-Lizenz](LICENSE). Die genutzten Daten behalten ihre eigenen Lizenzen und sind nicht Teil des Repos.
