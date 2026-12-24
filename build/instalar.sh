#!/bin/sh
# Instala BlockDeck para tu usuario, sin sudo:  ./instalar.sh
exec "$(dirname "$(readlink -f "$0")")/app/BlockDeck" --instalar "$@"
