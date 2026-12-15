---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/sql
  - thema/llm
  - meilenstein/m3
---

# ADR-030 Benötigte Stufe und Itemlevel getrennt nennen

**Kontext:** „Was wäre ein gutes Trinket für einen lvl 55 Warrior?“ lieferte im Live-Test Schmuckstücke für Stufe 35 bis 40. Der lokale Nachlauf mit der [[ADR-027 Spur pro Frage in agent_runs|Spur]] zeigte drei verschiedene SQL: einmal nach Stärke und Ausdauer sortiert, wo nur 8 von 200 Schmuckstücken Grundwerte haben, zweimal nach Itemlevel. Die Antwort schrieb „Stufe 40“ für `required_level` und „Gegenstandsstufe 90“ für `item_level`, ohne den Unterschied zu nennen. Die View `items` trennt beide Spalten sauber, der SQL-Prompt erklärte sie aber nur für Quests. Er behauptete ausserdem, Schaden und DPS fehlten in den Views, obwohl `item_stats` beides hat.

**Entscheidung:**
- SQL-Prompt: Nur wenn die Frage eine Spielerstufe oder Klasse nennt, gilt die Items-Regel. `required_level` ist die benötigte Stufe, `item_level` das Itemlevel, beide und `quest_required_level` stehen im Ergebnis. `item_stats` hat weder Stufen noch Platz.
- Die erste Fassung galt „bei Gegenständen“ allgemein, sagte „Nimm immer“ und nannte Schmuckstücke. Damit filterte das SQL bei „Welche Edelsteine findet man im Eisenvorkommen?“ in 3 von 5 Läufen zusätzlich nach „gem“ oder „Edelstein“ im Itemnamen, auf main und nur mit Commit 3 in keinem. Ein ausdrückliches Verbot von Gattungswörtern half nicht (1 von 5 bestanden), deshalb ist die Regel jetzt auf Stufen- und Klassenfragen begrenzt und nennt keine Itemgruppen. Auch so filterte das SQL in 3 von 5 Läufen nach „gem“.
- `run_sql` prüft deshalb jedes SQL mit `check_category_filters` aus [[sql_tools.py]]: Ein LIKE-Muster, das ohne `%` und ohne Rücksicht auf Gross- und Kleinschreibung genau gem, Edelstein, ore, Erz, Kraut, herb, Stoff oder cloth ist, wird abgelehnt, und der nächste Versuch bekommt den Grund. Teilstrings wie Linen Cloth oder Core bleiben erlaubt. Mehrzahlformen wie Edelsteine sind nicht gesperrt.
- Antwort-Prompt: immer „benötigt Stufe X“ und „Itemlevel Y“ in der Antwortsprache, nie nur „Stufe“. `required_level` 0 heisst ohne Stufenvoraussetzung. Bei Empfehlungen der Hinweis, dass Effekte wie Benutzen oder Anlegen nicht bewertet sind.
- `required_level` 0 ist fast immer echt: Bei 100 von 101 Schmuckstücken mit 0 haben Client und CMaNGOS ebenfalls 0 oder kennen das Item nicht. Begrenzt werden sie anders: 70 über die Mindeststufe der Belohnungsquest, 14 über eine Berufsfertigkeit, 16 PvP-Insignien über den Ehrenrang.
- Die View `items` bekommt `quest_required_level`, die niedrigste Mindeststufe der Quests, die das Item als Belohnung geben, weil eine Quest genügt. Für eine Spielerstufe gilt `coalesce(nullif(required_level, 0), quest_required_level, 0) <= Stufe`. Bei Stufe 55 fallen so Mal des Helden (Quest ab 60) und Onyxia-Talisman heraus, Mark of Tyranny (Quest ab 55) bleibt.
- `required_level` ist der grössere Wert aus Questie und Client. Einzige Abweichung war Arena Grand Master: Questie und CMaNGOS 0, der Client 50.
- Bei 0 sagt die Antwort wörtlich „benötigt keine Stufe“, nicht „setzt keine Stufe voraus“, und nennt Quest oder Berufsfertigkeit nur, wenn sie im Ergebnis stehen. Den Ehrenrang führt CMaNGOS (`requiredhonorrank`), er ist nicht eingelesen.
- Der veraltete Satz zu Schaden und DPS ist entfernt.

**Folgen:** Die Antwort auf eine Empfehlungsfrage ist eine ehrliche Liste bis zur genannten Stufe, keine Bewertung.

**Grenzen:**
- 31 Schmuckstücke mit 0 haben keine Belohnungsquest und bleiben für jede Stufe im Filter, darunter die PvP-Insignien.
- `required_level` aus CMaNGOS ist nicht eingelesen. Die Stichproben stimmten mit Questie überein.
- Eine echte Empfehlung nach Platz, Klasse und Gewichten braucht die Zauber-Effekte der Gegenstände. Das kommt separat.

Code: `src/wowbot/graph.py`, Tests in `tests/test_graph.py`
