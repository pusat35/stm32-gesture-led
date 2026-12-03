import math
import os
import time
import urllib.request
from datetime import datetime

import cv2
import mediapipe as mp
import serial
import serial.tools.list_ports
from tinydb import TinyDB

MODEL_PATH = "hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
)

if not os.path.exists(MODEL_PATH):
    print("MediaPipe el modeli indiriliyor...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)

BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
RunningMode = mp.tasks.vision.RunningMode

options = HandLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=RunningMode.IMAGE,
    num_hands=1,
    min_hand_detection_confidence=0.6,
    min_hand_presence_confidence=0.6,
)

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]


def find_stm32_port():
    ports = serial.tools.list_ports.comports()
    for p in ports:
        desc = (p.description or "").lower()
        if "stlink" in desc or "stm" in desc:
            return p.device
    return "COM11"


def count_fingers(landmarks):
    count = 0
    if abs(landmarks[4].x - landmarks[17].x) > abs(landmarks[3].x - landmarks[17].x):
        count += 1
    for tip_id, pip_id in [(8, 6), (12, 10), (16, 14), (20, 18)]:
        if landmarks[tip_id].y < landmarks[pip_id].y:
            count += 1
    return min(count, 4)


def draw_hand(frame, landmarks):
    h, w, _ = frame.shape
    pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]
    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, pts[a], pts[b], (80, 200, 120), 2)
    for x, y in pts:
        cv2.circle(frame, (x, y), 3, (255, 255, 255), -1)


def show_recent_logs(db, limit=5):
    records = db.all()
    print(f"\n--- NoSQL Kayitlari (Toplam: {len(records)}) ---")
    for rec in records[-limit:]:
        ts = rec.get("timestamp", "-")
        ack = rec.get("stm32_response", "-")
        if "brightness_pct" in rec:
            detail = f"PWM Parlaklik: %{rec['brightness_pct']}"
        else:
            detail = f"Parmak: {rec.get('finger_count', '-')} ({rec.get('led_state', '-')})"
        print(f"[{ts}] {detail} | STM32: {ack}")
    print("------------------------------------------\n")


def main():
    db = TinyDB("led_logs.json")
    show_recent_logs(db)

    port = find_stm32_port()
    ser = None
    try:
        ser = serial.Serial(port, 115200, timeout=0.3)
        time.sleep(1.5)
        print(f"STM32 baglandi: {port}")
    except Exception as e:
        print(f"Port acilamadi ({port}): {e}")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("HATA: Kamera acilamadi!")
        return

    mode = "COUNT"  # "COUNT" (Mod 1) veya "PWM" (Mod 2)
    last_sent_val = -1
    last_send_time = 0.0
    last_ack = "-"

    print("Mod degistir: 'm' | NoSQL kayitlari: 'l' | Cikis: 'q'")

    with HandLandmarker.create_from_options(options) as detector:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame = cv2.flip(frame, 1)
            h, w, _ = frame.shape
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = detector.detect(mp_image)

            val = 0
            if result.hand_landmarks:
                hand_lms = result.hand_landmarks[0]
                draw_hand(frame, hand_lms)

                if mode == "COUNT":
                    val = count_fingers(hand_lms)
                else:
                    x1, y1 = int(hand_lms[4].x * w), int(hand_lms[4].y * h)
                    x2, y2 = int(hand_lms[8].x * w), int(hand_lms[8].y * h)
                    cv2.circle(frame, (x1, y1), 8, (0, 200, 255), -1)
                    cv2.circle(frame, (x2, y2), 8, (0, 200, 255), -1)
                    cv2.line(frame, (x1, y1), (x2, y2), (0, 200, 255), 3)

                    pinch_dist = math.hypot(hand_lms[4].x - hand_lms[8].x, hand_lms[4].y - hand_lms[8].y)
                    hand_scale = math.hypot(hand_lms[9].x - hand_lms[0].x, hand_lms[9].y - hand_lms[0].y)
                    ratio = pinch_dist / max(hand_scale, 0.05)
                    norm = max(0.0, min(1.0, (ratio - 0.30) / (1.25 - 0.30)))
                    val = int(round(norm * 9))

            now = time.time()
            if val != last_sent_val and (now - last_send_time) > 0.10:
                last_sent_val = val
                last_send_time = now
                ack = "SIMULASYON"

                if mode == "COUNT":
                    cmd_char = chr(ord("A") + val)  # 'A'..'E'
                    if ser and ser.is_open:
                        ser.write(cmd_char.encode("ascii"))
                        ack = ser.readline().decode("ascii", errors="ignore").strip() or "YANIT_YOK"
                    db.insert({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "mode": "COUNT",
                        "finger_count": val,
                        "led_state": f"{val} LED/Seviye",
                        "stm32_response": ack,
                    })
                    print(f"[MOD 1 - Parmak: {val}] -> STM32: {ack}")
                else:
                    pct = int(val * 100 / 9)
                    if ser and ser.is_open:
                        ser.write(str(val).encode("ascii"))
                        ack = ser.readline().decode("ascii", errors="ignore").strip() or "YANIT_YOK"
                    db.insert({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "mode": "PWM",
                        "pwm_level": val,
                        "brightness_pct": pct,
                        "stm32_response": ack,
                    })
                    print(f"[MOD 2 - Parlaklik: %{pct}] -> STM32: {ack}")

                last_ack = ack

            # Ekranda bilgi paneli
            cv2.rectangle(frame, (10, 10), (500, 105), (20, 20, 20), -1)
            if mode == "COUNT":
                title = f"MOD 1: Parmak Sayimi -> {max(last_sent_val, 0)} LED"
            else:
                pct_disp = int(max(last_sent_val, 0) * 100 / 9)
                title = f"MOD 2: PWM Parlaklik -> %{pct_disp}"
                bar_h = int((pct_disp / 100) * 220)
                cv2.rectangle(frame, (25, 130), (60, 350), (200, 200, 200), 2)
                cv2.rectangle(frame, (25, 350 - bar_h), (60, 350), (0, 220, 255), -1)
                cv2.putText(frame, f"%{pct_disp}", (20, 380), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 220, 255), 2)

            cv2.putText(frame, title, (20, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (0, 255, 180), 2)
            cv2.putText(
                frame, f"STM32: {last_ack} | NoSQL: {len(db)} | [M] Mod [L] Log [Q] Cikis",
                (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 220, 255), 1
            )

            cv2.imshow("STM32 Akilli LED Kontrol", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord("l"):
                show_recent_logs(db, limit=10)
            elif key == ord("m"):
                mode = "PWM" if mode == "COUNT" else "COUNT"
                last_sent_val = -1
                print(f"\n>>> Mod degistirildi: {mode}\n")

    if ser and ser.is_open:
        ser.write(b"A")
        ser.close()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()