# STM32 Akıllı LED Kontrol Sistemi (Görüntü İşleme + NoSQL)

Bu projede Python (OpenCV + MediaPipe) kullanılarak kameradan el hareketleri algılanır, STM32 Nucleo-G474RE mikrodenetleyicisi ile UART üzerinden iki yönlü veri alışverişi yapılarak LED kontrolü sağlanır ve tüm işlem kayıtları TinyDB (NoSQL) veri tabanında saklanır.

## Özellikler
- **Mod 1 (Parmak Sayımı):** Kameraya gösterilen 0–4 parmak sayısına göre `LED1 (PC0)`, `LED2 (PC1)`, `LED3 (PC4)` ve dahili `LD2 (PA5)` LED'lerini kontrol eder.
- **Mod 2 (PWM Parlaklık Kontrolü):** Başparmak ve işaret parmağı arasındaki mesafeye göre 3 LED'in parlaklığını `%0`–`%100` arasında yazılımsal PWM ile ayarlar.
- **İki Yönlü Haberleşme:** Python'dan gönderilen komutlara karşılık STM32 donanımdan `ACK` onay mesajı döndürür.
- **NoSQL Veri Tabanı:** Her komut ve STM32 yanıtı zaman damgasıyla `led_logs.json` (TinyDB) dosyasına yazılır ve uygulama içinden okunabilir.

## Donanım Bağlantısı (STM32 Nucleo-G474RE)
- **LED 1:** `PC0` (+ 220/330 Ω direnç) → `GND`
- **LED 2:** `PC1` (+ 220/330 Ω direnç) → `GND`
- **LED 3:** `PC4` (+ 220/330 Ω direnç) → `GND`
- **Haberleşme:** Dahili ST-LINK Virtual COM Port (`LPUART1`, 115200 baud)

## Kurulum ve Çalıştırma
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python Proje1.py