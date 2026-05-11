import sys, os, cv2, torch, numpy as np, json, time, threading, urllib.request
sys.path.insert(0, '/home/helen/Desktop/Helen/backend/ml-service')
from flask import Flask, jsonify
from flask_socketio import SocketIO
from flask_cors import CORS
import mediapipe as mp
from picamera2 import Picamera2
from model.model import GestureNet

BASE = '/home/helen/Desktop/Helen/backend/ml-service'
with open(f'{BASE}/data/gestures_map.json') as f:
    gestures_map = json.load(f)
id_to_gesture = {v: k for k, v in gestures_map.items()}
norm = torch.load(f'{BASE}/trained_models/normalization_stats.pth', map_location='cpu')
model = GestureNet(output_size=len(gestures_map))
model.load_state_dict(torch.load(f'{BASE}/trained_models/model_final.pth', map_location='cpu'))
model.eval()
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(static_image_mode=False, max_num_hands=1, min_detection_confidence=0.5, model_complexity=0)
app = Flask(__name__)
CORS(app)
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')
frame_buffer, last_pred_time = [], 0

def extract_landmarks(frame):
    res = hands.process(frame)
    if not res.multi_hand_landmarks:
        return None
    left, right = np.zeros(63, np.float32), np.zeros(63, np.float32)
    labels = [h.classification[0].label.lower() for h in (res.multi_handedness or [])]
    for i, lm in enumerate(res.multi_hand_landmarks):
        pts = np.array([[p.x, p.y, p.z] for p in lm.landmark], np.float32).flatten()
        label = labels[i] if i < len(labels) else ''
        if 'left' in label:
            left = pts
        elif 'right' in label:
            right = pts
        elif np.all(left == 0):
            left = pts
        else:
            right = pts
    return np.concatenate([left, right])

def camera_loop():
    global frame_buffer, last_pred_time
    picam2 = Picamera2()
    config = picam2.create_preview_configuration(main={"format": "RGB888", "size": (320, 240)})
    picam2.configure(config)
    picam2.start()
    time.sleep(1)
    print('Camara iniciada (picamera2)')
    frame_count = 0
    while True:
        frame = picam2.capture_array()
        frame_count += 1
        lm = extract_landmarks(frame)
        if frame_count % 100 == 0:
            print(f'Frames: {frame_count}, buffer: {len(frame_buffer)}, mano: {lm is not None}')
        if lm is not None:
            frame_buffer.append(lm)
            if len(frame_buffer) > 20:
                frame_buffer.pop(0)
            now = time.time()
            if len(frame_buffer) == 20 and now - last_pred_time >= 2.0:
                seq = torch.FloatTensor(np.array(frame_buffer)).unsqueeze(0)
                seq = (seq - norm['mean']) / norm['std']
                with torch.no_grad():
                    probs = torch.softmax(model(seq), dim=1)
                    conf, cls = torch.max(probs, 1)
                gesture = id_to_gesture.get(cls.item(), 'unknown')
                confidence = conf.item()
                print(f'Gesto: {gesture} ({confidence*100:.1f}%)')
                if confidence >= 0.85:
                    socketio.emit('prediction', {'gesture': gesture, 'confidence': confidence})
                last_pred_time = now
        time.sleep(0.3)

@app.route('/tapo/state')
def tapo_state():
    try:
        with urllib.request.urlopen('https://helen.softint.com.mx/tapo-state.php', timeout=5) as r:
            return jsonify(json.loads(r.read()))
    except:
        return jsonify({'state': 'unknown', 'state2': 'unknown'})

@app.route('/health')
def health():
    return jsonify({'status': 'ok'})

@socketio.on('connect')
def on_connect():
    print('Browser conectado')

if __name__ == '__main__':
    print('Iniciando Helen Pi Server puerto 5001...')
    threading.Thread(target=camera_loop, daemon=True).start()
    socketio.run(app, host='0.0.0.0', port=5001, allow_unsafe_werkzeug=True)
