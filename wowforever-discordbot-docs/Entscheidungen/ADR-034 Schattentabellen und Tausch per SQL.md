---
tags:
  - typ/entscheidung
  - schicht/betrieb
  - thema/graph
  - thema/sql
  - meilenstein/m5
---

# ADR-034 Schattentabellen und Tausch per SQL

**Kontext:** Bisher spielte `db_update_graph.sh` den Graph-Dump direkt in die laufenden Tabellen. Prüfen liess sich der neue Stand erst, wenn der Bot ihn schon nutzte, und zurück ging es nur über eine volle Sicherung. Nach [[ADR-032 Graph lokal bauen und auf dem Server freigeben]] soll ein Admin den neuen Stand vor dem Tausch sehen und freigeben.

**Entscheidung:**
- Drei Schemas neben `public`: `kg_next` nimmt den Dump auf, `kg_prev` hält den Stand vor dem letzten Tausch, `bot_next` zeigt `kg_next` über dieselben Views wie `bot_read` für die Leserolle.
- `kg_next` wird pro Lauf neu angelegt, jede Tabelle mit `LIKE public.<tabelle> INCLUDING ALL`, also mit denselben Spalten, Prüfungen und Indizes.
- Getauscht werden `kg_nodes`, `kg_edges`, `kg_skipped`, `client_faction_templates` und `client_factions` gemeinsam, seit [[ADR-037 Client-Tabellen im Graph-Dump]] auch die Client-Tabellen.
- Die Faktknoten entstehen in `kg_next` aus der `confirmed_facts` des Servers mit dem Anzeigenamen als `owner`, siehe [[ADR-033 Owner bestätigter Fakten]]. Wie zuvor im Graph-Ingest bekommt jeder aktive Fakt mit Bezug einen Knoten, die Kante `describes` nur bei vorhandenem Ziel, sonst eine Zeile in `kg_skipped`.
- Vergleich alt gegen neu als SQL, ohne Faktknoten: Zeilen, neu, gelöscht und inhaltlich geändert pro Tabelle, eine neue `source_version` allein zählt nicht. Mehr als 5 % gelöschte Knoten oder Kanten werden im Bericht markiert, die Entscheidung bleibt beim Admin. Ein leerer Schattengraph beendet den Lauf mit `failed`.
- Freigabe: `held` wird `approved`, dann in einer Transaktion `public` nach `kg_prev` kopieren, `public` leeren und aus `kg_next` füllen, Status `applied`. Scheitert der Tausch, bleibt `public` unverändert und der Lauf wird `failed`. Danach `VACUUM (ANALYZE)` ausserhalb der Transaktion und `kg_next` wird gelöscht.
- Zurücknehmen kopiert `kg_prev` nach `public`, nur für den zuletzt angewendeten Lauf, weil `kg_prev` nur dessen Vorstand hält.

**Folgen:**
- Während des Tauschs warten Bot-Anfragen auf die Sperre, wie beim bisherigen Skript.
- Auf dem Server liegen bis zu drei Kopien des Graphen: live, `kg_prev` und während eines Laufs `kg_next`.
- Ein Fakt, den ein Admin zwischen zwei Updates bestätigt, kommt mit Kante und `owner` sofort in den laufenden Graphen, mit denselben Befehlen wie beim Update (`fact_graph_statements`). Das nächste Update baut ihn regulär mit. Eine Rücknahme wirkt ebenso sofort, siehe [[ADR-035 Drift bestätigter Fakten]].
- Die Funktionen nehmen die Schemanamen als Parameter, die Datenbanktests arbeiten so mit eigenen Schemas und lassen den echten Graphen unberührt.

Code: `src/wowbot/graph_update.py`, Tests in `tests/test_graph_update_db.py`
