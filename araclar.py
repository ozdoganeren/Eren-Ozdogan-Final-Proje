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
