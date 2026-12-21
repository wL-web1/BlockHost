#!/bin/sh
# Quita BlockHost de esta PC. Antes pregunta si conservas tus mundos:  ./desinstalar.sh
exec "$(dirname "$(readlink -f "$0")")/app/BlockHost" --desinstalar "$@"
