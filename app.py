import os
import json
from datetime import datetime
import requests
from flask import Flask, request, render_template_string, redirect, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = "ev_sarj_gizli_anahtar"

OCR_API_KEY = "K8160187568487488957"
VERI_DOSYASI = "rezervasyonlar.json"
SON_KAYITLAR = []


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


def rakama_cevir(c):
    donusum = {'O': '0', 'D': '0', 'Q': '0', 'I': '1', 'L': '1', 'Z': '2', 'S': '5', 'G': '6', 'F': '7', 'T': '7', 'B': '8'}
    return donusum.get(c, c)


def harfe_cevir(c):
    donusum = {'0': 'O', '1': 'I', '2': 'Z', '5': 'S', '8': 'B'}
    return donusum.get(c, c)


def turk_plaka_duzelt(ham):
    temiz = "".join(ch for ch in ham.upper() if ch.isalnum())
    if len(temiz) < 5 or len(temiz) > 8:
        return temiz

    karakterler = list(temiz)
    karakterler[0] = rakama_cevir(karakterler[0])
    karakterler[1] = rakama_cevir(karakterler[1])
    karakterler[2] = harfe_cevir(karakterler[2])
    karakterler[-2] = rakama_cevir(karakterler[-2])
    karakterler[-1] = rakama_cevir(karakterler[-1])

    rakam_basladi = False
    for i in range(3, len(karakterler) - 2):
        if karakterler[i].isdigit():
            rakam_basladi = True
        karakterler[i] = rakama_cevir(karakterler[i]) if rakam_basladi else harfe_cevir(karakterler[i])

    return "".join(karakterler)


HTML_SABLON = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>EV Şarj İstasyonu Rezervasyon Sistemi</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 20px; }
        .container { max-width: 720px; margin: 0 auto; }
        .card { background: #1e293b; border-radius: 12px; padding: 22px; margin-bottom: 20px; box-shadow: 0 4px 15px rgba(0,0,0,0.3); }
        h1 { margin-top: 0; color: #38bdf8; font-size: 24px; }
        h2 { margin-top: 0; font-size: 18px; color: #e2e8f0; border-bottom: 1px solid #334155; padding-bottom: 8px; }
        .form-row { display: flex; gap: 10px; }
        input[type="text"] { flex: 1; padding: 12px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #fff; font-size: 16px; text-transform: uppercase; }
        button { padding: 12px 20px; border: none; border-radius: 8px; background: #22c55e; color: #052e16; font-weight: bold; font-size: 15px; cursor: pointer; }
        button:hover { background: #16a34a; }
        .btn-sil { background: #ef4444; color: #fff; padding: 6px 12px; font-size: 13px; }
        .btn-sil:hover { background: #dc2626; }
        .alert { padding: 12px; border-radius: 8px; margin-bottom: 16px; background: #0284c7; color: #fff; font-weight: 500; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; }
        th, td { text-align: left; padding: 10px; border-bottom: 1px solid #334155; }
        .badge-onay { background: #166534; color: #bbf7d0; padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; }
        .badge-red { background: #991b1b; color: #fecaca; padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; }
    </style>
</head>
<body>
<div class="container">
    <div class="card">
        <h1>⚡ Akıllı EV Şarj İstasyonu</h1>
        <p style="color:#94a3b8; margin-bottom:16px;">İstasyon girişi için aracınızın plakasını aşağıdan rezerve edebilirsiniz.</p>

        {% with messages = get_flashed_messages() %}
          {% if messages %}
            {% for msg in messages %}
              <div class="alert">{{ msg }}</div>
            {% endfor %}
          {% endif %}
        {% endwith %}

        <form action="/rezervasyon_ekle" method="POST" class="form-row">
            <input type="text" name="plaka" placeholder="Örn: 07 SAC 07" required maxlength="10">
            <button type="submit">Rezervasyon Yap</button>
        </form>
    </div>

    <div class="card">
        <h2>📋 Aktif Rezervasyonlar ({{ plakalar|length }})</h2>
        {% if plakalar %}
        <table>
            <tr><th>Plaka</th><th style="text-align:right;">İşlem</th></tr>
            {% for p in plakalar %}
            <tr>
                <td><strong>{{ p }}</strong></td>
                <td style="text-align:right;">
                    <form action="/rezervasyon_sil" method="POST" style="display:inline;">
                        <input type="hidden" name="plaka" value="{{ p }}">
                        <button type="submit" class="btn-sil">İptal Et</button>
                    </form>
                </td>
            </tr>
            {% endfor %}
        </table>
        {% else %}
        <p style="color:#94a3b8;">Henüz kayıtlı rezervasyon bulunmuyor.</p>
        {% endif %}
    </div>

    <div class="card">
        <h2>📷 İstasyon Giriş Kontrol Geçmişi</h2>
        {% if kayitlar %}
        <table>
            <tr><th>Saat</th><th>Okunan Plaka</th><th>Durum</th></tr>
            {% for k in kayitlar %}
            <tr>
                <td>{{ k.saat }}</td>
                <td><strong>{{ k.plaka }}</strong></td>
                <td>
                    {% if k.durum == 'ONAY' %}
                        <span class="badge-onay">ONAYLANDI - BARİYER AÇILDI</span>
                    {% else %}
                        <span class="badge-red">REZERVASYON YOK - RED</span>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </table>
        {% else %}
        <p style="color:#94a3b8;">Henüz kapıdan araç geçiş denemesi yapılmadı.</p>
        {% endif %}
    </div>
</div>
</body>
</html>
"""


@app.route("/")
def ana_sayfa():
    plakalar = verileri_yukle()
    return render_template_string(HTML_SABLON, plakalar=plakalar, kayitlar=SON_KAYITLAR)


@app.route("/rezervasyon_ekle", methods=["POST"])
def rezervasyon_ekle():
    ham_plaka = request.form.get("plaka", "")
    plaka = "".join(ch for ch in ham_plaka.upper() if ch.isalnum())

    if len(plaka) < 5 or len(plaka) > 8:
        flash("Hatalı plaka formatı! Lütfen geçerli bir plaka girin (Örn: 07 SAC 07).")
        return redirect(url_for("ana_sayfa"))

    plakalar = verileri_yukle()
    if plaka in plakalar:
        flash(f"{plaka} plakası için zaten aktif bir rezervasyon var.")
    else:
        plakalar.append(plaka)
        verileri_kaydet(plakalar)
        flash(f"{plaka} plakası için rezervasyon başarıyla oluşturuldu!")

    return redirect(url_for("ana_sayfa"))


@app.route("/rezervasyon_sil", methods=["POST"])
def rezervasyon_sil():
    plaka = request.form.get("plaka", "")
    plakalar = verileri_yukle()
    if plaka in plakalar:
        plakalar.remove(plaka)
        verileri_kaydet(plakalar)
        flash(f"{plaka} rezervasyonu silindi.")
    return redirect(url_for("ana_sayfa"))


@app.route("/api/plaka_kontrol", methods=["POST"])
def plaka_kontrol():
    resim_verisi = request.data
    if not resim_verisi:
        return jsonify({"durum": "OKUNAMADI", "plaka": ""})

    try:
        r = requests.post(
            "https://api.ocr.space/parse/image",
            files={"file": ("plate.jpg", resim_verisi, "image/jpeg")},
            data={"apikey": OCR_API_KEY, "language": "eng", "OCREngine": "2", "scale": "true"},
            timeout=6
        )
        sonuc = r.json()
        parsed = sonuc.get("ParsedResults", [])
        ham_metin = parsed[0].get("ParsedText", "") if parsed else ""
        okunan_plaka = turk_plaka_duzelt(ham_metin)
    except Exception as e:
        print("OCR Hatasi:", e)
        return jsonify({"durum": "OKUNAMADI", "plaka": ""})

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Okunan Plaka: {okunan_plaka}")

    if len(okunan_plaka) < 5:
        return jsonify({"durum": "OKUNAMADI", "plaka": ""})

    kayitli_plakalar = verileri_yukle()
    eslesti = any(kayitli in okunan_plaka for kayitli in kayitli_plakalar)
    durum = "ONAY" if eslesti else "RED"

    SON_KAYITLAR.insert(0, {
        "saat": datetime.now().strftime("%H:%M:%S"),
        "plaka": okunan_plaka,
        "durum": durum
    })
    del SON_KAYITLAR[15:]

    return jsonify({"durum": durum, "plaka": okunan_plaka})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
