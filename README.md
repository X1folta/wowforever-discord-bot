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

## Projektstruktur

```
src/wowbot/
  bot/        Discord-Client, Slash-Commands, Rollen, Meldungen
  ingest/     Loader für QuestieDB, CMaNGOS, Wiki und Forever-Client
  db/         schema.sql mit Tabellen, Views und Leserolle
  graph.py    Abfrage als LangGraph-Zustandsgraph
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

Die Items aus dem Forever-Client lädt der Bot beim Start selbst, wenn `client_items` leer ist. Neu laden: `python -m wowbot.ingest.client_items`, unabhängig von den anderen Schritten.

Schritt 1 braucht Git Bash unter Windows. Schritt 6 läuft ausserhalb von Docker in einer lokalen Umgebung mit `pip install -e .`. Hintergrund zu den Schritten: [Ingest-Ablauf](<wowforever-discordbot-docs/Architektur/Ingest-Ablauf.md>). Betrieb auf einem Server und Übertragen der Daten per Dump: [DEPLOY.md](DEPLOY.md).

## Tests

```bash
pip install -e ".[dev]"
pytest
```

Die Tests ersetzen LLM, Suche und SQL durch Fakes und brauchen weder API-Key noch Datenbank.

## Evaluation

`eval/goldset.jsonl` enthält 72 Fragen. Pro Frage sind erwartete Route, erwartete Treffer und erwartete Absage festgelegt, dazu Inhalte und Zählwerte, die in der Antwort stehen müssen oder nicht stehen dürfen.

```bash
python eval/run_eval.py    # Lauf gegen API und Datenbank, Ergebnis in eval/results/
python eval/compare.py     # vergleicht die zwei neuesten Läufe
```

`compare.py` vergleicht Fall für Fall und endet mit Exit-Code 1, sobald ein vorher bestandener Fall scheitert. Ein Durchschnitt allein verdeckt Rückschritte: Einmal stieg der Gesamtwert von 0.909 auf 0.915, während drei Fälle schlechter wurden.

Letzter Lauf:

| Kennzahl | Wert |
|---|---|
| Alle Prüfungen bestanden | 64 von 72 (89 %) |
| Route | 100 % |
| Recall der erwarteten Entitäten | 87.5 % |
| Absage korrekt | 97 % |
| Latenz im Schnitt | 4.1 s |
| Kosten für den ganzen Lauf | 0.065 USD |

Das Set ist klein und teilweise selbst geschrieben. Grenzen und offene Punkte: [Evaluation mit Goldset](<wowforever-discordbot-docs/Konzepte/Evaluation mit Goldset.md>).

## Sicherheit

Modellausgaben, Nutzerfragen und Spieldaten gelten als nicht vertrauenswürdig.

- **Text-to-SQL:** Nur ein einzelnes SELECT auf eine Positivliste von Views, höchstens 30 Zeilen, Transaktion `READ ONLY` mit 3 s Timeout, eigene Leserolle. Mehrere Anweisungen lehnt das Extended Protocol ab. Siehe [Text-to-SQL-Absicherung](<wowforever-discordbot-docs/Konzepte/Text-to-SQL-Absicherung.md>).
- **Export:** Führt Lua-Code aus einem fremden Repo aus, deshalb in einem Container ohne Netzwerk und mit schreibgeschütztem Dateisystem.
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
