# Deployment auf einem VPS

Der Bot läuft in Docker. Er baut nur ausgehende Verbindungen auf und braucht keine offenen Ports.

## Anforderungen

| Ressource | Mindestens | Warum |
|---|---|---|
| RAM | 4 GB | Bot rund 800 MB, Datenbank rund 200 MB, Rest als Cache für den Suchindex |
| Platte | 40 GB | Rund 9 GB belegt, dazu Platz für Updates und Sicherungen |
| Betriebssystem | Debian 12 oder 13, Ubuntu 24.04, x86_64 | Lokal nur auf x86_64 getestet |

## Erster Umzug

### 1. Auf dem PC: Daten sichern

In Git Bash im Projektordner:

```bash
scripts/db_dump.sh voll
```

### 2. Auf dem Server: einrichten

Als root per SSH anmelden. Läuft SSH nicht auf Port 22, vorher `export SSH_PORT=<Port>` setzen.

Das Repo ist privat, der Server braucht deshalb einen Schlüssel mit Lesezugriff:

```bash
apt-get update && apt-get install -y git
```

```bash
ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519 && cat /root/.ssh/id_ed25519.pub
```

Die ausgegebene Zeile auf GitHub unter [Settings, Deploy keys](https://github.com/X1folta/wowforever-discord-bot/settings/keys/new) eintragen, Schreibzugriff nicht aktivieren. Danach klonen und die Rückfrage zum Host mit `yes` bestätigen:

```bash
git clone git@github.com:X1folta/wowforever-discord-bot.git /opt/wowbot
```

```bash
bash /opt/wowbot/scripts/vps_setup.sh
```

### 3. Konfiguration anlegen

```bash
cd /opt/wowbot && cp .env.example .env && chmod 600 .env && nano .env
```

`DISCORD_TOKEN`, `DISCORD_GUILD_ID` und `ANTHROPIC_API_KEY` eintragen. Für `POSTGRES_PASSWORD` ein neues Passwort wählen, zum Beispiel aus `openssl rand -hex 24`. `REPORT_CHANNEL_ID` vom PC übernehmen, falls dort gesetzt. `DATABASE_URL` wird auf dem Server nicht gebraucht.

### 4. Vom PC: Dump hochladen

```bash
scp backups/wowbot-voll-DATUM.dump root@SERVER:/opt/wowbot/
```

### 5. Lokalen Bot stoppen

Sonst antworten zwei Bots auf jede Frage.

```bash
docker compose stop bot
```

### 6. Auf dem Server: einspielen und starten

```bash
cd /opt/wowbot && bash scripts/db_restore.sh wowbot-voll-DATUM.dump --ersetzen
```

```bash
bash scripts/deploy.sh
```

Beim ersten Start lädt der Bot das Modell (rund 4 GB), das dauert einige Minuten. Das Skript wartet auf den Login.

## Nach dem Umzug

Der Server führt ab jetzt Antworten, Feedback, Meldungen und Fakten. Einen vollen Dump nicht noch einmal einspielen, er würde sie überschreiben.

**Code-Update:** Lokal committen und pushen, dann auf dem Server:

```bash
cd /opt/wowbot && git pull && bash scripts/deploy.sh
```

**Wissens-Update:** Das Einbetten braucht die GPU und läuft auf dem PC. Danach:

```bash
scripts/db_dump.sh wissen
```

```bash
scp backups/wowbot-wissen-DATUM.dump root@SERVER:/opt/wowbot/
```

```bash
cd /opt/wowbot && bash scripts/db_update_knowledge.sh wowbot-wissen-DATUM.dump
```

Meldungen und Fakten bleiben dabei erhalten. Solange der Index neu gebaut wird, warten Anfragen an den Bot. Danach läuft `VACUUM (ANALYZE)` auf den ausgetauschten Tabellen, das Skript gibt die Dauer aus.

**Wissensgraph mit Code-Update:** Graph, Fraktionen und Client-Tabellen entstehen auf dem PC und kommen als Dump mit Manifest auf den Server. Dort landen sie zuerst in Schattentabellen, getauscht wird erst nach der Freigabe eines Admins im Discord, siehe ADR-032 und ADR-034 im Vault. `<server>` steht für deinen SSH-Zugang, etwa einen Eintrag in `~/.ssh/config`.

Auf dem PC, in Git Bash im Projektordner. Ein Befehl macht den ganzen lokalen Lauf: QuestieDB holen und exportieren, Ingest mit Embeddings, Client- und CMaNGOS-Daten, Graph und beide Dumps. Die Wiki-Schritte laufen wie bisher getrennt.

```bash
scripts/local_update.sh
```

Den Pfad zur QuestieDB-Kopie liest das Skript aus `QUESTIEDB_DIR` in der `.env`. Ein Pfad als Argument hat Vorrang, etwa `scripts/local_update.sh ../QuestieDB`.

Einzeln geht es mit `scripts/db_dump.sh wissen` und `scripts/db_dump.sh graph`. Jeder Dump bekommt ein Manifest `backups/wowbot-MODUS-DATUM.manifest.json` mit den Quellversionen aus `source_versions` und dem SHA-256 des Dumps. Der Graph-Dump gibt zusätzlich die Zeilen pro Tabelle aus.

```bash
scp backups/wowbot-wissen-DATUM.* backups/wowbot-graph-DATUM.* <server>:/opt/wowbot/
```

Auf dem Server, in `/opt/wowbot`:

0. Ganze Datenbank sichern, nach `backups/`:
   ```bash
   cd /opt/wowbot && bash scripts/db_dump.sh voll
   ```
1. Code holen, der laufende Bot bleibt unberührt:
   ```bash
   git pull
   ```
2. Wiki-Texte und Embeddings austauschen. Der alte Bot läuft weiter, Anfragen warten, solange der Index neu gebaut wird:
   ```bash
   bash scripts/db_update_knowledge.sh wowbot-wissen-DATUM.dump
   ```
3. Bot mit dem neuen Stand starten. `deploy.sh` baut das Image, der Bot spielt beim Start das Schema ein und trägt bei älteren Fakten den Anzeigenamen als Owner nach:
   ```bash
   bash scripts/deploy.sh
   ```
   Das muss vor Schritt 4 geschehen. Die Faktknoten im Schattengraphen übernehmen den Owner beim Einspielen aus `confirmed_facts`, ein späterer Nachtrag erreicht sie erst beim nächsten Update. Im Log steht danach, wie viele Namen nachgetragen wurden:
   ```bash
   docker compose logs bot | grep Anzeigenamen
   ```
4. Graph-Dump in die Schattentabellen `kg_next` einspielen und prüfen. Das Manifest muss neben dem Dump liegen. Das Skript bricht ab, wenn es fehlt, der SHA-256 nicht passt, schon ein Lauf offen ist, das Schema fehlt oder der Dump andere Tabellen enthält. Fehlt eine Client- oder Fraktionstabelle im Dump, etwa bei einem Dump von vor ADR-037, endet der Lauf als `failed`. Der laufende Graph bleibt unberührt:
   ```bash
   bash scripts/db_update_graph.sh wowbot-graph-DATUM.dump
   ```
   Die Ausgabe zeigt Zeilen, neue, gelöschte und geänderte Knoten und Kanten, Faktknoten und Drift.
5. Der Bot lässt das Goldset mit den Graph-Fällen gegen `kg_next` laufen und meldet den Lauf im Kanal aus `REPORT_CHANNEL_ID`: Quellversionen vorher und nachher, Zeilen, eine Warnung bei mehr als 5 % gelöschten Knoten oder Kanten, Fakten ohne Owner, Drift und Goldset mit Rückschritten. Ein Admin gibt per Knopf frei oder lehnt ab, eine Frist gibt es nicht. Die Freigabe tauscht in einer Transaktion und führt danach `VACUUM (ANALYZE)` aus. Unter der Meldung steht dann ein Knopf zum Zurücknehmen, er wirkt nur für den zuletzt angewendeten Lauf.
6. `/datenstand` zeigt Quellversionen, letzten Lauf und offene Prüfaufgaben. `/drift` listet Fakten, deren Daten sich geändert haben, entschieden wird mit `/fakt_behalten` oder `/fakt_entfernen`.

Die Kosten des Goldsets begrenzen `UPDATE_GOLDSET_RUN_USD` pro Lauf und `UPDATE_GOLDSET_MONTH_USD` pro Monat in der `.env`, ohne Eintrag gelten 0,02 und 0,20 USD. Ist die Monatsgrenze erreicht, kommt der Bericht ohne Goldset.

Bricht Schritt 4 ab, steht der Lauf auf `failed` und der laufende Graph ist unverändert. Bleibt ein Lauf auf `running` stehen, etwa nach einem abgebrochenen Skript, sperrt er weitere Läufe. Beenden mit:

```bash
docker compose run --rm --no-deps -T bot python -m wowbot.graph_update fail LAUF-ID "Abgebrochen"
```

Schritt 2 führt nach dem Einspielen `VACUUM (ANALYZE)` aus und gibt die Dauer aus, damit die erste Frage nicht auf kalte Seiten ohne Statistik trifft. Schlägt Schritt 2 fehl, bleibt der alte Stand stehen, er läuft in einer Transaktion. Zurück auf den Stand von Schritt 0 geht es mit `bash scripts/db_restore.sh backups/wowbot-voll-DATUM.dump --ersetzen`. Das ersetzt auch alles, was Nutzer seit der Sicherung geschrieben haben.

**Spielwerte und Dropchancen:** Ohne Embedding, deshalb direkt auf dem Server im laufenden Bot-Container. Ein erneuter Lauf ersetzt die alten Werte. In dieser Reihenfolge ausführen:

Rezepte, Mounts, Namen und Items aus dem Forever-Client kommen mit dem Graph-Dump, siehe ADR-037 im Vault. Ein Lauf von `client_world` oder `client_items` auf dem Server würde beim nächsten Graph-Update überschrieben.

Zähmbarkeit, Ruf, Lehrer, Itemwerte und Instanzen aus CMaNGOS, rund eine Minute:

```bash
cd /opt/wowbot && docker compose exec bot python -m wowbot.ingest.cmangos_world
```

Dropchancen mit Entzaubern und Angeln aus CMaNGOS, rund eine bis drei Minuten und kurz etwa 450 MB RAM:

```bash
cd /opt/wowbot && docker compose exec bot python -m wowbot.ingest.cmangos_loot
```

Beide CMaNGOS-Läufe laden den Dump (13 MB) jeweils neu. Der RAM-Bedarf von `cmangos_world` ist nicht gemessen, er liegt vermutlich in derselben Grössenordnung.

**Sicherung:** Einmal täglich die Nutzerdaten sichern und sieben Stände behalten. Mit `crontab -e` eintragen:

```text
0 4 * * * cd /opt/wowbot && bash scripts/db_dump.sh nutzer >/dev/null && ls -t backups/wowbot-nutzer-*.dump | tail -n +8 | xargs -r rm
```

Die Sicherung liegt auf demselben Server. Für den Schutz vor einem Serverausfall gelegentlich auf den PC kopieren.

**Logs:**

```bash
docker compose logs --tail 50 bot
```

**Letzte Fragen mit Route, Graph-Muster und SQL**, nur lesend, ohne Zahl die letzten 10:

```bash
cd /opt/wowbot && bash scripts/recent_runs.sh 20
```

## Discord-Rechte im Developer Portal

Der Bot liest Chat-Nachrichten und die Mitgliederliste. Im [Developer Portal](https://discord.com/developers/applications) unter Bot müssen deshalb **Message Content Intent** und **Server Members Intent** aktiviert sein. Fehlen sie, startet der Bot nicht.

## Discord-Server einrichten

Legt Kanäle und Rollen an und setzt das Profilbild. Läuft auf dem PC, kann wiederholt werden und braucht keinen Neustart des Bots. Der Knopf im Rollenkanal antwortet erst, wenn der aktuelle Stand deployt ist.

```bash
.venv/Scripts/python.exe scripts/setup_discord.py
```

Die Warcraft-3-Emojis lädt `scripts/upload_emojis.py` hoch, ebenfalls vom PC aus. Der Bot holt sie beim Start von Discord, auf dem Server liegen keine Bilder.

Fehlen dem Bot Rechte, gibt das Skript einen Link aus, über den du sie erteilst. Die ausgegebene `REPORT_CHANNEL_ID` trägst du in die `.env` auf dem Server ein. Ein neues Profilbild legst du als `assets/findus-avatar.png` ab und setzt es mit `--neues-bild`. Das Bild bleibt lokal und kommt nicht ins Repo. Server-Icon und Servername stellst du von Hand in den Servereinstellungen ein. Die Rolle `Gründervater` vergibst du ebenfalls von Hand.
