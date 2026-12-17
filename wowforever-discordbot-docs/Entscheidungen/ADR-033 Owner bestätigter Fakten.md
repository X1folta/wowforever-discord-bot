---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
---

# ADR-033 Owner bestätigter Fakten

**Kontext:** Faktknoten im [[Wissensgraph]] trugen nur `source` und `trust`. Wer einen Fakt bestätigt hat, stand allein als Discord-ID in `confirmed_facts.author_id`. Über den [[Knowledge-MCP-Server]] soll sichtbar sein, wer für einen Fakt einsteht, ohne interne IDs herauszugeben.

**Entscheidung:**
- `/bestaetigen` und `/korrektur` speichern den Anzeigenamen des Admins in `confirmed_facts.author_name`. Die Discord-ID bleibt intern.
- Faktknoten und ihre Kanten `describes` tragen ihn als `owner` in `props`. Sie entstehen auf dem Server, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]].
- Der MCP-Server liefert `owner` auf jedem Knoten und jeder Kante neben `source`, `source_version`, `updated_at` und `trust`. Ohne Owner ist das Feld leer.
- Ältere Fakten ohne Namen trägt der Bot beim Start einmal nach, indem er die Guild nach dem Mitglied fragt. Hat jemand die Guild verlassen, bleibt der Name leer und das Log nennt die Zahl.

**Folgen:**
- Der Anzeigename ist der Stand beim Bestätigen. Spätere Umbenennungen ziehen nicht nach.
- Die Spalte wird mit `ADD COLUMN IF NOT EXISTS` ergänzt und ist für bestehende Zeilen leer, bis der Nachtrag läuft.
