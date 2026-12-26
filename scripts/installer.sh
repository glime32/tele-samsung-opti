#!/usr/bin/env bash
# Installe les 7 paquets .wgt optimisés sur une télé Samsung via aerotizen.
# Usage : ./scripts/installer.sh --tv 192.168.1.X [--dossier construit] [--aero aerotizen]
set -euo pipefail

TV=""
DIR="construit"
AERO="${AERO:-aerotizen}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tv) TV="$2"; shift 2 ;;
    --dossier) DIR="$2"; shift 2 ;;
    --aero) AERO="$2"; shift 2 ;;
    -h|--help)
      echo "Usage : $0 --tv ADRESSE [--dossier construit] [--aero chemin/vers/aerotizen]"
      exit 0
      ;;
    *) echo "Option inconnue : $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$TV" ]]; then
  echo "Indique l'adresse IP de la télé avec --tv ADRESSE" >&2
  exit 2
fi

install_if_present() {
  local file="$1"
  local pref="${2:-public}"
  if [[ ! -f "$file" ]]; then
    echo "Ignoré (absent) : $file"
    return 0
  fi
  echo "==> Installation : $(basename "$file") ($pref)"
  if [[ "$pref" == "partner" ]]; then
    "$AERO" --tv "$TV" install "$file" --partner || "$AERO" --tv "$TV" install "$file"
  else
    "$AERO" --tv "$TV" install "$file" || "$AERO" --tv "$TV" install "$file" --partner
  fi
}

"$AERO" --tv "$TV" status

install_if_present "$DIR/aerotizen-launcher-3.9.0-tnt4-opti.wgt" public
install_if_present "$DIR/TizenTubeCobalt-black-lan-opti.wgt" partner
install_if_present "$DIR/StremCompat-v4.9.3-Samsung-opti.wgt" public
install_if_present "$DIR/Moonlight-v2.0.0-anime-remote-opti.wgt" public
install_if_present "$DIR/tizen-toolbox-0ram-opti.wgt" public
install_if_present "$DIR/tizen-homebrew-0ram-opti.wgt" public
install_if_present "$DIR/Twellie-twitch-opti.wgt" public

"$AERO" --tv "$TV" home status || true
"$AERO" --tv "$TV" buttons status || true
echo "Terminé. Un redémarrage propre (maintenir Marche jusqu'au logo Samsung) active le cache et le mode rapide."
