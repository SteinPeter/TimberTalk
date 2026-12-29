#!/bin/sh
# Entfernt TimberTalk von diesem Mac: beendet es, löscht die nachgeladene lokale KI und das Programm.
# Die Daten des Betriebs (Library/Application Support/TimberTalk) bleiben.

app="${TIMBERTALK_APP:-/Applications/TimberTalk.app}"
if [ ! -d "$app" ]; then
    echo "TimberTalk ist nicht installiert."
    exit 0
fi
"$app/Contents/MacOS/TimberTalk" --aufraeumen || exit 1
rm -rf "$app"
echo "TimberTalk ist entfernt. Die Daten des Betriebs liegen weiter in:"
echo "$HOME/Library/Application Support/TimberTalk"
