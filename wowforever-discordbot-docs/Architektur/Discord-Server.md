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

## Handbuch
Der Kanal `findus-handbuch` erklärt den Nutzern alle Funktionen. Der Text liegt in `scripts/setup_discord.py` und wird beim Lauf des Skripts aktualisiert.

## Rollen
Definiert in `src/wowbot/bot/roles.py`: 9 Klassen mit Farbe, Tank, Heiler und DPS sowie 12 Berufe. Die Klasse gilt als Main und ist auf eine begrenzt, weil Discord die Namensfarbe nach der obersten Rolle wählt und diese Reihenfolge für alle gleich ist. Nutzer wählen über einen dauerhaften Knopf, das persönliche Menü zeigt die eigenen Rollen vorausgewählt.

Die Rolle `Gründervater` vergibt nur ein Admin von Hand. Sie schaltet den privaten Bereich „Rat von Tirisfal“ frei, damit die Freunde auch in einer wachsenden Gilde einen eigenen Text- und Sprachkanal behalten.

## Lebendiger Bot
`src/wowbot/bot/fun.py` enthält `/wuerfeln`, die Statustexte, die alle 20 Minuten wechseln, und einen kurzen Spruch unter jeder Antwort im Stil der Warcraft-3-Arbeiter. Der Spruch hängt der Code an und nicht das Modell, deshalb bleiben Antwort, gespeicherter Text und Goldset unberührt.

## Chat
`src/wowbot/bot/main.py` wertet jede Nachricht in dieser Reihenfolge aus:

- **Item-Karten:** `[Name]` zeigt eine Karte in Seltenheitsfarbe, ein ähnlicher Name führt zu „Meinst du“, und ein Klick auf ✅ macht daraus die Karte, sonst bleibt er still. Der Name steht im Nachrichtentext, deshalb klappt das auch nach einem Neustart. Daten: Tabelle `client_items` aus dem Forever-Client (wago.tools, Branch `wowf`), die sich beim ersten Start füllt.
- **Nachfragen:** Im eigenen Thread schreibt `src/wowbot/followup.py` die Nachricht mit dem Verlauf zu einer eigenständigen Frage um und schickt sie durch den normalen Graphen. Das Thema des Verlaufs bleibt erhalten, etwa dass es um ein Jäger-Pet oder eine Fraktion geht, sonst wählt die Analyse für „Was sind seine Stats?“ die Suche statt [[Wissensgraph|des Graphen]]. Dank und Gespräche der Nutzer untereinander bleiben unbeantwortet. Fragt die Nachricht nur nach etwas aus dem letzten Graph-Ergebnis, etwa einem Rang, antwortet der Bot aus dem gespeicherten Ergebnis, siehe [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]].
- **Ansprache:** `@Findus` mit Text gilt als Frage, ohne Text kommt ein Spruch. Wer zu oft stupst, bekommt wie in Warcraft 3 genervte Antworten.
- **Mitreden:** `src/wowbot/bot/chat.py` reagiert selten und meist nur mit einem Emoji, mit Pausen pro Kanal.

## Verwalter
`src/wowbot/bot/steward.py` nimmt von Admins Aufträge in normaler Sprache an: Event, Umfrage, Ankündigung, Erinnerung, Verlies, Schaf, Murloc-Fluch und Freilassen. Das Modell wählt nur eine dieser festen Aktionen aus. Die Grenzen liegen im Code: Personen kommen nur aus echten Erwähnungen, ein Ping an alle nur aus dem Text des Admins, Strafen dauern höchstens 60 Minuten, und ausgeführt wird erst nach dem Klick der Person, die den Auftrag gab, oder eines Admins. Der Ablauf ist ein eigener Graph mit Freigabe, persistenten Buttons, Ablauf nach 5 Minuten und Rücknahme innerhalb von 30 Minuten, siehe [[Freigabe mit Interrupt]] und [[ADR-016 Verwalter als Graph mit Freigabe]].

Beim Murloc-Fluch sendet Findus den übersetzten Text per Webhook unter dem Namen der Person und löscht erst danach das Original. Nachrichten mit Anhängen bleiben stehen. Der Originaltext wird nirgends gespeichert.

Zeitlich begrenztes steht in `timed_actions`, damit ein Neustart niemanden im Verlies vergisst. Direkt im Bot statt über einen MCP-Server, weil der Bot die Discord-Verbindung schon hat und ein offener Werkzeugkasten genau die Grenzen aufweichen würde.

## Begrüssung
Neue Mitglieder begrüsst Findus in `lions-pride-inn` mit einer zufälligen Szene aus dem Gasthaus und einem Hinweis auf Rollen und Handbuch. Die eigene Begrüssung von Discord ist deshalb abgeschaltet.

## Emojis
`scripts/upload_emojis.py` lädt Warcraft-3-Icons einmalig zu Discord: Bot-Emojis für die sprechenden Einheiten und Reaktionen, Server-Emojis für den Chat. Der Bot lädt beim Start nur die Liste seiner Emojis. Fehlt sie, spricht er seine Sätze als reinen Text. `LINE_UNITS` in `src/wowbot/bot/chat.py` ordnet jedem Spruch seine Einheit zu.

## Components V2
`scripts/components_v2_check.py <kanal-id>` prüft vor der Umstellung der Itemkarten, ob Components V2 in Antwort-Threads funktionieren. Es geht wie `/frag` vor: Kopfzeile im Kanal, Thread daran, Text, eine Testkarte mit Container, Section, Trennern und Fusszeile, dann die Reaktionen 👍 und 👎 und eine Bearbeitung der Karte. Pro Schritt meldet es ok oder den Fehler von Discord. Läuft vom PC aus mit dem Token aus der `.env`, den Testthread löschst du danach von Hand. Die Testkarte baut das Skript mit [[item_view.py]], also genau so wie `/frag`.

Im Thread folgen die Itemkarten dem Antworttext, siehe [[ADR-044 Itemkarten ohne Classic-Werte]].

## Haiku des Tages
`src/wowbot/haiku.py` erzeugt pro Tag ein Haiku und speichert es in `daily_haikus`. Die Prüfung läuft halbstündlich statt zu einer festen Zeit, damit ein Neustart nichts verpasst und nichts doppelt postet.

## Bilder
Das Profilbild liegt nur lokal unter `assets/` und ist per `.gitignore` ausgeschlossen, weil Warcraft-Icons Blizzard gehören. Das Server-Icon und der Servername werden von Hand gesetzt, damit der Bot kein Recht zum Verwalten des Servers braucht.

Siehe [[Betrieb und Deployment]].
