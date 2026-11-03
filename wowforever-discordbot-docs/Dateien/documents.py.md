---
tags:
  - typ/datei
  - schicht/ingest
  - thema/rag
  - meilenstein/m1
code: "src/wowbot/ingest/documents.py"
---

# documents.py

Baut aus Rohzeilen durchsuchbare Texte pro Sprache.

- Klassen: [[Document]], [[Catalog]], [[_Renderer]]
- Funktionen: `build_document`, `zone_label`, `_quest`, `_npc`, `_item`, `_object`

Besonderheiten:
- Verweise werden zu Namen aufgelöst, deutsch mit Rückfall auf Englisch.
- `mixed_de` markiert gemischte Texte, das erzeugt den Hinweis in der Antwort.
- Starter werden nach NPC, Objekt und Gegenstand getrennt, siehe [[Fehler und Lehren]].
- `INTERNAL_NAME` filtert Platzhalter wie `[DNT]`.

Änderungen hier ändern den Hash und lösen Neu-Embedding aus, siehe [[ADR-003 Suchtext und Fakten trennen]].
