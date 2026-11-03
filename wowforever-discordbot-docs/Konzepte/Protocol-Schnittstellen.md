---
tags:
  - typ/konzept
  - thema/tests
---

# Protocol-Schnittstellen

`typing.Protocol` beschreibt, welche Methoden eine Abhängigkeit braucht, ohne Vererbung. [[graph.py]] kennt deshalb nur `LLM`, `Searcher`, `Linker`, `Carder` und `SqlExecutor`.

**Nutzen:** Die [[Testsuite]] nutzt einfache Attrappen, und ein lokales Modell passt ohne Änderung am Graphen.
