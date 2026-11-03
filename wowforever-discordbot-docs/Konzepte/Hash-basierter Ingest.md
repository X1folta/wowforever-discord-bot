---
tags:
  - typ/konzept
  - schicht/ingest
---

# Hash-basierter Ingest

Jede Entität hat einen SHA-256 über ihre Suchtexte. Nur abweichende Hashes werden neu embeddet.

**Folgen:** Läufe sind fortsetzbar, spätere Läufe sind billig, und Löschungen werden erkannt.

Code: [[run.py]]. Faktenfelder sind bewusst nicht im Hash, siehe [[ADR-003 Suchtext und Fakten trennen]].
