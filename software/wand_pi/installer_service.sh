#!/bin/bash
# Ghalogram - installe le programme de la canne comme service : il démarre tout seul à chaque allumage du Pi.
# Utilisation (sur le Pi, dans ~/ghalo/wand_pi) :  bash installer_service.sh
set -e
cd "$(dirname "$0")"
UNIT=ghalo-canne.service

if [ ! -x /home/pi/ghalo/env/bin/python ]; then
  echo "Attention : /home/pi/ghalo/env/bin/python introuvable (environnement ~/ghalo/env) ; le service ne démarrera pas."
fi

sudo cp "systemd/$UNIT" "/etc/systemd/system/$UNIT"
sudo systemctl daemon-reload
sudo systemctl enable --now "$UNIT"

echo
echo "Service installé et démarré : la canne s'annonce en Bluetooth à chaque démarrage."
echo "  état          : systemctl status ghalo-canne"
echo "  journal live  : journalctl -u ghalo-canne -f"
echo "  redémarrer    : sudo systemctl restart ghalo-canne"
echo "  arrêter       : sudo systemctl stop ghalo-canne      (pour lancer canne.py à la main)"
echo "  ne plus lancer au démarrage : sudo systemctl disable --now ghalo-canne"
