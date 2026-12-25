---
tags:
  - typ/datei
  - schicht/eval
  - thema/tests
---

# Testsuite

669 Tests unter `tests/`. Ausführen mit `.venv/Scripts/python -m pytest -q`. Ohne API-Key, LLM und Suche laufen über Attrappen.

| Datei | Prüft |
|---|---|
| `test_documents.py` | Texte, Sprachen, Mischmarkierung, Auswahl seltener Tiere im Wiki-Lauf |
| `test_followup_previous.py` | gespeichertes Graph-Ergebnis mit Grenze, Nachfrage ohne neue Abfrage und Suche, `from_previous` nur mit gespeichertem Ergebnis, Antwortzeile mit `graph_result` |
| `test_graph.py`, `test_graph_route.py` | Routen, Absagen, Karte, Quellenstatus, SQL-Rückfall, nur ein Versuch nach Zeitlimit, Route `graph` mit Rückfall und zitierten Kantenquellen, Ablauf, Kopftext und Beschreibung im Analyse-Prompt für jedes Muster, Spur mit SQL-Versuchen und Graph-Status, Regeln zu Itemstufen und Spawnpunkten in den Prompts |
| `test_sql_tools.py` | Angriffe, erlaubte Abfragen, Limit, `NULLS LAST`, gesperrte Graph-Views |
| `test_names.py` | Apostroph-Varianten, gleiche Regel in Python und SQL, Umschreiben von `ILIKE` inklusive `NOT`, `ESCAPE` und Platzhaltern |
| `test_kg.py` | IDs, Beziehungen, Vertrauen, Vorrang, CHECK-Regeln gleich mit dem Code, `source_version` |
| `test_graph_ingest.py` | stabile IDs, Idempotenz, eine Kante pro Quelle, Vorrang, Pet-Werte, Quellversion, `kg_skipped` mit `missing_node` und `nameless_node`, `attackable_by`, keine Faktknoten |
| `test_kg_queries.py` | Muster mit Attrappen, Prüfung der Werte, Farmzonen nach Stück pro 100 Kills, Gleichstand nach Spawns, Farmorte eines Gegenstands selbst, Spawnpunkte von Vorkommen, `search_path` für den Schattengraphen |
| `test_factions.py` | Angreifbarkeit mit echten Zeilen aus dem Forever-Client, Loader |
| `test_mcp_server.py` | fünf Tools im selben Prozess, Herkunft und Owner pro Element, Limits, `find_path`, Richtungen von `quest_chain` |
| `test_links.py`, `test_cards.py` | Verlinkung, Questbox, Fakten, Geld |
| `test_gear_intent.py` | Gearfragen im Code: Klasse mit Kurzformen, Ort und Gear- oder Slotwort als Treffer, Werte-, Quest-, Pet- und Farmfragen als Nicht-Treffer, Nachfrage mit nur einer Klasse |
| `test_item_view.py` | Kartentext deutsch und englisch, keine Werte, Farbe der Qualität, Aufteilung an den Grenzen von Discord, Senden nur als View, Discord-Fehler ohne Abbruch |
| `test_messages.py`, `test_bot.py` | Aufteilung, Thread-Rückfall, Parameter `entitaet`, Anzeigename und Nachtrag des Owners, Prüfaufgaben aus der Drift, Modellwarnung einmal im Report-Kanal |
| `test_graph_update.py` | Statuswechsel der Graph-Updates, gleiche Liste wie der Trigger, Drift-Fälle, gleiche Tabellenliste in `db_dump.sh` und `db_update_graph.sh` |
| `test_graph_review.py` | Klick auf die Knöpfe mit nachgebauter Interaction, Kürzung langer Berichte, Bericht mit Rückschritten und Wiederholungen, Entscheidungen nur durch Admins, Knopf nach Neustart, Goldset innerhalb der Grenzen, `/datenstand`, Manifest passend zum Dump, `DB_NAME` für die CLI, feste Tabellenreihenfolge im Bericht |
| `test_corrections_graph.py` | Bestätigter Fakt mit Bezug kommt sofort in den Graphen, allgemeiner nicht |
| `test_goldset.py` | Graph-Fälle, Baseline derselben Version, Kostengrenze pro Lauf und Monat, Wiederholung eines Fehlschlags, Rückschritte ohne Baseline, Fehler in einem Fall |
| `test_workflows.py` | Actions auf Commit-SHA, `permissions` nur lesend, CI ohne Secrets und Goldset, gleiches Datenbank-Image wie Compose, kein torch in Image und CI, Deploy nur von Hand mit Prüfung vor der Bestätigung, nur die eigenen Secrets, keine Hosts oder Adressen |
| `test_ci_deploy.py` | Deploy-Skript für den CI-Schlüssel: nur 40 Hex-Zeichen, auch über `SSH_ORIGINAL_COMMAND`, kein Deploy, wenn `HEAD` nach dem Pull nicht passt. Braucht GNU bash und git, sonst übersprungen |
| `test_encoder.py` | Pooling, Normalisierung, Reihenfolge, Auffüllen und Token-Budget mit einer Attrappe, Wahl von DirectML oder CPU, Hashprüfung, Revisionswarnung, Laden eines Mini-Modells mit externen Daten aus einem Hub-Cache mit Symlinks (nur mit Symlinks, also in der CI). Mit `@pytest.mark.model` Tokenizer-IDs und Vektoren gegen das Fixture aus dem Torch-Weg, auch auf der CPU |
| `test_reembed.py` | Revisionsprüfung vor dem Ingest, Neueinbettung pro Schlüssel, alle Tabellen mit Vektoren, Entitäten-Ingest über den Encoder |
| `test_deploy_scripts.py` | Modellprüfung vor dem Neustart in `deploy.sh`, Warnung bei leerer `cm_class_armor` nach dem Login, `fetch_model.sh` ohne Eingriff in den laufenden Bot und mit `--local` ohne Docker, gleiche Tabellen in Wissens-Dump und Einspielen, Wahl des Interpreters in `local_update.sh` |
| `test_items.py` | Itemnamen nur als ganze Wörter, ohne Apostroph-Unterschiede |
| `test_claude_hooks.py` | Commits und Pushes abgelehnt, Docker-Änderungen mit Rückfrage, lesende Befehle frei, Daten-Heredocs frei, Heredocs für Shell und Python weiter geprüft |
| `test_versions.py` | Hash der CSVs unabhängig von der Reihenfolge, jeder Client-Abruf landet im Hash |
| weitere | Agent-Läufe mit Spur, Verwalter, Hooks, Rollen, Loader, Goldset-Auswertung |

## Datenbanktests
Mit `@pytest.mark.db` markiert, laufen gegen die lokale Datenbank aus `DATABASE_URL`: `test_kg_queries_db.py`, `test_sql_tools_db.py`, `test_mcp_server_db.py`, `test_graph_update_db.py`, `test_places_db.py` (Ortsauflösung mit eigenen Zonen und Gebieten), `test_items_db.py` (deutsche Itemnamen mit englischem Namen), `test_instance_gear_db.py` (Ausrüstung einer Zone mit Teilzone, eigenen NPCs, Items und Rüstungstypen, als Leserolle, dazu Itemkarten aus denselben Daten), `test_agent_runs_db.py` (Umzug der Budget-Absagen auf `over_budget`, zweimal ausgeführt). `OneConnection` in `conftest.py` ersetzt den Pool durch eine Verbindung. Sie prüfen SQL, das nur Postgres ausführen kann, etwa rekursive Ketten, die Leserolle und jede erlaubte Funktion im Text-to-SQL. Die View `object_spawns` läuft als temporäre View aus `schema.sql`, damit der Test vor dem Einspielen des Schemas funktioniert. Temporäre Tabellen verdecken die echten, jede Transaktion wird zurückgerollt. `test_graph_update_db.py` legt für Tausch, Prüfung und Rücknahme eigene Schemas an, statt `public` zu nutzen. Ohne Datenbank überspringt `tests/conftest.py` sie mit einem Hinweis.

```bash
pytest -m db          # nur Datenbanktests
pytest -m "not db"    # ohne
```

Ohne MCP-SDK überspringen sich die beiden MCP-Testdateien ebenfalls mit Hinweis.

Zwei DB-Tests in `test_sql_tools_db.py` prüfen Views gegen echte Spieldaten und tragen zusätzlich `@pytest.mark.gamedata`. Die [[ci.yml]] lässt sie aus und spielt vorher `tests/ci_seed.sql` ein, siehe [[ADR-038 CI und manuelles Deployment mit GitHub Actions]].

Grenze: Keine Tests gegen das echte Discord. Das ergänzt [[run_eval.py]] für den echten Graphen.
