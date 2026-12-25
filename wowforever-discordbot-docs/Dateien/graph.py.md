---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/llm
  - thema/rag
  - meilenstein/m1
  - meilenstein/m2
code: "src/wowbot/graph.py"
---

# graph.py

Herz der Abfrage, siehe [[Abfrage-Ablauf]] und [[LangGraph-Zustandsgraph]].

- Zustand: [[QueryState]]
- Schnittstellen: `Searcher`, `Linker`, `Carder`, `SqlExecutor`, siehe [[Protocol-Schnittstellen]]
- Knoten in `build_graph`: `analyze`, `resolve_places`, `run_sql`, `run_graph`, `use_previous`, `retrieve`, `generate`, `refuse`
- `use_previous`: Nachfrage mit `previous` im Zustand, nimmt das gespeicherte Ergebnis als `graph_result` und geht direkt zu `generate`, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]]
- Router: `after_analyze`, `after_places`, `after_sql`, `after_graph`, `after_retrieve`
- `analyze` setzt ein Muster aus `ZONE_PATTERNS` ohne genannten Ort auf die Route `sql` zurück. Sonst sagte der Bot bei „Was wäre ein gutes Trinket für einen lvl 55 Warrior?“ ab, weil `instance_gear` eine Zone braucht. Ein Satz dazu im Analyse-Prompt schickte pack-13 („Wie schnell ist ein episches Reittier und was kostet es?“) in 3 von 5 Läufen an die Suche statt an SQL, deshalb regelt es nur der Code
- `run_graph`: führt eine [[GraphQuery]] über den [[GraphRunner]] aus. Ungültige Werte, Fehler und leere Ergebnisse führen auf die bisherigen Routen zurück, siehe [[ADR-022 Feste Graph-Muster statt freier Abfragen]]. `GRAPH_HEADER` beschreibt pro Muster die Felder für das Modell.
- `ANALYZE_SYSTEM` nennt jedes Muster aus [[GraphQuery]] auf einer eigenen Zeile mit Anwendungsfall und Abgrenzung zu sql. Die Fraktion gilt für `item_sources` und `material_sources`. Farmfragen gehen nur mit genanntem Gegenstand an `item_sources`, Ruf farmen bleibt sql. Der Kopftext der Farmmuster gibt den Erklärsatz für Stück pro 100 Kills und den Stufenbereich der Mobs vor. `compare_to_family` greift nur bei Werten eines mit Namen genannten Tiers oder NPCs, auch ohne das Wort Pet. Ohne Namen bleiben Pet-Fragen bei sql, ein NPC ohne Tierwerte ergibt ein leeres Ergebnis und damit die Suche. `instance_gear` steht mit Absicht nicht im Prompt, die Wahl trifft [[gear_intent.py]] in `analyze`, siehe [[ADR-045 Gearfragen im Code erkennen]]. Wählt das Modell das Muster selbst, geht die Frage an sql. Grund: Eine Zeile dafür schickte graph-04 („Was sind seine Stats“ nach einer Frage zum Jäger-Pet in Winterspring) an die Suche, ein abgrenzender Satz danach pack-11 und syn-07, siehe [[ADR-042 Ausrüstung einer Instanz als festes Muster]]. Der Kopftext verlangt pro abweichendem Rüstungstyp eine eigene Zeile und verbietet Wertungen wie Best in Slot, siehe [[ADR-042 Ausrüstung einer Instanz als festes Muster]]. Ein unbekannter Ort führt wie bei `zone_quests` zur Absage.
- `run_sql` holt mit `items` (Protokoll `ItemNames`, im Bot [[items.py]]) die englischen Namen deutscher Items aus der Frage und gibt sie dem SQL-Prompt mit.
- Hilfen: `format_context`, `format_notes`, `small_text`, `_readable_places`

Regeln, die im Code statt im Prompt liegen:
- Ohne belegte Quelle wird abgesagt.
- Karte nur, wenn die wichtigste Quelle eine Quest ist.
- `SQL_SYSTEM` und `ANSWER_SYSTEM` trennen bei Gegenständen benötigte Stufe und Itemlevel, siehe [[ADR-030 Benötigte Stufe und Itemlevel getrennt nennen]].
- `run_trace` fasst Route, Graph-Muster mit Parametern und Status sowie jeden SQL-Versuch mit Zeilenzahl oder Fehler zusammen, siehe [[ADR-027 Spur pro Frage in agent_runs]].
- Scheitert SQL in drei Versuchen, bleibt die Suche als zweiter Weg. Nach einem Zeitlimit (`QueryCanceled`) gibt es nur noch einen Versuch, im Log steht dann „SQL zu langsam“.
- Eine Antwort aus dem Graphen nennt die Quellen der benutzten Kanten, in der Sprache der Frage. Ohne zitiertes Graph-Ergebnis gilt sie als unbelegt. Ein zitiertes `sql:result` zählt nur dann als Graph-Ergebnis, wenn kein SQL versucht wurde, auch kein gescheiterter Versuch, und ein Graph-Ergebnis im Kontext steht (`graph_cited`). Das Modell verwechselt die beiden IDs teils. Graph und SQL laufen nie im selben Durchgang, es gibt also höchstens ein Graph-Ergebnis.
- `ANSWER_SYSTEM` verbietet gebeugte Zonennamen: „Zone: Verwüstete Lande“ oder ein Listenpunkt statt „in den Verwüsteten Landen“. Eine Grammatik-Tabelle für deutsche Zonen gibt es bewusst nicht. Farmantworten beginnen nach dem Kopftext mit „**Gegenstand** farmst du hier:“ und gleich der Liste, weil das Modell im Goldset trotz der Regel den Einleitungssatz „in den Verwüsteten Landen“ schrieb. Leere farm_zones, etwa bei Erzen, sind laut Kopftext keine Absage, die Antwort nennt dann die Vorkommen.
- `SOURCES_HEADER` lässt den Rang einer Farmzone aus `rank` lesen statt abzählen, siehe [[kg_queries.py]].
- `ANSWER_SYSTEM` verlangt für genannte Gegenstände `item_ids`, damit Karten entstehen. Itemnamen stehen ungebeugt und nie als Satzsubjekt, mehrere als Liste. Effekte und Set-Boni nennt die Antwort nicht, Wertungen wie Best in Slot, Meta oder „das beste“ sind verboten. Fragen nach einem guten oder dem besten Gegenstand sind trotzdem keine Absage: Die Antwort nennt passende Kandidaten, die Wahl bleibt beim Spieler, siehe [[ADR-044 Itemkarten ohne Classic-Werte]]. Der frühere Pflichtsatz zu fehlenden Effekten aus [[ADR-030 Benötigte Stufe und Itemlevel getrennt nennen]] entfällt.
- `ANSWER_SYSTEM` nennt ein Tier nur zähmbar, wenn `tameable` true ist. NULL heisst „nicht in meinen Daten“, nie aus Familie oder Name abgeleitet. `tameable` kommt aus CMaNGOS und fehlt bei allen Forever-Tieren.
