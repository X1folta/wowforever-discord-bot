---
tags:
  - typ/entscheidung
  - schicht/daten
  - thema/graph
  - meilenstein/m5
---

# ADR-020 Quellenvorrang und Herkunft pro Zeile

Erweitert [[ADR-004 Wiki-Seiten nach Version wählen]], das nur die Wahl der Wiki-Seite regelt.

**Kontext:** Für den [[Wissensgraph]] liefern mehrere Quellen dieselbe Sache: Questie, der Forever-Client, CMaNGOS, das Wiki und von Admins bestätigte Fakten. Ohne feste Regel entscheidet die Reihenfolge im Code, welcher Name oder Wert gilt, und niemand sieht später, woher eine Angabe stammt.

**Entscheidung:**
- Vorrang bei Knoten: bestätigter Fakt, Client, Questie, CMaNGOS, Wiki. So steht es als `SOURCE_PRIORITY` in [[kg.py]]. Der Name der Quelle mit Vorrang gilt, abweichende Namen bleiben unter `other_names`.
- Kanten werden nie zusammengelegt. Dieselbe Kante aus zwei Quellen steht zweimal da, siehe [[Herkunft und Vertrauen]].
- Jede Zeile trägt `source`, `trust` (`confirmed`, `game_data`, `wiki`, `derived`), `updated_at` und `source_version`. Die Version kommt nur aus der Quelle selbst: der Questie-Commit aus `entities.source_commit`, der feste Commit des CMaNGOS-Dumps (per Git-Hash gegen GitHub geprüft). Client, Questie-Zonen, Questbelohnungen und bestätigte Fakten haben keine Version, das Feld bleibt leer, und die Ingest-Zusammenfassung zählt diese Zeilen.
- Bestätigte Fakten mit `entity_id` werden Knoten `fact:<id>` mit einer Kante `describes` zur Entität. Fakten ohne Bezug bleiben ausserhalb des Graphen. Seit [[ADR-032 Graph lokal bauen und auf dem Server freigeben]] baut sie nicht mehr der Graph-Ingest, sondern der Server beim Einspielen.
- Kanten mit fehlendem Endpunkt verschwinden nicht still, sie stehen mit Grund in `kg_skipped`.

**Feldweise Regeln, die bleiben:** Wo der Code heute schon pro Feld entscheidet, gilt das weiter und geht dem allgemeinen Vorrang vor.
- Erfahrung und Ruf: QuestieDB ist der Hauptwert, das Wiki füllt nur Lücken, ein Widerspruch wird angezeigt ([[ADR-004 Wiki-Seiten nach Version wählen]]).
- Dropchancen kommen nur aus CMaNGOS mit Classic-Hinweis ([[ADR-011 Dropchancen aus CMaNGOS]]).
- Rezepte und Namen aus dem Client, Zähmbarkeit, Lehrer und Itemwerte aus CMaNGOS ([[ADR-012 Spielwerte aus Client und CMaNGOS]]).
- Pet-Werte im Graphen stammen aus CMaNGOS und tragen den Hinweis „Classic-Daten, Forever kann abweichen“.

**Folgen:** Die Antworten aus dem Graphen nennen die Quellen der benutzten Kanten. Der [[Knowledge-MCP-Server]] gibt Herkunft und Version pro Element zurück. Eine spätere Prüfung von Widersprüchen kann direkt auf doppelte Kanten aus verschiedenen Quellen aufsetzen.

**Grenzen:** Ohne Build-Nummer vom Client bleibt offen, welcher Forever-Build eine Client-Zeile geliefert hat.

Code: [[kg.py]], [[ingest-graph.py]], [[schema.sql]]
