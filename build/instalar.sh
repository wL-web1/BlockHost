#!/bin/sh
# Instala BlockHost para tu usuario, sin sudo:  ./instalar.sh
exec "$(dirname "$(readlink -f "$0")")/app/BlockHost" --instalar "$@"
