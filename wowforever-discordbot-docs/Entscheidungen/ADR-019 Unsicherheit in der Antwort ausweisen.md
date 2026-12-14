---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/rag
  - thema/llm
---

# ADR-019 Unsicherheit in der Antwort ausweisen

**Kontext:** Der Bot kannte nur Antwort oder Absage. Stützten die Quellen eine Antwort nur teilweise oder widersprachen sie sich, klang die Antwort trotzdem sicher.

**Entscheidung:**
- [[GeneratedAnswer]] bekommt `confidence` (`high` oder `low`, Standard `high`) und `uncertain_about`. Der Prompt setzt `low`, wenn die Quellen die Antwort nur teilweise stützen, sich widersprechen oder eine andere Spielversion beschreiben.
- Bei `low` steht als erster Hinweis unter der Antwort ein Satz in der Sprache der Frage, mit dem Grund. Passt der Grund nicht zur Sprache der Antwort, steht der Hinweis ohne Grund.
- Eine Absage hat Vorrang. Ohne Kontext gibt es keine unsichere Antwort, sondern die Absage.

**Folgen:** Im Goldset erschien der Hinweis bei der Klassenfrage, deren Quellen keine Forever-Liste enthalten. Die Absagerate blieb bei 1,0.

**Grenzen:** Die Einschätzung stammt vom selben Modell, das die Antwort schreibt. Sie ersetzt keinen unabhängigen Grounding-Check.

Code: [[graph.py]], [[llm.py]]
