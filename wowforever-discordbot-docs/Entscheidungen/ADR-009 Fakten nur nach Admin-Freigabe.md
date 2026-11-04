---
tags:
  - typ/entscheidung
  - thema/sicherheit
  - thema/llm
  - meilenstein/m2
---

# ADR-009 Fakten nur nach Admin-Freigabe

**Kontext:** Wiki-Text beschreibt oft Retail, und Forever-Daten fehlen. Der Nutzer wollte Antworten selbst bestätigen können, und mehrere Meldungen sollen nur noch eine Bestätigung brauchen.

**Entscheidung:** Jeder darf melden. Erst die Entscheidung eines Admins macht daraus einen Fakt. Auch viele Meldungen ändern allein nichts an den Antworten.

**Grund:** Meldungen sind fremder Text. Ohne Freigabe wäre das ein Weg, falsche Aussagen oder Anweisungen in den Prompt zu bringen.

**Offen:** Die Schwelle von 0.80 für gleiche Meldungen ist nicht kalibriert. Solange es wenige Fakten gibt, sieht das Modell bei jeder Frage alle, ab 15 nur die passendsten.

Code: [[corrections.py]], [[commands.py]]
