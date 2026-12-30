"""XAU/USD saatlik kapanis alarmi (GitHub Actions)."""
import base64, json, os, subprocess, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

URL = "https://api.twelvedata.com/time_series?symbol=XAU/USD&interval=1h&outputsize=3&timezone=UTC"
# Twelve Data cevap vermezse: anahtarsiz anlik spot fiyat
SWISSQUOTE = "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD"
GOLDAPI = "https://api.gold-api.com/price/XAU"
SURE = 350 * 60
ARALIK = 120


def acik(an):
    """Piyasa New York saatiyle: Cuma 17:00 - Pazar 18:00 kapali, her gun 17-18 ara.
    17:00-17:04 arasi son mumu okumak icin acik sayilir."""
    ny = an.astimezone(ZoneInfo("America/New_York"))
    gun, saat = ny.weekday(), ny.hour
    kapanis = saat == 17 and ny.minute < 4
    if gun == 5:
        return False
    if gun == 6:
        return saat >= 18
    if gun == 4 and saat >= 17:
        return kapanis
    return saat != 17 or kapanis


def veri(anahtar):
    istek = urllib.request.Request(URL, headers={"Authorization": f"apikey {anahtar}"})
    with urllib.request.urlopen(istek, timeout=30) as y:
        d = json.load(y)
    if d.get("status") != "ok":
        raise RuntimeError(f"API hata kodu {d.get('code')}")
    return d["values"]


def indir(url):
    istek = urllib.request.Request(url, headers={"User-Agent": "altin-alarm"})
    with urllib.request.urlopen(istek, timeout=30) as y:
        return json.load(y)


def yedek_fiyat(an):
    """Swissquote, olmazsa gold-api. 10 dakikadan eski fiyat kullanilmaz."""
    try:
        d = indir(SWISSQUOTE)[0]
        p = d["spreadProfilePrices"][0]
        if an.timestamp() - d["ts"] / 1000 < 600:
            return round((p["bid"] + p["ask"]) / 2, 2)
    except Exception as h:
        print("swissquote hatasi:", type(h).__name__)
    d = indir(GOLDAPI)
    if an - datetime.fromisoformat(d["updatedAt"]) >= timedelta(minutes=10):
        raise RuntimeError("yedek fiyatlar eski")
    return round(float(d["price"]), 2)


def yedek(an, gorulen):
    """veri() bicimi: bu saat ve, son 5 dakikasinda ornek varsa, onceki saat.
    Saatlik kapanis o ornekten yaklasik alinir."""
    fiyat = yedek_fiyat(an)
    saat = an.replace(minute=0, second=0, microsecond=0)
    gorulen[saat] = (an, fiyat)
    ornekler = [(saat, fiyat)]
    once = saat - timedelta(hours=1)
    if once in gorulen and gorulen[once][0].minute >= 55:
        ornekler.append((once, gorulen[once][1]))
    return [{"datetime": s.strftime("%Y-%m-%d %H:%M:%S"), "close": f} for s, f in ornekler]


def kapanmis_mum(mumlar, an):
    for m in mumlar:  # en yeni basta
        bas = datetime.strptime(m["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if bas + timedelta(hours=1) <= an:
            return m["datetime"], float(m["close"])
    return None, None


def yaz(x):
    s = f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s.removesuffix(",00")


def yeni_durum(kapanis, s):
    if kapanis > s["ust"]:
        return "yukari"
    if kapanis < s["alt"]:
        return "asagi"
    return "icerde"


def mesaj(durum, k, s):
    if durum == "yukari":
        return f"Altın {yaz(s['ust'])} üstünde kapandı: {yaz(k)} (saatlik)"
    if durum == "asagi":
        return f"Altın {yaz(s['alt'])} altında kapandı: {yaz(k)} (saatlik)"
    return f"Altın {yaz(s['alt'])}–{yaz(s['ust'])} aralığına döndü: {yaz(k)} (saatlik)"


def bildir(metin):
    baslik = "=?UTF-8?B?" + base64.b64encode("Altın alarmı".encode()).decode() + "?="
    istek = urllib.request.Request(
        "https://ntfy.sh/" + os.environ["NTFY_TOPIC"], data=metin.encode(),
        headers={"Title": baslik, "Priority": "high"})
    try:
        urllib.request.urlopen(istek, timeout=30).close()
        return True
    except Exception as h:  # konu adi loga dusmesin
        print("ntfy hatasi:", type(h).__name__)
        return False


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True)


def seviyeler():
    """Depodaki guncel seviyeler; degisiklik calisan ise de yansir."""
    git("fetch", "-q", "origin")
    r = git("show", "FETCH_HEAD:seviyeler.json")
    try:
        s = json.loads(r.stdout)
        float(s["ust"]), float(s["alt"])
        return s
    except (ValueError, KeyError, TypeError):
        print("seviyeler.json okunamadi, eldeki dosya kullaniliyor")
        with open("seviyeler.json") as f:
            return json.load(f)


def kaydet(d):
    with open("durum.json", "w") as f:
        json.dump(d, f)
        f.write("\n")
    git("config", "user.name", "altin-alarm")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("commit", "-qm", "durum: " + d["durum"], "durum.json")
    for _ in range(3):
        if git("pull", "-q", "--rebase").returncode == 0 and git("push", "-q").returncode == 0:
            return
        time.sleep(10)
    print("UYARI: durum.json gonderilemedi")


def main():
    anahtar = os.environ.get("TWELVE_DATA_KEY")
    if not os.environ.get("NTFY_TOPIC"):
        sys.exit("NTFY_TOPIC secret'i gerekli")
    if not anahtar:
        print("TWELVE_DATA_KEY bos, yalniz yedek kaynak kullaniliyor")
    git("pull", "-q", "--rebase")  # kuyrukta beklemis olabilir
    with open("durum.json") as f:
        d = json.load(f)
    # 60 gun hareketsiz herkese acik depoda GitHub zamanlamayi kapatir
    if (date.today() - date.fromisoformat(d["nabiz"])).days >= 30:
        d["nabiz"] = date.today().isoformat()
        kaydet(d)
    bitis = time.monotonic() + SURE
    hata, son_mum, gorulen = 0, None, {}
    while time.monotonic() < bitis:
        basla = time.monotonic()
        an = datetime.now(timezone.utc)
        if acik(an) or not d["test"]:  # ilk test bildirimi kapali piyasada da gider
            try:
                mumlar = None
                if anahtar:
                    try:
                        mumlar = veri(anahtar)
                    except Exception as h:
                        print(f"Twelve Data hatasi: {type(h).__name__}, yedek kaynak")
                if mumlar is None:
                    mumlar = yedek(an, gorulen)
                hata = 0
                fiyat = float(mumlar[0]["close"])
                if not d["test"] and bildir(f"Altın alarmı kuruldu, şu an: {yaz(fiyat)}"):
                    d["test"] = True
                    print("test bildirimi gitti")
                    kaydet(d)
                mum, k = kapanmis_mum(mumlar, datetime.now(timezone.utc))
                if mum and mum != son_mum:
                    s = seviyeler()
                    yeni = yeni_durum(k, s)
                    print(f"mum {mum} UTC kapanis {k} -> {yeni}")
                    if yeni == d["durum"] or bildir(mesaj(yeni, k, s)):
                        son_mum = mum
                        if yeni != d["durum"]:
                            d["durum"] = yeni
                            kaydet(d)
            except Exception as h:
                hata += 1
                print(f"veri hatasi {hata}: {type(h).__name__} {h if isinstance(h, RuntimeError) else ''}")
                if hata == 10:
                    bildir("Altın alarmı veri alamıyor")
        time.sleep(max(0, ARALIK - (time.monotonic() - basla)))


if __name__ == "__main__":
    main()
