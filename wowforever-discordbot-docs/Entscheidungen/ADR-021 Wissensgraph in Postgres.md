---
tags:
  - typ/entscheidung
  - schicht/daten
  - thema/graph
  - thema/sql
  - meilenstein/m5
---

# ADR-021 Wissensgraph in Postgres

**Kontext:** Fragen über mehrere Schritte, etwa eine Questreihe, die Herkunft der Materialien eines Rezepts oder der Vergleich eines Tiers mit seiner Familie, lassen sich mit Text-to-SQL auf den Views kaum sicher beantworten. Die Beziehungen lagen verstreut in `entities.data`, in CMaNGOS-Tabellen und im Client.

**Entscheidung:** Ein [[Wissensgraph]] aus zwei Tabellen in derselben Datenbank, `kg_nodes` und `kg_edges`, statt einer eigenen Graphdatenbank.
- Stabile IDs aus den Spiel-IDs, etwa `npc:10200`. Feste Listen für Knotentypen und Beziehungen in [[kg.py]], gleich gehalten mit den CHECK-Regeln in [[schema.sql]] durch einen Test.
- Der Ingest in [[ingest-graph.py]] baut den Graphen komplett im Speicher, vergleicht ihn mit dem Bestand und schreibt nur geänderte Zeilen. Ein zweiter Lauf ändert nichts.
- Rekursion mit `WITH RECURSIVE` und der `CYCLE`-Klausel von Postgres, mit Tiefenlimit.
- Lesen nur über Views in `bot_read` mit der Leserolle. Text-to-SQL sieht die Graph-Views nicht.

**Folgen:** Keine neue Infrastruktur, gleiche Sicherung, gleiche Rolle, gleiche Deploy-Wege. Stand nach dem ersten Lauf: 53.011 Knoten und 882.068 Kanten, 55,6 s beim ersten, rund 20 s bei jedem weiteren Lauf ohne Änderung. 1610 Kanten mit fehlendem Endpunkt stehen in `kg_skipped`.

**Messung:** Der Primärschlüssel `(src, rel, dst, source)` dient als Index für ausgehende Kanten, `kg_edges_dst (dst, rel)` für eingehende. Die 286 Drops von Rak'shiri kommen per Index-Scan in 4,3 ms, eingehende Kanten per Bitmap-Scan in 0,19 ms.

**Grenzen:** Breite Suchen über Knoten mit sehr vielen Kanten, etwa Zonen, brauchen Obergrenzen im Code. Gewichtete kürzeste Wege bietet Postgres nicht ohne Erweiterung, `find_path` zählt deshalb nur Schritte.

Code: [[kg.py]], [[ingest-graph.py]], [[kg_queries.py]], [[schema.sql]]
