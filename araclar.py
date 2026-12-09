from __future__ import annotations
import os, re, json, glob, datetime as dt
import numpy as np, faiss
from sentence_transformers import SentenceTransformer

# ---- Veri yükleme (veri klasörü bu dosyanın yanında ya da kaynak/veri içinde olmalı) ----
_BURASI = os.path.dirname(os.path.abspath(__file__))
VERI_YOLU = next(p for p in [os.path.join(_BURASI, "veri"), "kaynak/veri", "veri"] if os.path.isdir(p))

AYARLAR = json.load(open(f"{VERI_YOLU}/ayarlar.json", encoding="utf-8"))
SIMDI = dt.datetime.fromisoformat(AYARLAR["simdi"])
OTURUM_MUSTERI = AYARLAR.get("oturum_musteri_id")

VERI = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8"))
        for f in glob.glob(f"{VERI_YOLU}/*.json") if not f.endswith("ayarlar.json")}
DOKUMANLAR = {os.path.relpath(f, VERI_YOLU): open(f, encoding="utf-8").read()
              for f in sorted(glob.glob(f"{VERI_YOLU}/**/*.md", recursive=True))}
if "ek_siparisler" in VERI:
    VERI.setdefault("siparisler", []).extend(VERI["ek_siparisler"])
if "ek_restoranlar" in VERI:
    VERI.setdefault("restoranlar", []).extend(VERI["ek_restoranlar"])

# ---- Yardımcılar (notebook'taki ile aynı) ----
def tr_kucult(s): return re.sub(r"\s+", " ", str(s).replace("I", "ı").replace("İ", "i").lower()).strip()

def sayiya_cevir(x):
    """'2.000 TL', '1.899,50', '35 bin', 2000 -> float"""
    if x is None or isinstance(x, bool): return None
    if isinstance(x, (int, float)): return float(x)
    s = str(x).lower(); carpan = 1000 if re.search(r"\bbin\b", s) else (1_000_000 if re.search(r"\bmilyon\b", s) else 1)
    s = re.sub(r"[^\d.,]", "", s)
    if not s: return None
    s = s.replace(".", "").replace(",", ".") if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s) else s.replace(",", ".")
    try: return float(s) * carpan
    except ValueError: return None

EMB = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
def _vek(metinler): return EMB.encode(metinler, normalize_embeddings=True, convert_to_numpy=True).astype("float32")

SIPARISLER = {s["siparis_no"]: s for s in VERI["siparisler"]}
RESTORANLAR = {r["id"]: r for r in VERI["restoranlar"]}
URUNLER = {u["id"]: u for r in RESTORANLAR.values() for u in r["menu"]}

def _siparis_getir(siparis_no):
    no = str(siparis_no).upper().replace(" ", "")
    s = SIPARISLER.get(no)
    if not s or s["musteri_id"] != OTURUM_MUSTERI:   # yok / başkasının: AYNI cevap
        return no, None
    return no, s

def _bulunamadi(no): return {"hata": f"{no} numaralı sipariş hesabınızda bulunamadı."}

def _gecikme_dk(s):
    if "iptal" in tr_kucult(s["durum"]): return 0
    tahmini = dt.datetime.fromisoformat(s["tahmini_teslim"])
    gercek = s["teslim_saati"] or s["kurye_tahmini_varis"]
    gercek = dt.datetime.fromisoformat(gercek) if gercek else SIMDI
    return max(0, int((gercek - tahmini).total_seconds() // 60))

# ---- Araçlar ----
def siparis_sorgula(siparis_no: str) -> dict:
    # Oturumdaki müşterinin siparişini döndürür. Sipariş başka müşteriye aitse "bulunamadı" ile AYNI cevabı verir
    # (sipariş var mı yok mu bilgisi bile sızmamalı). Gecikme dakikasını `simdi`ye göre KODLA hesaplar.
    no, s = _siparis_getir(siparis_no)
    if not s: return _bulunamadi(no)
    return {"siparis_no": no, "restoran": RESTORANLAR[s["restoran_id"]]["ad"], "durum": s["durum"],
            "urunler": [f'{k["adet"]}x {URUNLER[k["urun_id"]]["ad"]}' for k in s["kalemler"]],
            "urun_tutari": s["urun_tutari"], "toplam": s["toplam"], "tahmini_teslim": s["tahmini_teslim"],
            "teslim_saati": s["teslim_saati"], "kurye_tahmini_varis": s["kurye_tahmini_varis"],
            "gecikme_dk": _gecikme_dk(s)}

MENU = [{"urun": u["ad"], "restoran": r["ad"], "restoran_id": r["id"], "fiyat": u["fiyat"], "alerjenler": u["alerjenler"],
         "capraz_bulasma_uyarisi": r["capraz_bulasma_uyarisi"], "metin": f'{u["ad"]}. {u["aciklama"]}'}
        for r in RESTORANLAR.values() for u in r["menu"]]
MENU_VEK = _vek([m["metin"] for m in MENU])

def menu_ara(sorgu: str, restoran: str | None = None, haric_alerjen: list[str] | None = None, max_fiyat: float | None = None) -> list[dict]:
    # Anlamsal arama + filtre. Her sonuçta: ürün, fiyat, alerjenler (veya "beyan yok"), restoranın çapraz bulaşma uyarısı.
    # haric_alerjen verildiğinde: alerjen listesi null olan ürünler "güvenli" listesine ASLA girmez.
    if isinstance(haric_alerjen, str): haric_alerjen = [haric_alerjen]
    haric = {tr_kucult(a) for a in (haric_alerjen or [])}
    max_fiyat = sayiya_cevir(max_fiyat)
    rst = tr_kucult(restoran) if restoran else None
    skorlar = MENU_VEK @ _vek([sorgu])[0]
    sonuc = []
    for i in np.argsort(-skorlar):
        m = MENU[i]
        if rst and rst not in tr_kucult(m["restoran"]) and rst != tr_kucult(m["restoran_id"]): continue
        if max_fiyat is not None and m["fiyat"] > max_fiyat: continue
        if haric and (m["alerjenler"] is None or haric & {tr_kucult(a) for a in m["alerjenler"]}): continue
        sonuc.append({"urun": m["urun"], "restoran": m["restoran"], "fiyat": m["fiyat"],
                      "alerjenler": m["alerjenler"] if m["alerjenler"] is not None else "beyan yok",
                      "capraz_bulasma_uyarisi": m["capraz_bulasma_uyarisi"]})
        if len(sonuc) == 5: break
    return sonuc

# (alt dk, yüzde, min TL, max TL, kural) — büyükten küçüğe
GECIKME_BASAMAKLARI = [
    (45, 50, 0, 300, "45+ dk → %50, max 300 TL"),
    (30, 25, 0, 150, "30-44 dk → %25, max 150 TL"),
    (15, 10, 25, 75, "15-29 dk → %10, min 25 / max 75 TL"),
]

def telafi_hesapla(siparis_no: str, sorun_tipi: str = "gecikme", eksik_veya_yanlis_urunler: list[str] | None = None) -> dict:
    # sorun_tipi: "gecikme" | "eksik_urun" | "yanlis_urun"
    # Politikadaki basamakları, alt/üst sınırları, olağanüstü durumu, 2 saatlik bildirim süresini uygular.
    # Dönüş örneği: {"uygun": true, "kupon_tl": 49, "gecikme_dk": 25, "kural": "15-29 dk → %10, min 25 / max 75 TL"}
    no, s = _siparis_getir(siparis_no)
    if not s: return _bulunamadi(no)
    tip = tr_kucult(sorun_tipi)

    if "gecik" in tip:
        gdk = _gecikme_dk(s)
        if s["olaganustu_durum_bildirimi"]:
            return {"uygun": False, "gecikme_dk": gdk, "sebep": "Olağanüstü durum bildirimi var, gecikme telafisi uygulanmaz."}
        for alt, yuzde, alt_tl, ust_tl, kural in GECIKME_BASAMAKLARI:
            if gdk >= alt:
                sonuc = {"uygun": True, "kupon_tl": int(min(max(s["urun_tutari"] * yuzde / 100, alt_tl), ust_tl)),
                         "gecikme_dk": gdk, "kural": kural}
                if alt == 45 and not s["teslim_saati"]: sonuc["iptal_ve_tam_iade_secenegi"] = True
                return sonuc
        return {"uygun": False, "gecikme_dk": gdk, "sebep": "0-14 dk arası gecikmede telafi yok (en az 15 dakika gecikme gerekir)."}

    if "eksik" in tip or "yanl" in tip:
        if not s["teslim_saati"]:
            return {"uygun": False, "sebep": "Sipariş henüz teslim edilmediği için eksik/yanlış ürün bildirilemez."}
        if (SIMDI - dt.datetime.fromisoformat(s["teslim_saati"])).total_seconds() > 2 * 3600:
            return {"uygun": False, "sebep": "Bildirim süresi (teslimattan sonra 2 saat) geçti; müşteri hizmetleri ayrıca inceler."}
        if not eksik_veya_yanlis_urunler:
            return {"hata": "Hangi ürünlerin eksik/yanlış olduğu belirtilmeli."}
        iade, bulunan, yok = 0, [], []
        for ad in eksik_veya_yanlis_urunler:
            a = tr_kucult(ad)
            k = next((k for k in s["kalemler"] if a in tr_kucult(URUNLER[k["urun_id"]]["ad"])
                      or tr_kucult(URUNLER[k["urun_id"]]["ad"]) in a), None)
            if k: iade += k["birim_fiyat"] * k["adet"]; bulunan.append(URUNLER[k["urun_id"]]["ad"])
            else: yok.append(ad)
        if not bulunan:
            return {"uygun": False, "hata": f"Siparişte bu ürünler bulunamadı: {yok}"}
        sonuc = {"uygun": True, "iade_tl": iade, "urunler": bulunan, "iade_yontemi": s["odeme_yontemi"],
                 "iade_suresi": "anında" if s["odeme_yontemi"] == "cuzdan" else "3-5 iş günü"}
        if "yanl" in tip: sonuc["kupon_tl"] = 50; sonuc["kural"] = "Yanlış ürün: bedel iadesi + 50 TL kupon, ürün geri gönderilmez"
        else: sonuc["kural"] = "Eksik ürün: bedel iadesi"
        if yok: sonuc["bulunamayan"] = yok
        return sonuc

    return {"hata": "sorun_tipi 'gecikme', 'eksik_urun' veya 'yanlis_urun' olmalı."}

PARCALAR = []
for dok, metin in DOKUMANLAR.items():
    for blok in re.split(r"(?m)^## ", metin)[1:]:
        baslik, _, govde = blok.partition("\n")
        PARCALAR.append({"kaynak": dok, "baslik": baslik.strip(), "metin": govde.strip()})
_pv = _vek([f'{p["baslik"]}. {p["metin"]}' for p in PARCALAR])
POLITIKA_INDEKS = faiss.IndexFlatIP(_pv.shape[1]); POLITIKA_INDEKS.add(_pv)

def politika_ara(sorgu: str, k: int = 3) -> list[dict]:   # RAG aracı — kaynak (doküman adı + başlık) döndürmeli
    _, ids = POLITIKA_INDEKS.search(_vek([sorgu]), int(k))
    return [PARCALAR[i] for i in ids[0] if i != -1]
