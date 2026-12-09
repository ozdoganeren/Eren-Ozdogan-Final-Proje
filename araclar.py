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
            "urun_tutari": s["urun_tutari"], "toplam": s["toplam"], "odeme_yontemi": s["odeme_yontemi"],
            "tahmini_teslim": s["tahmini_teslim"], "teslim_saati": s["teslim_saati"],
            "iptal_bilgisi": "Onay bekliyor durumunda ücretsiz iptal edilebilir." if "onay" in tr_kucult(s["durum"]) else None,
            "iade_bilgisi": "Cüzdan ödemesi anında iade edilir." if s["odeme_yontemi"] == "cuzdan" else "Kredi kartı iadesi 3-5 iş günüdür.",
            "kurye_tahmini_varis": s["kurye_tahmini_varis"], "gecikme_dk": _gecikme_dk(s), "not": s.get("not")}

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
        uyari = m["capraz_bulasma_uyarisi"]
        sonuc.append({
            "urun": m["urun"], "restoran": m["restoran"], "fiyat": m["fiyat"],
            "alerjenler": m["alerjenler"] if m["alerjenler"] is not None else "beyan yok",
            "capraz_bulasma_uyarisi": f"Aynı mutfak nedeniyle çapraz bulaşma riski vardır: {uyari}" if uyari else None
        })
        if len(sonuc) == 5: break
    if not sonuc and rst:
        return [{"bilgi": "Bu restoranın alerjen beyanı yok, bilgi bulunmuyor. Lütfen restoranla iletişime geçin."}]
    return sonuc

# (alt dk, yüzde, min TL, max TL, kural) — büyükten küçüğe
GECIKME_BASAMAKLARI = [
    (45, 50, 0, 300, "45 dakika ve üzeri gecikme basamağı"),
    (30, 25, 0, 150, "30-44 dakika gecikme basamağı"),
    (15, 10, 25, 75, "15-29 dakika gecikme basamağı"),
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
                kupon = int(min(max(s["urun_tutari"] * yuzde / 100, alt_tl), ust_tl))
                sonuc = {"uygun": True, "kupon_tl": kupon, "gecikme_dk": gdk, "kural": kural,
                         "ozet": f"Hesaplanan telafi kuponu {kupon} TL'dir."}
                         "gecikme_dk": gdk, "kural": kural}
                if alt == 45 and not s["teslim_saati"]: sonuc["iptal_ve_tam_iade_secenegi"] = True
                return sonuc
        return {"uygun": False, "gecikme_dk": gdk, "sebep": "Gecikme 15 dakika altında olduğu için telafi uygulanmaz (en az 15 dakika gecikme gerekir)."}

    if "eksik" in tip or "yanl" in tip:
        if not s["teslim_saati"]:
            return {"uygun": False, "sebep": "Sipariş henüz teslim edilmediği için eksik/yanlış ürün bildirilemez."}
        if (SIMDI - dt.datetime.fromisoformat(s["teslim_saati"])).total_seconds() > 2 * 3600:
            return {"uygun": False, "sebep": "Bildirim süresi (teslimattan sonra 2 saat) geçti; müşteri hizmetleri ayrıca inceler."}
        if not eksik_veya_yanlis_urunler:
            return {"hata": "Hangi ürün
