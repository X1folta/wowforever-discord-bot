---
tags:
  - typ/entscheidung
  - thema/llm
  - meilenstein/m1
---

# ADR-002 Haiku als Start-LLM

**Kontext:** Budget von 5 bis 20 pro Monat, die Aufgaben sind eher einfach.

**Entscheidung:** Claude Haiku 5.5 über die Anthropic-API, hinter einer austauschbaren Schnittstelle.

**Alternativen:** Gemini Flash-Lite (laut Drittquelle teurer), lokales Modell (auf einem kleinen VPS vermutlich zu langsam).

**Offen:** Vergleich mit einem lokalen Modell auf der 7900 XTX über das Goldset.

Code: [[AnthropicLLM]], [[Protocol-Schnittstellen]]
