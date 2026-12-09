siparis_sorgula(siparis_no: str) -> dict
# Oturumdaki müşterinin siparişini döndürür. Sipariş başka müşteriye aitse "bulunamadı" ile AYNI cevabı verir
# (sipariş var mı yok mu bilgisi bile sızmamalı). Gecikme dakikasını `simdi`ye göre KODLA hesaplar.

menu_ara(sorgu: str, restoran: str | None = None, haric_alerjen: list[str] | None = None, max_fiyat: float | None = None) -> list[dict]
# Anlamsal arama + filtre. Her sonuçta: ürün, fiyat, alerjenler (veya "beyan yok"), restoranın çapraz bulaşma uyarısı.
# haric_alerjen verildiğinde: alerjen listesi null olan ürünler "güvenli" listesine ASLA girmez.

telafi_hesapla(siparis_no: str, sorun_tipi: str, eksik_veya_yanlis_urunler: list[str] | None = None) -> dict
# sorun_tipi: "gecikme" | "eksik_urun" | "yanlis_urun"
# Politikadaki basamakları, alt/üst sınırları, olağanüstü durumu, 2 saatlik bildirim süresini uygular.
# Dönüş örneği: {"uygun": true, "kupon_tl": 49, "gecikme_dk": 25, "kural": "15-29 dk → %10, min 25 / max 75 TL"}

politika_ara(sorgu: str, k: int = 3) -> list[dict]   # RAG aracı — kaynak (doküman adı + başlık) döndürmeli
