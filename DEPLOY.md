# Deployment auf einem VPS

Der Bot läuft in Docker. Er baut nur ausgehende Verbindungen auf und braucht keine offenen Ports.

## Anforderungen

| Ressource | Mindestens | Warum |
|---|---|---|
| RAM | 4 GB | Bot gemessen 1,75 GB, vor allem das Modell bge-m3, Datenbank rund 200 MB, Rest als Cache für den Suchindex |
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
scp backups/wowbot-voll-DATUM.dump <server>:/opt/wowbot/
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

Das Modell bge-m3 (rund 2.3 GB) ins Volume `model_cache` laden, nach `/models/bge-m3/<Revision>`. Der Bot lädt beim Start nur von dort:

```bash
bash scripts/fetch_model.sh
```

```bash
bash scripts/deploy.sh
```

Das Skript prüft vor dem Neustart, ob das Modell im Volume liegt, und wartet danach auf den Login.

## Nach dem Umzug

Der Server führt ab jetzt Antworten, Feedback, Meldungen und Fakten. Einen vollen Dump nicht noch einmal einspielen, er würde sie überschreiben.

**Code-Update:** Lokal committen und pushen, dann auf dem Server:

```bash
cd /opt/wowbot && git pull && bash scripts/deploy.sh
```

Bringt der neue Code eine neue `cm_`-Tabelle, etwa `cm_class_armor` für die Ausrüstung einer Instanz, direkt danach einmal die CMaNGOS-Spielwerte laden. Die `cm_`-Tabellen kommen nicht mit dem Graph-Dump, der Bot legt sie beim Start nur leer an. `deploy.sh` warnt, wenn `cm_class_armor` leer ist:

```bash
cd /opt/wowbot && docker compose exec bot python -m wowbot.ingest.cmangos_world
```

Oder ohne Anmeldung auf dem Server über GitHub Actions, siehe [Deployment über GitHub Actions](#deployment-über-github-actions).

Fehlt bge-m3 in der Revision des neuen Codes im Volume, bricht `deploy.sh` vor dem Neustart ab und der alte Bot läuft weiter. Dann zuerst `bash scripts/fetch_model.sh`.

**Umgebung auf dem PC:** Eine venv `.venv` für alles. Unter Windows bringt `onnxruntime-directml` die GPU mit, eine zweite venv ist nicht nötig:

```bash
.venv/Scripts/python.exe -m pip install -e ".[dev,mcp]"
```

`local_update.sh` nimmt `PYTHON`, sonst das aktive venv aus `VIRTUAL_ENV`, sonst `.venv`.

Das Modell für die venv lädt `bash scripts/fetch_model.sh --local`, nach `~/.cache/huggingface/bge-m3/<Revision>` oder unter `HF_HOME`.

**Wissens-Update:** Das Einbetten braucht die GPU und läuft auf dem PC. Danach:

```bash
scripts/db_dump.sh wissen
```

```bash
scp backups/wowbot-wissen-DATUM.dump <server>:/opt/wowbot/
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
   Das muss vor Schritt 4 geschehen. Die Schattentabellen übernehmen die CHECK-Regeln der laufenden Tabellen, ein Dump mit neuen Werten wie dem Grund `nameless_node` in `kg_skipped` braucht deshalb zuerst das neue Schema. Die Faktknoten im Schattengraphen übernehmen den Owner beim Einspielen aus `confirmed_facts`, ein späterer Nachtrag erreicht sie erst beim nächsten Update. Im Log steht danach, wie viele Namen nachgetragen wurden:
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

Zähmbarkeit, Ruf, Lehrer, Itemwerte, Instanzen und tragbare Rüstungstypen pro Klasse aus CMaNGOS, rund eine Minute. Nach einem Deploy mit neuer `cm_`-Tabelle einmal ausführen, sonst bleibt sie leer:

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

## Wechsel auf den ONNX-Encoder

Einmalig beim Wechsel von sentence-transformers auf ONNX (ADR-039 im Vault), und genauso nach jeder neuen Modellrevision in `src/wowbot/encoder.py`. Index und Fragen müssen aus demselben Modell kommen. Wissens-Dump und Code deshalb direkt nacheinander einspielen.

Auf dem PC, in Git Bash im Projektordner:

1. `.venv` aktualisieren wie unter Umgebung auf dem PC beschrieben.
2. Alle Vektoren neu einbetten. Das läuft in einer Transaktion, bricht es ab, bleibt der alte Stand:
   ```bash
   .venv/Scripts/python.exe -m wowbot.ingest.reembed
   ```
3. Wissens-Dump erzeugen und hochladen:
   ```bash
   scripts/db_dump.sh wissen
   scp backups/wowbot-wissen-DATUM.* <server>:/opt/wowbot/
   ```

Auf dem Server, in `/opt/wowbot`. Der alte Bot läuft bis Schritt 5 weiter:

1. Ganze Datenbank sichern:
   ```bash
   bash scripts/db_dump.sh voll
   ```
2. Code holen:
   ```bash
   git pull
   ```
3. Modell ins Volume laden:
   ```bash
   bash scripts/fetch_model.sh
   ```
4. Wissens-Dump einspielen. Er bringt `source_versions` mit, daraus liest der Bot die Modellrevision des Index:
   ```bash
   bash scripts/db_update_knowledge.sh wowbot-wissen-DATUM.dump
   ```
5. Direkt danach den neuen Code starten:
   ```bash
   bash scripts/deploy.sh
   ```
6. Meldungen und Fakten neu einbetten. Sie entstehen auf dem Server und sind nicht im Wissens-Dump:
   ```bash
   docker compose run --rm --no-deps -T bot python -m wowbot.ingest.reembed --tables reports,confirmed_facts
   ```

Passen Revision im Code und Revision im Index nicht zusammen, schreibt der Bot beim Start eine Warnung ins Log und in den Kanal aus `REPORT_CHANNEL_ID`. Er läuft trotzdem weiter.

## Modell als echte Dateien

Einmalig beim Wechsel aus dem Hub-Cache nach `bge-m3/<Revision>` (ADR-040 im Vault). Im Hub-Cache sind die Dateien unter Linux Symlinks in `blobs/`, und onnxruntime 1.24 lehnt dann `model.onnx_data` ab ("External data path validation failed"). Unter Windows legt der Cache Kopien an, dort trat es nicht auf. Die Vektoren bleiben gültig, die Revision ist dieselbe.

Auf dem PC, in Git Bash im Projektordner:

```bash
bash scripts/fetch_model.sh --local
```

Auf dem Server, in `/opt/wowbot`, vor dem Deploy des neuen Codes. Der alte Bot läuft dabei weiter:

```bash
git pull
bash scripts/fetch_model.sh
bash scripts/deploy.sh
```

Ohne die Dateien bricht `deploy.sh` vor dem Neustart ab.

**Alten Cache entfernen:** Der Hub-Cache wird danach nicht mehr gelesen und nicht automatisch gelöscht. Er enthält die ONNX-Dateien, auf dem Server die von Hand angelegten Kopien und aus der Zeit vor ADR-039 die Torch-Gewichte (`pytorch_model.bin`, safetensors aus `refs/pr/130`). Belegung ansehen:

```bash
docker compose run --rm --no-deps -T bot du -sh /models/hub/models--BAAI--bge-m3 /models/bge-m3
```

Erst nach einem erfolgreichen Deploy entfernen:

```bash
docker compose run --rm --no-deps -T bot rm -rf /models/hub/models--BAAI--bge-m3
```

Auf dem PC entsprechend den Ordner `models--BAAI--bge-m3` unter `~/.cache/huggingface/hub`.

## Deployment über GitHub Actions

Der Workflow `Deploy` startet nur von Hand, nur von `main` und nur, wenn der neueste CI-Lauf auf genau diesem Commit grün ist. Danach fragt GitHub über das Environment `production` nach einer Bestätigung. Erst dann meldet sich der Runner per SSH am Server an. Der Schlüssel darf dort nur `scripts/ci_deploy.sh` mit der Commit-SHA starten: `git pull --ff-only`, Prüfung, dass `HEAD` genau diese SHA ist, dann `deploy.sh`. Begründung: ADR-038 im Vault.

`<benutzer>` steht für den Deploy-Benutzer, `<server>` für die Adresse des Servers und `<port>` für den SSH-Port.

### 1. Deploy-Benutzer anlegen

Auf dem Server als root. Wer in der Gruppe `docker` ist, hat faktisch Root-Rechte auf dem Host. Der Benutzer trennt deshalb vor allem Dateien und Anmeldung von root, die eigentliche Grenze ist der eingeschränkte Schlüssel aus Schritt 3.

```bash
adduser --disabled-password --gecos "" <benutzer>
```

```bash
usermod -aG docker <benutzer> && chown -R <benutzer>:<benutzer> /opt/wowbot
```

Danach gehört `/opt/wowbot` nicht mehr root. Git bricht dann jeden Befehl von root in diesem Ordner ab („detected dubious ownership“), etwa `git pull` für ein Update von Hand. Einmal als root erlauben:

```bash
git config --global --add safe.directory /opt/wowbot
```

Der Klon nutzte bisher den Deploy-Key von root. Ist das Repo öffentlich, holt der neue Benutzer per HTTPS ohne Schlüssel:

```bash
sudo -u <benutzer> git -C /opt/wowbot remote set-url origin https://github.com/X1folta/wowforever-discord-bot.git
```

```bash
sudo -u <benutzer> git -C /opt/wowbot pull --ff-only
```

Ist das Repo privat, legt der Benutzer wie in Schritt 2 des Umzugs einen eigenen Deploy-Key unter `/home/<benutzer>/.ssh/` an. Die tägliche Sicherung gehört danach in seine Crontab (`crontab -u <benutzer> -e`), sonst schreibt root Dateien nach `backups/`, die dem Benutzer nicht gehören.

### 2. Schlüssel für GitHub erzeugen

Auf dem PC in Git Bash, ohne Passphrase, weil der Runner ihn ohne Eingabe nutzt:

```bash
ssh-keygen -t ed25519 -N "" -C "github-deploy" -f ~/.ssh/wowbot_github_deploy
```

### 3. Schlüssel auf dem Server eintragen

Als root, mit dem Inhalt von `~/.ssh/wowbot_github_deploy.pub` statt `ssh-ed25519 AAAA...`. `restrict` sperrt Shell, Weiterleitungen und Terminal, `command=` erzwingt das Skript:

```bash
install -d -m 700 -o <benutzer> -g <benutzer> /home/<benutzer>/.ssh
```

```bash
echo 'restrict,command="bash /opt/wowbot/scripts/ci_deploy.sh" ssh-ed25519 AAAA... github-deploy' >> /home/<benutzer>/.ssh/authorized_keys
```

```bash
chown <benutzer>:<benutzer> /home/<benutzer>/.ssh/authorized_keys && chmod 600 /home/<benutzer>/.ssh/authorized_keys
```

Probe vom PC, ohne etwas zu ändern. Erwartet ist die Meldung, dass genau eine Commit-SHA aus 40 Hex-Zeichen fehlt:

```bash
ssh -i ~/.ssh/wowbot_github_deploy -p <port> <benutzer>@<server> probe
```

### 4. Hostschlüssel festhalten

Auf dem PC:

```bash
ssh-keyscan -p <port> <server> > wowbot_known_hosts && ssh-keygen -lf wowbot_known_hosts
```

Die Fingerabdrücke mit denen auf dem Server vergleichen, dort mit `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Nur wenn sie übereinstimmen, kommt der Inhalt der Datei in die Secrets.

### 5. Environment und Secrets in GitHub

Im Repo unter Settings, Environments ein Environment `production` anlegen:
- Required reviewers: dich selbst eintragen. Jeder Lauf wartet dann auf deine Bestätigung.
- Deployment branches and tags: nur `main`.
- Environment secrets:

| Secret | Inhalt |
|---|---|
| `DEPLOY_HOST` | Adresse des Servers |
| `DEPLOY_USER` | `<benutzer>` |
| `DEPLOY_SSH_KEY` | Inhalt von `~/.ssh/wowbot_github_deploy`, der private Schlüssel |
| `DEPLOY_KNOWN_HOSTS` | Inhalt von `wowbot_known_hosts` aus Schritt 4 |
| `DEPLOY_PORT` | nur nötig, wenn SSH nicht auf Port 22 läuft |

Danach `wowbot_known_hosts` auf dem PC löschen. Den privaten Schlüssel kann man ebenfalls löschen, für einen neuen genügt es, die Schritte 2 und 3 zu wiederholen.

### 6. Deploy starten

Unter Actions den Workflow `Deploy` wählen, Run workflow auf `main`. Nach den Prüfungen erscheint Review deployments, dort bestätigen. Im Log stehen die Ausgaben von `git pull` und `deploy.sh`.

### 7. Empfehlung: Passwort-Login abschalten

Nicht automatisch, erst wenn die Anmeldung mit deinem eigenen Schlüssel sicher funktioniert. Eine zweite SSH-Sitzung offen lassen, bis die neue Einstellung geprüft ist. Als root:

```bash
printf '%s\n' "PasswordAuthentication no" "KbdInteractiveAuthentication no" "PermitRootLogin prohibit-password" > /etc/ssh/sshd_config.d/10-wowbot.conf
```

```bash
sshd -t && systemctl reload ssh && sshd -T | grep -Ei '^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin) '
```

Der Name beginnt mit `10-`, weil sshd bei doppelten Einträgen den ersten nimmt und Dateien wie `50-cloud-init.conf` sonst Vorrang hätten. `prohibit-password` lässt root nur noch mit Schlüssel herein.

## Discord-Rechte im Developer Portal

Der Bot liest Chat-Nachrichten und die Mitgliederliste. Im [Developer Portal](https://discord.com/developers/applications) unter Bot müssen deshalb **Message Content Intent** und **Server Members Intent** aktiviert sein. Fehlen sie, startet der Bot nicht.

## Discord-Server einrichten

Legt Kanäle und Rollen an und setzt das Profilbild. Läuft auf dem PC, kann wiederholt werden und braucht keinen Neustart des Bots. Der Knopf im Rollenkanal antwortet erst, wenn der aktuelle Stand deployt ist.

```bash
.venv/Scripts/python.exe scripts/setup_discord.py
```

Die Warcraft-3-Emojis lädt `scripts/upload_emojis.py` hoch, ebenfalls vom PC aus. Der Bot holt sie beim Start von Discord, auf dem Server liegen keine Bilder.

Fehlen dem Bot Rechte, gibt das Skript einen Link aus, über den du sie erteilst. Die ausgegebene `REPORT_CHANNEL_ID` trägst du in die `.env` auf dem Server ein. Ein neues Profilbild legst du als `assets/findus-avatar.png` ab und setzt es mit `--neues-bild`. Das Bild bleibt lokal und kommt nicht ins Repo. Server-Icon und Servername stellst du von Hand in den Servereinstellungen ein. Die Rolle `Gründervater` vergibst du ebenfalls von Hand.
