import os
import re
import json
import base64
from datetime import datetime
import requests
from flask import Flask, request, render_template_string, redirect, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = "ev_sarj_gizli_anahtar"

OCR_API_KEY = "K8160187568487488957"
VERI_DOSYASI = "rezervasyonlar.json"
SON_KAYITLAR = []
SON_FOTO_B64 = ""
SON_OCR_METIN = "Henüz kamera isteği gelmedi."


def verileri_yukle():
    if not os.path.exists(VERI_DOSYASI):
        baslangic = ["07SAC07"]
        verileri_kaydet(baslangic)
        return baslangic
    with open(VERI_DOSYASI, "r", encoding="utf-8") as f:
        return json.load(f)


def verileri_kaydet(liste):
    with open(VERI_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=2)


def plaka_temizle(metin):
    if not metin:
        return ""
    temiz = re.sub(r"[^A-Z0-9]", "", metin.upper())
    if temiz.startswith("TR") and len(temiz) > 7:
        temiz = temiz[2:]

    # 1. Doğrudan Türk plakası formatı ara (Örn: 07SAC07, 34AB1234)
    eslesme = re.search(r"(\d{2}[A-Z]{1,3}\d{2,4})", temiz)
    if eslesme:
        return eslesme.group(1)

    # 2. OCR harf/rakam karışıklığını düzeltip tekrar ara (O->0, I->1 vb.)
    duzeltme = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8"}
    karakterler = list(temiz)
    for i in range(min(2, len(karakterler))):
        if karakterler[i] in duzeltme:
            karakterler[i] = duzeltme[karakterler[i]]
    for i in range(max(2, len(karakterler) - 4), len(karakterler)):
        if karakterler[i] in duzeltme:
            karakterler[i] = duzeltme[karakterler[i]]

    duzeltilmis = "".join(karakterler)
    eslesme2 = re.search(r"(\d{2}[A-Z]{1,3}\d{2,4})", duzeltilmis)
    if eslesme2:
        return eslesme2.group(1)

    return ""


HTML_SABLON = """
<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>EV Şarj İstasyonu Plaka Sistemi</title>
  <style>
    body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 20px; }
    .container { max-width: 720px; margin: auto; }
    .card { background: #1e293b; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 4px 12px rgba(0,0,0,0.3); }
    h1, h2 { margin-top: 0; color: #38bdf8; }
    form.ekle { display: flex; gap: 10px; }
    input[type=text] { flex: 1; padding: 12px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: #fff; font-size: 16px; text-transform: uppercase; }
    button { padding: 12px 18px; border: none; border-radius: 8px; background: #22c55e; color: #052e16; font-weight: bold; cursor: pointer; font-size: 15px; }
    button.sil { background: #ef4444; color: #fff; padding: 6px 12px; font-size: 13px; }
    ul { list-style: none; padding: 0; margin: 0; }
    li { display: flex; justify-content: space-between; align-items: center; padding: 10px 12px; background: #0f172a; border-radius: 8px; margin-bottom: 8px; font-weight: bold; letter-spacing: 1px; }
    table { width: 100%; border-collapse: collapse; }
    th, td { text-align: left; padding: 10px; border-bottom: 1px solid #334155; }
    .onay { color: #4ade80; font-weight: bold; }
    .red { color: #f87171; font-weight: bold; }
    .okunamadi { color: #facc15; font-weight: bold; }
    .msg { background: #0284c7; padding: 10px 14px; border-radius: 8px; margin-bottom: 15px; }
    .debug-box { background: #0f172a; padding: 12px; border-radius: 8px; border: 1px solid #334155; }
    img.cam-preview { max-width: 100%; border-radius: 8px; margin-top: 10px; border: 1px solid #475569; }
  </style>
</head>
<body>
<div class="container">
  <h1>⚡ EV Şarj İstasyonu Rezervasyon</h1>

  {% with messages = get_flashed_messages() %}
    {% if messages %}
      {% for m in messages %}<div class="msg">{{ m }}</div>{% endfor %}
    {% endif %}
  {% endwith %}

  <div class="card">
    <h2>Yeni Plaka Rezervasyonu</h2>
    <form class="ekle" method="post" action="/ekle">
      <input type="text" name="plaka" placeholder="Örn: 07SAC07" required>
      <button type="submit">Rezervasyon Yap</button>
    </form>
  </div>

  <div class="card">
    <h2>Kayıtlı Rezervasyonlar ({{ plakalar|length }})</h2>
    <ul>
      {% for p in plakalar %}
      <li>
        <span>{{ p }}</span>
        <form method="post" action="/sil/{{ p }}" style="margin:0;">
          <button type="submit" class="sil">Sil</button>
        </form>
      </li>
      {% endfor %}
    </ul>
  </div>

  <div class="card">
    <h2>Son Kamera Görüntüsü & OCR Teşhis</h2>
    <div class="debug-box">
      <div><strong>OCR Ham Çıktısı:</strong> {{ son_ocr }}</div>
      {% if son_foto %}
        <img class="cam-preview" src="data:image/jpeg;base64,{{ son_foto }}" alt="ESP32-CAM Görüntüsü">
      {% else %}
        <p style="color:#94a3b8; margin-bottom:0;">Henüz kameradan fotoğraf gönderilmedi.</p>
      {% endif %}
    </div>
  </div>

  <div class="card">
    <h2>Giriş Geçmişi</h2>
    <table>
      <tr><th>Saat</th><th>Okunan Plaka</th><th>Durum</th></tr>
      {% for k in kayitlar %}
      <tr>
        <td>{{ k.saat }}</td>
        <td>{{ k.plaka or "-" }}</td>
        <td class="{{ k.durum|lower }}">{{ k.durum }}</td>
      </tr>
      {% endfor %}
    </table>
  </div>
</div>
</body>
</html>
"""


@app.route("/")
def index():
    plakalar = verileri_yukle()
    return render_template_string(
        HTML_SABLON,
        plakalar=plakalar,
        kayitlar=list(reversed(SON_KAYITLAR[-15:])),
        son_foto=SON_FOTO_B64,
        son_ocr=SON_OCR_METIN,
    )


@app.route("/ekle", methods=["POST"])
def ekle():
    ham = request.form.get("plaka", "")
    temiz = re.sub(r"[^A-Z0-9]", "", ham.upper())
    if len(temiz) >= 5:
        plakalar = verileri_yukle()
        if temiz not in plakalar:
            plakalar.append(temiz)
            verileri_kaydet(plakalar)
            flash(f"{temiz} rezervasyon listesine eklendi.")
        else:
            flash(f"{temiz} zaten kayıtlı.")
    else:
        flash("Geçerli bir plaka girin.")
    return redirect(url_for("index"))


@app.route("/sil/<plaka>", methods=["POST"])
def sil(plaka):
    plakalar = verileri_yukle()
    if plaka in plakalar:
        plakalar.remove(plaka)
        verileri_kaydet(plakalar)
        flash(f"{plaka} silindi.")
    return redirect(url_for("index"))


@app.route("/api/plaka_kontrol", methods=["POST"])
def plaka_kontrol():
    global SON_FOTO_B64, SON_OCR_METIN

    img_bytes = request.get_data()
    if not img_bytes:
        SON_OCR_METIN = "HATA: ESP32 boş veri gönderdi."
        return jsonify({"durum": "OKUNAMADI", "plaka": ""})

    SON_FOTO_B64 = base64.b64encode(img_bytes).decode("utf-8")
    saat = datetime.now().strftime("%H:%M:%S")

    try:
        resp = requests.post(
            "https://api.ocr.space/parse/image",
            files={"file": ("plaka.jpg", img_bytes, "image/jpeg")},
            data={
                "apikey": OCR_API_KEY,
                "language": "eng",
                "isOverlayRequired": "false",
                "scale": "true",
                "OCREngine": "2",
            },
            timeout=15,
        )
        sonuc = resp.json()

        if sonuc.get("IsErroredOnProcessing"):
            hata = str(sonuc.get("ErrorMessage", "OCR Islem Hatasi"))
            SON_OCR_METIN = f"OCR API Hatası: {hata}"
            SON_KAYITLAR.append({"saat": saat, "plaka": "", "durum": "OKUNAMADI"})
            return jsonify({"durum": "OKUNAMADI", "plaka": ""})

        parsed = sonuc.get("ParsedResults", [])
        ham_metin = parsed[0].get("ParsedText", "").strip() if parsed else ""
        SON_OCR_METIN = ham_metin if ham_metin else "(Boş döndü - görüntü bulanık veya karanlık)"

        plaka = plaka_temizle(ham_metin)
        if not plaka:
            SON_KAYITLAR.append({"saat": saat, "plaka": ham_metin[:15], "durum": "OKUNAMADI"})
            return jsonify({"durum": "OKUNAMADI", "plaka": ""})

        rezervasyonlar = verileri_yukle()
        durum = "ONAY" if plaka in rezervasyonlar else "RED"
        SON_KAYITLAR.append({"saat": saat, "plaka": plaka, "durum": durum})
        return jsonify({"durum": durum, "plaka": plaka})

    except Exception as e:
        SON_OCR_METIN = f"Sunucu İstisnası: {str(e)}"
        SON_KAYITLAR.append({"saat": saat, "plaka": "", "durum": "OKUNAMADI"})
        return jsonify({"durum": "OKUNAMADI", "plaka": ""})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
