import json
import re

VERI: dict = {}


def _get_ilanlar(veri: dict | None = None) -> list[dict]:
  kaynak = veri if veri is not None else VERI
  return kaynak.get("ilanlar", []) if isinstance(kaynak, dict) else []


def _get_rehber(veri: dict | None = None) -> list[dict]:
  kaynak = veri if veri is not None else VERI
  return kaynak.get("rehber", []) if isinstance(kaynak, dict) else []


def _norm_id(ilan_id: str) -> str:
  return str(ilan_id).upper().replace(" ", "").strip()


def ilan_ara(
    tip: str | None = None,
    il: str | None = None,
    ilce: str | list[str] | None = None,
    mahalle: str | None = None,
    oda: str | None = None,
    min_fiyat: float | None = None,
    max_fiyat: float | None = None,
    evcil_hayvan: bool | None = None,
    esyali: bool | None = None,
    max_metro_dk: int | None = None,
    serbest_metin: str | None = None,
    sirala: str = "fiyat_artan",
    limit: int = 5,
    veri: dict | None = None,
) -> dict:
  try:
    ilanlar = _get_ilanlar(veri)
    filtrelenen = []

    temiz_tip = tip.strip().lower() if tip else None
    temiz_il = il.strip().lower() if il else None

    if isinstance(ilce, str):
      temiz_ilce = [ilce.strip().lower()] if ilce.strip() else None
    elif isinstance(ilce, list):
      temiz_ilce = [i.strip().lower() for i in ilce if isinstance(i, str) and i.strip()] or None
    else:
      temiz_ilce = None

    temiz_mahalle = mahalle.strip().lower() if mahalle else None
    temiz_oda = oda.strip().lower() if oda else None
    temiz_metin = serbest_metin.strip().lower() if serbest_metin else None

    for ilan in ilanlar:
      if temiz_tip and ilan.get("tip", "").lower() != temiz_tip:
        continue
      if temiz_il and ilan.get("il", "").lower() != temiz_il:
        continue
      if temiz_ilce:
        ilan_ilce = ilan.get("ilce", "").lower()
        if not any(i in ilan_ilce for i in temiz_ilce):
          continue
      if temiz_mahalle and ilan.get("mahalle", "").lower() != temiz_mahalle:
        continue
      if temiz_oda and ilan.get("oda", "").lower() != temiz_oda:
        continue
      if min_fiyat is not None and ilan.get("fiyat", 0) < min_fiyat:
        continue
      if max_fiyat is not None and ilan.get("fiyat", 0) > max_fiyat:
        continue
      if evcil_hayvan is not None and ilan.get("evcil_hayvan") != evcil_hayvan:
        continue
      if esyali is not None and ilan.get("esyali") != esyali:
        continue
      if (
          max_metro_dk is not None
          and ilan.get("metroya_yurume_dk", 999) > max_metro_dk
      ):
        continue
      if temiz_metin:
        aranabilir_metin = " ".join([
            str(ilan.get("baslik", "")),
            str(ilan.get("ilce", "")),
            str(ilan.get("mahalle", "")),
            str(ilan.get("aciklama", "")),
        ]).lower()
        if temiz_metin not in aranabilir_metin:
          continue

      filtrelenen.append(ilan)

    if not filtrelenen:
      return {
          "sonuc_sayisi": 0,
          "ilanlar": [],
          "oneri": (
              "Kriterlere uygun ilan bulunamadı. Fiyatı biraz artırabilir veya"
              " filtreleri esnetebilirsiniz."
          ),
      }

    if sirala == "fiyat_artan":
      filtrelenen.sort(key=lambda x: x.get("fiyat", 0))
    elif sirala == "fiyat_azalan":
      filtrelenen.sort(key=lambda x: x.get("fiyat", 0), reverse=True)

    ozet_ilanlar = [
        {
            "id": i.get("id"),
            "ilce": i.get("ilce"),
            "mahalle": i.get("mahalle"),
            "oda": i.get("oda"),
            "m2": i.get("m2"),
            "fiyat": i.get("fiyat"),
            "tip": i.get("tip"),
        }
        for i in filtrelenen[: max(0, limit)]
    ]

    return {"sonuc_sayisi": len(filtrelenen), "ilanlar": ozet_ilanlar}
  except Exception as e:
    return {"hata": f"Arama sırasında hata oluştu: {str(e)}"}


def ilan_detay(ilan_id: str, veri: dict | None = None) -> dict:
  try:
    no = _norm_id(ilan_id)
    ilanlar = {_norm_id(i["id"]): i for i in _get_ilanlar(veri) if "id" in i}
    ilan = ilanlar.get(no)

    if not ilan:
      return {"hata": f"{no} numaralı ilan bulunamadı."}

    return ilan
  except Exception as e:
    return {"hata": f"İlan detayları alınamadı: {str(e)}"}


def ilan_risk_kontrol(ilan_id: str, veri: dict | None = None) -> dict:
  try:
    no = _norm_id(ilan_id)
    ilanlar = {_norm_id(i["id"]): i for i in _get_ilanlar(veri) if "id" in i}
    ilan = ilanlar.get(no)

    if not ilan:
      return {"hata": f"{no} numaralı ilan bulunamadı."}

    tetiklenen_kurallar = []
    aciklama = ilan.get("aciklama", "").lower()

    if re.search(r"\bkapora\w*|\bön\s*ödeme\w*", aciklama):
      tetiklenen_kurallar.append(
          "Açıklamada kapora veya ön ödeme talebi geçiyor."
      )
    if re.search(r"\byurt\s*dış\w*|\bkargo\s*ile\b|\buzaktan\b", aciklama):
      tetiklenen_kurallar.append("Şüpheli uzaktan teslim hikayesi tespit edildi.")

    ilce = ilan.get("ilce")
    tip = ilan.get("tip")
    fiyat = ilan.get("fiyat", 0)

    benzer_fiyatlar = [
        i["fiyat"]
        for k, i in ilanlar.items()
        if i.get("ilce") == ilce
        and i.get("tip") == tip
        and k != no
        and isinstance(i.get("fiyat"), (int, float))
        and i.get("fiyat", 0) > 0
    ]

    if len(benzer_fiyatlar) >= 2 and fiyat > 0:
      ortalama_fiyat = sum(benzer_fiyatlar) / len(benzer_fiyatlar)
      if fiyat < (ortalama_fiyat * 0.40):
        tetiklenen_kurallar.append(
            f"Fiyat, benzer ilan ortalamasının ({ortalama_fiyat:,.0f} TL) çok"
            " altında (Piyasa anomalisi)."
        )

    risk_seviyesi = "düşük"
    if len(tetiklenen_kurallar) >= 2:
      risk_seviyesi = "yüksek"
    elif len(tetiklenen_kurallar) == 1:
      risk_seviyesi = "orta"

    return {
        "id": no,
        "risk": risk_seviyesi,
        "tetiklenen_kurallar": tetiklenen_kurallar,
    }
  except Exception as e:
    return {"hata": f"Risk kontrolü yapılamadı: {str(e)}"}


def kredi_hesapla(
    ilan_id: str,
    kredi_orani: float,
    vade_ay: int,
    kredi_payi: float = 0.80,
    veri: dict | None = None,
) -> dict:
  try:
    no = _norm_id(ilan_id)
    ilanlar = {_norm_id(i["id"]): i for i in _get_ilanlar(veri) if "id" in i}
    ilan = ilanlar.get(no)

    if not ilan:
      return {"hata": f"{no} numaralı ilan bulunamadı."}

    if ilan.get("tip", "").lower() != "satilik":
      return {"hata": "Kredi hesaplaması sadece satılık ilanlar için yapılabilir."}

    if vade_ay <= 0:
      return {"hata": "Vade süresi 0 aydan büyük olmalıdır."}

    AZAMI_VADE = 120
    if vade_ay > AZAMI_VADE:
      return {
          "hata": "Vade sınırı aşıldı",
          "kural": f"Yasal azami konut kredisi vadesi {AZAMI_VADE} aydır.",
      }

    if kredi_orani < 0:
      return {"hata": "Kredi oranı negatif olamaz."}

    fiyat = ilan.get("fiyat", 0)
    ana_para = fiyat * kredi_payi

    r = kredi_orani
    n = vade_ay

    if r == 0:
      taksit = ana_para / n
    else:
      carpim = (1 + r) ** n
      taksit = (ana_para * r * carpim) / (carpim - 1)

    toplam_odeme = taksit * n

    return {
        "id": no,
        "cekilen_tutar": round(ana_para, 2),
        "aylik_taksit": round(taksit, 2),
        "toplam_odeme": round(toplam_odeme, 2),
        "vade_ay": vade_ay,
    }
  except Exception as e:
    return {"hata": f"Kredi hesaplama hatası: {str(e)}"}


def masraf_hesapla(
    ilan_id: str,
    kredi_kullanilacak_mi: bool = False,
    veri: dict | None = None,
) -> dict:
  try:
    no = _norm_id(ilan_id)
    ilanlar = {_norm_id(i["id"]): i for i in _get_ilanlar(veri) if "id" in i}
    ilan = ilanlar.get(no)

    if not ilan:
      return {"hata": f"{no} numaralı ilan bulunamadı."}

    fiyat = ilan.get("fiyat", 0)
    durum = ilan.get("tip", "satilik").lower()
    ilan_veren = ilan.get("ilan_veren", "").strip().lower()
    emlakci_mi = ilan_veren in {"emlakçı", "emlakci", "emlak ofisi", "ofis"}

    kalemler = {}
    toplam = 0.0

    if durum == "satilik":
      tapu_harci = round(fiyat * 0.02, 2)
      kalemler["tapu_harci_alici"] = tapu_harci
      toplam += tapu_harci

      if emlakci_mi:
        komisyon_kdvli = round(fiyat * 0.02 * 1.20, 2)
        kalemler["emlak_komisyonu_kdv_dahil"] = komisyon_kdvli
        toplam += komisyon_kdvli

      if kredi_kullanilacak_mi:
        ekspertiz = 5000.0
        kalemler["ekspertiz_ucreti"] = ekspertiz
        toplam += ekspertiz

    elif durum == "kiralik":
      depozito = round(fiyat * 2, 2)
      kalemler["depozito_ust_siniri"] = depozito
      toplam += depozito

      if emlakci_mi:
        ofis_bedeli = round(fiyat * 1.20, 2)
        kalemler["ofis_bedeli_kdv_dahil"] = ofis_bedeli
        toplam += ofis_bedeli

      ilk_kira = round(fiyat, 2)
      kalemler["ilk_ay_kira"] = ilk_kira
      toplam += ilk_kira

      aidat = ilan.get("aidat", 0)
      if aidat:
        aidat_tutar = round(aidat, 2)
        kalemler["ilk_ay_aidat"] = aidat_tutar
        toplam += aidat_tutar

    return {
        "id": no,
        "tip": durum,
        "kalemler": kalemler,
        "toplam_masraf": round(toplam, 2),
    }
  except Exception as e:
    return {"hata": f"Masraf hesaplanamadı: {str(e)}"}


def rehber_ara(sorgu: str, k: int = 3, veri: dict | None = None) -> list[dict]:
  try:
    if not sorgu or not sorgu.strip():
      return [{"hata": "Geçerli bir arama sorgusu girilmedi."}]

    rehber_metinleri = _get_rehber(veri)
    if not rehber_metinleri:
      return [{"hata": "Rehber veritabanı boş veya bulunamadı."}]

    sorgu_temiz = sorgu.lower().strip()
    kelimeler = [w for w in re.findall(r"\w+", sorgu_temiz) if len(w) > 1]
    puanli_sonuclar = []

    for idx, item in enumerate(rehber_metinleri):
      icerik = str(item.get("icerik", "")).lower()
      baslik = str(item.get("baslik", "")).lower()

      skor = 0
      if sorgu_temiz in baslik:
        skor += 10
      if sorgu_temiz in icerik:
        skor += 5

      for kelime in kelimeler:
        if kelime in baslik:
          skor += 3
        if kelime in icerik:
          skor += 1

      if skor > 0:
        puanli_sonuclar.append((
            skor,
            idx,
            {
                "baslik": item.get("baslik"),
                "icerik": item.get("icerik"),
                "kaynak": item.get("kaynak", "rehber.md"),
            },
        ))

    if not puanli_sonuclar:
      return [{
          "bilgi": "Aradığınız kritere uygun rehber kaydı bulunamadı.",
          "sonuc_sayisi": 0,
      }]

    puanli_sonuclar.sort(key=lambda x: (-x[0], x[1]))
    return [sonuc for _, _, sonuc in puanli_sonuclar[: max(0, k)]]
  except Exception as e:
    return [{"hata": f"Rehber araması sırasında hata oluştu: {str(e)}"}]
