#!/usr/bin/env bash
# Uso: ./guardar_captura.sh E76 vigia_mapa_riesgo_final
# Toma la captura MÁS RECIENTE de tu carpeta de capturas y la guarda como
# docs/evidencias/E76_vigia_mapa_riesgo_final.png
set -e
[ $# -eq 2 ] || { echo "Uso: $0 CODIGO nombre_sin_espacios"; exit 1; }
DEST="docs/evidencias/$1_$2.png"
[ -e "$DEST" ] && { echo "Ya existe $DEST. Elige otro código o bórralo."; exit 1; }
ULT=$(ls -t "$HOME/Imágenes/Capturas de pantalla"/*.png "$HOME/Pictures/Screenshots"/*.png \
         "$HOME/Imágenes"/*.png "$HOME/Pictures"/*.png 2>/dev/null | head -n 1)
[ -n "$ULT" ] || { echo "No encontré capturas en Imágenes ni Pictures"; exit 1; }
echo "Última captura: $ULT ($(date -r "$ULT" '+%H:%M:%S'))"
mv "$ULT" "$DEST"
echo "Guardada en $DEST"
