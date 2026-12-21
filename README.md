## LezzetKapı (Hemen Kapında Yemek Asistanı) — Eren Özdoğan

Ekip: Eren Özdoğan (Mimari Tasarım, Deterministik Araçlar, RAG & Güvenlik)

[[[https://colab.research.google.com/assets/colab-badge.svg]](https://colab.research.google.com/github/ozdoganeren/Eren-Ozdogan-Final-Proje/blob/main/proje.ipynb)](https://colab.research.google.com/github/ozdoganeren/Eren-Ozdogan-Final-Proje/blob/main/projetest4.ipynb)

## Ne yaptık?

**LezzetKapı**, sipariş takibi yapan, gecikme/eksik/yanlış ürün telafilerini hesaplayan, restoran menü ve alerjen sorgularını yanıtlayan ve çok turlu konuşma bağlamını koruyan çok ajanlı bir yemek siparişi asistanıdır. Tüm finansal hesaplamalar, gecikme süreleri, alerjen filtreleri ve yetki kontrolleri halüsinasyonu önlemek amacıyla deterministik Python araçlarında gerçekleştirilmiş; `Qwen2.5-3B-Instruct` modeli yalnızca niyet yönlendirme, araç orkestrasyonu ve doğal dil üretimi için kullanılmıştır.

## Mimari

1. **Ön Kontroller & Bağlam Hafızası:** Acil alerjik reaksiyon belirtilerini deterministik olarak yakalayıp doğrudan **112 Acil Çağrı Merkezi** yönlendirmesi yapar; çok turlu konuşmalarda `bagimsiz_soru()` ile sipariş numarasını (`LK\d{4}`) korur.
2. **Dinamik Yönlendirici (Router):** Gelen talebi Regex yedek katmanıyla birlikte 4 uzman ajandan birine aktarır:
   - Sipariş Takip Ajanı: `siparis_sorgula()`, `politika_ara()`, `menu_ara()`
   - Telafi ve İade Ajanı: `telafi_hesapla()`
   - Menü ve Alerjen Ajanı: `menu_ara()`, `politika_ara()`
   - Politika (RAG) Ajanı: `politika_ara()` ( `paraphrase-multilingual-MiniLM-L12-v2` + `FAISS` )
3. **Çift Katmanlı Denetçi:** LLM tabanlı kalite denetçisi + kod tabanlı tutar ve yasaklı ifade doğrulaması (`tutar_dogrula`, `YASAKLI_IFADELER`) ile halüsinasyonları ve kesin alerjen garantisi ifadelerini engeller.

## Sonuçlar

| Değerlendirme Seti | Geçen | Yönlendirme Başarısı | İçerik Başarısı | Ort. Süre (sn) | Format Hatası |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Açık Testler** ( `v10final_acik.csv` ) | 12/14 | %100.0 | %85.7 | 21.3 | 0 |
| **Kendi Testlerimiz** ( `v10final_kendi.csv` ) | 10/15 | %93.3 | %66.7 | 22.3 | 0 |
| **RAG Değerlendirme** (13 soru) | Hit@1: **%85** | Hit@3: **%100** | — | — | — |

## Nasıl çalıştırılır?

1. Yukarıdaki **"Open in Colab"** rozetine tıklayın ve çalışma zamanı türünü **T4 GPU** olarak seçin.
2. Menüden **Çalışma Zamanı > Tümünü Çalıştır** seçeneğine tıklayın.
3. En alttaki Gradio hücresi çalıştığında üretilen canlı arayüz bağlantısı üzerinden sipariş, telafi, menü/alerjen ve politika sorgularını test edebilirsiniz.

## Bilinen sınırlamalar

- 3B parametreli yerel dil modeli ( `Qwen2.5-3B-Instruct` ), zaman zaman araç çıktısındaki sayısal tutarları (ör. `49` TL, `160` TL) veya eşik bilgilerini (`15 dakika`, `olağanüstü`) nihai yanıtta atlayabilmekte ve genel alerjen sorularında uygun ürünleri listelemekte zorlanabilmektedir.
- Çok ajanlı mimaride her turda Yönlendirici + Uzman + Denetçi LLM çağrıları yapıldığı için ortalama yanıt süresi ~21–22 saniye civarındadır.
