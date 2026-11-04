---
tags:
  - typ/ablauf
  - schicht/betrieb
  - schicht/discord
---

# Discord-Server

Der Aufbau liegt als Code vor, damit er wiederholbar und nachvollziehbar bleibt.

## Einrichtung
`scripts/setup_discord.py` legt Rollen und Kanäle an, setzt das Profilbild und postet Willkommenstext und Rollenknopf. Das Skript nutzt nur die REST-API und braucht keinen zweiten Login neben dem laufenden Bot. Beim erneuten Lauf passt es Vorhandenes an, statt es doppelt anzulegen. Bestehende Kanäle werden umbenannt, nichts wird gelöscht.

## Rollen
Definiert in `src/wowbot/bot/roles.py`: 9 Klassen mit Farbe, Tank, Heiler und DPS sowie 12 Berufe. Die Klasse gilt als Main und ist auf eine begrenzt, weil Discord die Namensfarbe nach der obersten Rolle wählt und diese Reihenfolge für alle gleich ist. Nutzer wählen über einen dauerhaften Knopf, das persönliche Menü zeigt die eigenen Rollen vorausgewählt.

Die Rolle `Gründervater` vergibt nur ein Admin von Hand. Sie schaltet den privaten Bereich „Rat von Tirisfal“ frei, damit die Freunde auch in einer wachsenden Gilde einen eigenen Text- und Sprachkanal behalten.

## Lebendiger Bot
`src/wowbot/bot/fun.py` enthält `/wuerfeln`, die Statustexte, die alle 20 Minuten wechseln, und einen kurzen Spruch unter jeder Antwort im Stil der Warcraft-3-Arbeiter. Der Spruch hängt der Code an und nicht das Modell, deshalb bleiben Antwort, gespeicherter Text und Goldset unberührt.

## Bilder
Das Profilbild liegt nur lokal unter `assets/` und ist per `.gitignore` ausgeschlossen, weil Warcraft-Icons Blizzard gehören. Das Server-Icon und der Servername werden von Hand gesetzt, damit der Bot kein Recht zum Verwalten des Servers braucht.

Siehe [[Betrieb und Deployment]].
