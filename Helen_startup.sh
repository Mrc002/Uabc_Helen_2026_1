#!/bin/bash
###############################################################################
# Helen - Raspberry Pi 5 Kiosk Mode Startup Script
###############################################################################

echo "Esperando conexion de red..."
while ! ping -c 1 -W 1 8.8.8.8 &> /dev/null; do
    sleep 1
done
echo "Red disponible"

sleep 3

xset s off
xset -dpms
xset s noblank

unclutter -idle 0.5 -root &

# Matar procesos previos
pkill -f helen-pi-server || true
pkill -f "http.server 8080" || true
fuser -k 5001/tcp 2>/dev/null || true
fuser -k 8080/tcp 2>/dev/null || true
sleep 1

# Iniciar servidor de gestos (Python + picamera2 + MediaPipe)
echo "Iniciando Helen Pi Server..."
cd /home/helen/Desktop/Helen/backend
source ml-service/venv/bin/activate
nice -n 15 python helen-pi-server.py &
sleep 6

# Servir frontend local
echo "Iniciando servidor HTTP..."
python3 -m http.server 8080 --directory /home/helen/helen-local &
sleep 2

# Abrir Chromium
echo "Iniciando Helen..."
chromium-browser \
  --noerrdialogs \
  --disable-infobars \
  --disable-features=TranslateUI \
  --disable-suggestions-service \
  --disable-save-password-bubble \
  --disable-session-crashed-bubble \
  --start-fullscreen \
  --kiosk \
  --allow-insecure-localhost \
  --use-fake-ui-for-media-stream \
  --autoplay-policy=no-user-gesture-required \
  http://localhost:8080 &

echo "Helen iniciado"
