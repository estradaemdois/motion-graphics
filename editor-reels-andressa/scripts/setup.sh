#!/usr/bin/env bash
# Prepara o ambiente do editor de Reels (rode uma vez por máquina/sessão).
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
command -v ffmpeg >/dev/null || { echo "Falta o ffmpeg"; exit 1; }
python3 -m pip install -q faster-whisper mediapipe opencv-python-headless numpy pillow pypdf 2>/dev/null || true
# bibliotecas gráficas que o mediapipe precisa em Linux sem tela
if command -v apt-get >/dev/null && ! ldconfig -p | grep -q libEGL.so.1; then apt-get install -y -q libegl1 libgles2 >/dev/null 2>&1 || (apt-get update -q >/dev/null && apt-get install -y -q libegl1 libgles2 >/dev/null); fi
M="$DIR/assets/models/face_landmarker.task"
[ -s "$M" ] || curl -sSL -o "$M" https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
F="$DIR/assets/fonts"
for u in "newsreader/Newsreader%5Bopsz,wght%5D.ttf:Newsreader.ttf" "newsreader/Newsreader-Italic%5Bopsz,wght%5D.ttf:Newsreader-Italic.ttf" "manrope/Manrope%5Bwght%5D.ttf:Manrope.ttf" "cinzel/Cinzel%5Bwght%5D.ttf:Cinzel.ttf"; do
  src="${u%%:*}"; dst="${u##*:}"; [ -s "$F/$dst" ] || curl -sSL -o "$F/$dst" "https://raw.githubusercontent.com/google/fonts/main/ofl/$src"
done
node -e "require('playwright')" 2>/dev/null || echo "Aviso: Playwright (Node) não encontrado — necessário para as frases na tela."
echo "Pronto."
