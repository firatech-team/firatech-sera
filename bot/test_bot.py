"""Bot akış testleri: Telegram ve backend çağrıları sahte nesnelerle değiştirilir (ağ yok)."""
import bot


class Cevap:
    def __init__(self, kod, veri=None):
        self.status_code, self._veri, self.text = kod, veri or {}, ""

    def json(self):
        return self._veri


def kur(monkeypatch, kayitli=None):
    giden, istekler = [], []
    monkeypatch.setattr(bot, "gonder", lambda chat_id, metin, **ek: giden.append((metin, ek)))
    monkeypatch.setattr(bot, "tg", lambda *a, **k: {})

    def sahte_api(yontem, yol, **kw):
        istekler.append((yontem, yol, kw))
        if yol == "/api/telegram/durum":
            return Cevap(200, kayitli) if kayitli else Cevap(404)
        if yol in ("/api/register-farmer",) or yol.endswith("/seralar"):
            return Cevap(201, {"ciftci_id": 1})
        return Cevap(404)

    monkeypatch.setattr(bot, "api", sahte_api)
    bot.AKIS.clear()
    return giden, istekler


def mesaj(metin=None, konum=None):
    m = {"chat": {"id": 42}}
    if metin is not None:
        m["text"] = metin
    if konum:
        m["location"] = {"latitude": konum[0], "longitude": konum[1]}
    return m


def test_kayit_akisi_uctan_uca(monkeypatch):
    giden, istekler = kur(monkeypatch)
    bot.isle(mesaj("/kayit"))
    bot.isle(mesaj("Ayşe Demir"))
    assert "hangi ürün" in giden[-1][0] and "inline_keyboard" in giden[-1][1]["reply_markup"]
    bot.geri_cagirim({"id": "1", "data": "urun:biber", "message": {"chat": {"id": 42}}})
    assert bot.AKIS[42]["adim"] == "konum"
    bot.isle(mesaj(konum=(36.356, 30.281)))
    yontem, yol, kw = istekler[-1]
    assert yol == "/api/register-farmer"
    assert kw["json"]["ad"] == "Ayşe Demir" and kw["json"]["telegram_chat_id"] == "42"
    assert kw["json"]["seralar"][0] == {"ad": "Biber serası", "urun": "biber", "enlem": 36.356, "boylam": 30.281}
    assert giden[-1][0].startswith("✅") and 42 not in bot.AKIS


def test_kayitli_ciftci_sera_ekler(monkeypatch):
    giden, istekler = kur(monkeypatch, kayitli={"ciftci": "Ayşe", "ciftci_id": 7, "seralar": []})
    bot.isle(mesaj("/kayit"))
    assert "Zaten kayıtlısınız" in giden[-1][0]
    bot.isle(mesaj("/seraekle"))
    bot.geri_cagirim({"id": "1", "data": "urun:domates", "message": {"chat": {"id": 42}}})
    bot.isle(mesaj(konum=(36.35, 30.29)))
    assert istekler[-1][1] == "/api/ciftciler/7/seralar"


def test_iptal_ve_beklenmeyen_konum(monkeypatch):
    giden, _ = kur(monkeypatch)
    bot.isle(mesaj("/kayit"))
    bot.isle(mesaj("/iptal"))
    assert 42 not in bot.AKIS
    bot.isle(mesaj(konum=(36.35, 30.29)))
    assert "devam eden bir kayıt yok" in giden[-1][0]


def test_durum_metni():
    metin = bot.durum_metni({"ciftci": "Ayşe", "seralar": [{
        "ad": "Sera 1", "urun": "domates",
        "don": {"seviye": "yüksek", "skor": 0.82, "ilk_pencere": {"baslangic": "2026-11-12T02:00", "bitis": "2026-11-12T06:00"}},
        "sicak": None}]})
    assert "🔴 yüksek (0.82) · Per 12.11 02:00–06:00" in metin and "henüz hesaplanmadı" in metin


def test_durum_araligi_gun_ve_tarih_gosterir():
    import bot
    assert bot._aralik("2026-11-12T00:00", "2026-11-12T07:00") == "Per 12.11 00:00–07:00"
    assert bot._aralik("2026-11-11T21:00", "2026-11-12T10:00") == "Çar 11.11 21:00 – Per 12.11 10:00"


def test_durum_metni_kademe():
    metin = bot.durum_metni({"ciftci": "Ayşe", "seralar": [{
        "ad": "Sera 1", "urun": "domates",
        "don": {"seviye": "orta", "skor": 0.4, "ilk_pencere": {"baslangic": "2026-11-12T02:00", "bitis": "2026-11-12T06:00",
                                                               "kademe": "takip"}},
        "sicak": {"seviye": "yüksek", "skor": 0.9, "ilk_pencere": {"baslangic": "2026-11-12T13:00", "bitis": "2026-11-12T16:00",
                                                                   "kademe": "onlem"}}}]})
    assert "Per 12.11 02:00–06:00 · takip edin" in metin and "Per 12.11 13:00–16:00 · önlem alın" in metin
