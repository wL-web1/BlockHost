#!/bin/sh
# Quita BlockDeck de esta PC. Antes pregunta si conservas tus mundos:  ./desinstalar.sh
exec "$(dirname "$(readlink -f "$0")")/app/BlockDeck" --desinstalar "$@"
