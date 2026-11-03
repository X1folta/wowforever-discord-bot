---
tags:
  - typ/konzept
  - schicht/discord
  - thema/async
---

# Discord-Interaktionen

- **Defer:** Discord erwartet innerhalb von 3 Sekunden eine Reaktion, darum zuerst `defer`, danach `followup`.
- **Grenzen:** 2000 Zeichen pro Nachricht, siehe [[bot-messages.py]].
- **Guild-Sync:** Commands wirken sofort, wenn sie für einen Server synchronisiert werden.
- **Followup:** Diese Nachrichten kennen ihren Server nicht, siehe [[Fehler und Lehren]].
- **Feedback:** Raw-Events erfassen Reaktionen auch für nicht gecachte Nachrichten.

Code: [[bot-main.py]]
