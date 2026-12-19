#!/usr/bin/env bash
set -euo pipefail
origem="${1:?Informe a pasta LELD_Instancias_Reais_Brasil concluída}"
destino="${2:?Informe o remoto configurado, como gdrive:LELD_Instancias_Reais_Brasil}"
test -s "$origem/SHA256SUMS.txt"
test -s "$origem/configuracao_geral.csv"
filtros=(--exclude '/.*/**' --exclude '**/__pycache__/**')
rclone copy "$origem" "$destino" --checksum "${filtros[@]}"
rclone check "$origem" "$destino" --one-way "${filtros[@]}"
