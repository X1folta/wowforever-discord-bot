---
tags:
  - typ/entscheidung
  - schicht/discord
  - thema/async
---

# ADR-018 Schrittanzeige statt Token-Streaming

**Kontext:** Bei `/frag` stand bis zu zehn Sekunden nur „denkt nach“ im Kanal. Naheliegend wäre, die Antwort Token für Token zu streamen.

**Entscheidung:**
- `/frag` läuft mit `graph.astream` und zeigt den aktuellen Schritt: Frage verstehen, Ort prüfen, Datenbank abfragen, Suchen, Antwort schreiben. Erledigte Schritte bekommen ein Häkchen. Bis die Sprache feststeht, steht die Anzeige auf Deutsch und Englisch.
- Die Nachricht wird höchstens einmal pro Sekunde bearbeitet (`EditThrottle`), der letzte Stand wird immer geschrieben.
- Kein Token-Streaming der Antwort. Die Antwort kommt als strukturierte Ausgabe (`GeneratedAnswer`), und `messages.stream` liefert dabei nur rohe JSON-Fragmente. Das geparste Objekt gibt es erst am Ende. Den Text daraus vorab herauszuschneiden wäre fehleranfällig, und Links, Hinweise und Karte entstehen ohnehin erst danach.
- Streaming nur für `/frag`. Erwähnungen und Nachfragen im Thread bleiben bei Tippanzeige.

**Folgen:** Die Wartezeit ist erklärt, ohne die strukturierte Ausgabe aufzugeben. Discord-Rate-Limits sind durch die Drosselung nicht gefährdet.

**Grenzen:** Die gefühlte Wartezeit bis zum ersten Antwortwort bleibt gleich. Echtes Streaming wäre erst sinnvoll, wenn die Antwort als Freitext entsteht.

Code: `src/wowbot/bot/progress.py`, [[bot-main.py]]
Siehe [[Strukturierte Ausgaben]], [[Discord-Interaktionen]].
