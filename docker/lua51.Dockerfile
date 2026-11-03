# Isolierte Laufzeit für den QuestieDB-Export, startet nur ohne Netzwerk
FROM alpine:3.20
RUN apk add --no-cache lua5.1 && ln -s /usr/bin/lua5.1 /usr/local/bin/lua
