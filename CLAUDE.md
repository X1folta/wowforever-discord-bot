Kontext
Ich baue für meinen Freundeskreis (5 bis 10 Leute) einen Discord-Server für World of Warcraft: Forever, die Classic+-Variante, die am 4. November 2026 startet (Vanilla-Basis, Stufe 60, neue Zonen und über 1000 neue Quests). Gleichzeitig soll daraus ein Portfolio-Projekt für meine Bewerbungen als AI Engineer werden. Ich bin Software Engineer mit Schwerpunkt GenAI/LLM, mein Stack: Python, LangGraph, PostgreSQL mit pgvector, Docker, GCP/GKE. RAG-Erfahrung habe ich bereits.

Ziel des Projekts
1. Discord-Server mit sinnvoller Kanal- und Rollenstruktur (Tank/Heiler/DPS, Berufe), Raid-Planung (z.B. Raid-Helper) und Anzeige, wer gerade spielt und wo (Discord-Aktivitätsstatus, optional CraftPresence-Addon).
2. Eigener Discord-Bot als GenAI-Wissensbot für WoW Forever:
   - Ingest: Daten regelmässig laden, Änderungen per Hash erkennen, Chunking pro Entität (Item, Quest, NPC), LLM-Extraktion in strukturiertes JSON und normale Postgres-Tabellen, Fliesstext zusätzlich als Embeddings in pgvector.
   - Query: Freunde fragen auf Deutsch oder Englisch, Quellen sind oft englisch. LLM übersetzt, normalisiert Itemnamen, klassifiziert den Intent und schreibt Nachfragen im Thread zu vollständigen Fragen um.
   - Routing per LangGraph: strukturierte Fragen per Text-to-SQL, offene Fragen per Hybrid-Suche (Vektor plus BM25) mit Reranking, gemischte an beides.
   - Antwort in der Sprache der Frage (Deutsch oder Englisch) mit Quellenlinks, klare Absage ohne Kontext, optionaler Grounding-Check. Gemischte deutsche und englische Daten werden in der Antwort ausgewiesen. Später kann jeder Nutzer eine feste Antwortsprache wählen.
   - Discord: Slash-Command /frag, sofort per Defer bestätigen (3-Sekunden-Limit), Antwort im Thread, 2000-Zeichen-Limit beachten, 👍/👎-Reaktionen als Feedback speichern.
3. Datenquellen für die Basislinie:
   - Questie-Datenbank (GPL): Quests, NPCs, Items, Objekte, Koordinaten, deutsche Übersetzungen.
   - CMaNGOS-Weltdatenbank (GPL-3.0): Questbelohnungen, XP, Questtexte, Loot-Tabellen.
   - Blizzard Game Data API, Namespace static-classic1x-{region}: offizielle, lokalisierte Itemdaten, aber bekanntermassen unzuverlässig. Forever-Namespace noch unklar.
   - Warcraft Wiki (CC BY-SA 4.0) über die MediaWiki-API, nicht per HTML-Scraping.
   - Wowhead wird nicht verwendet.
4. Datensammel-Addon für Forever-Inhalte, die in keiner Datenbank stehen: Questgeber, Ziele, Loot, Händler, NPC-Positionen über Spielereignisse. Addons haben keinen Netzwerkzugriff und schreiben nur in SavedVariables (beim Ausloggen oder /reload), daher braucht es ein Begleitprogramm, das die Datei liest und ans Backend schickt.
5. Validierung: Beobachtungen werden zu Fakten mit Konfidenz (mehrfach bestätigt gleich verlässlich), Widersprüche zu Wiki oder Basisdaten werden markiert, ein LLM gleicht widersprüchliche Quellen ab.
6. Evaluation fürs Portfolio: Goldset aus echten Fragen der Freunde, Retrieval-Recall@k, Faithfulness per LLM-as-Judge, Tracing (z.B. Langfuse), Kosten und Latenz pro Anfrage, Architekturdiagramm.

Offene Entscheidungen (bitte nicht annehmen, sondern mit mir klären)
- Hosting (lokal, VPS oder GCP) und LLM-Anbieter
- Lizenzwahl des Repos wegen GPL-Daten
- Reihenfolge der Umsetzung und Umfang des ersten Meilensteins

Arbeitsweise
- Antworte auf Hochdeutsch, direkt und knapp, ohne Wiederholungen.
- Triff keine Annahmen. Wenn etwas unklar ist oder nicht funktioniert, zuerst die Ursache verifizieren, dann ändern.
- Aktuelle Fakten zu WoW Forever, APIs und Lizenzen vor Verwendung nachschlagen, da sich vieles seit dem Launch ändern kann.
- Code-Kommentare kurz und sachlich, wie ein Entwickler sie schreibt, möglichst maximal zwei Zeilen.
- Keine Gedankenstriche in Dokumentationstexten.

Start
Schlag mir zuerst eine Projektstruktur mit Meilensteinen vor (MVP zuerst: Discord-Server plus Bot mit Basis-RAG auf Questie-Daten), stell mir dann die nötigen Fragen zu den offenen Entscheidungen und warte auf meine Antworten, bevor du Code schreibst.