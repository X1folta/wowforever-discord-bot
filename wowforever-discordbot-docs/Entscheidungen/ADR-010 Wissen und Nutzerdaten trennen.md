---
tags:
  - typ/entscheidung
  - schicht/betrieb
  - schicht/daten
---

# ADR-010 Wissen und Nutzerdaten trennen

**Kontext:** Eingebettet wird auf dem PC mit GPU, der Bot läuft auf einem VPS. Ein normales Zurückspielen würde dort Antworten, Meldungen und bestätigte Fakten überschreiben.

**Entscheidung:** Spieldaten und Nutzerdaten haben getrennte Wege. Der PC führt die Spieldaten, der Server die Nutzerdaten. Updates tauschen nur `entities`, `chunks`, `wiki_links`, `zones` und `areas` in einer Transaktion aus.

**Folge:** Während des Tauschs warten Anfragen, weil der Index am Stück neu gebaut wird. Dafür bleibt bei einem Fehler der alte Stand erhalten.

Siehe [[Betrieb und Deployment]].
