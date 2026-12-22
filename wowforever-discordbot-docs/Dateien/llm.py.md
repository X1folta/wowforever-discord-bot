---
tags:
  - typ/datei
  - schicht/abfrage
  - thema/llm
  - meilenstein/m1
  - meilenstein/m2
code: "src/wowbot/llm.py"
---

# llm.py

LLM-Aufrufe hinter einer kleinen Schnittstelle.

- Ausgabeformate: [[QuestionAnalysis]], [[GraphQuery]], [[SqlPlan]], [[GeneratedAnswer]]
- `FollowUp`: umgeschriebene Nachfrage, mit `from_previous`, wenn das letzte Graph-Ergebnis reicht, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]]
- Ergebnis: [[Completion]]
- Implementierung: [[AnthropicLLM]]
- Schnittstelle: `LLM`, siehe [[Protocol-Schnittstellen]]

Siehe [[Strukturierte Ausgaben]] und [[ADR-002 Haiku als Start-LLM]].
