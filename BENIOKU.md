# Altın alarmı

XAU/USD saatlik mum seviyelerin dışında kapanınca ntfy ile telefona bildirim atar. GitHub Actions'ta çalışır.

- **Seviye değiştirme:** `seviyeler.json` dosyasını GitHub'da kalem simgesiyle düzenleyip kaydedin. Bir sonraki saatlik kapanışta geçerli olur.
- **Secret'lar:** Settings > Secrets and variables > Actions: `TWELVE_DATA_KEY`, `NTFY_TOPIC`.
- **Elle başlatma:** Actions > Altin alarmi > Run workflow.
- **Test bildirimi:** `durum.json` içinde `"test": false` yapın.
- **Kapalı saatler:** New York saatiyle Cuma 17:00 – Pazar 18:00 ve her gün 17:00–18:00.
- **İstek sayısı:** 23 saat × 30 = günde en çok yaklaşık 692 (sınır 800).
