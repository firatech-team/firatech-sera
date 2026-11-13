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


def _kur_islem(monkeypatch, kayitli):
    giden, istekler = kur(monkeypatch, kayitli)
    yanit = {("POST", "/api/telegram/bildirim"): Cevap(200, {}),
             ("DELETE", "/api/telegram/kayit"): Cevap(200, {"silindi": True}),
             ("DELETE", "/api/telegram/seralar/7"): Cevap(200, {"ad": "Biber serası"}),
             ("PATCH", "/api/telegram/seralar/7"): Cevap(200, {"ad": "Domates serası 2"})}
    eski = bot.api

    def sahte(yontem, yol, **kw):
        if (yontem, yol) in yanit:
            istekler.append((yontem, yol, kw))
            return yanit[(yontem, yol)]
        return eski(yontem, yol, **kw)
    monkeypatch.setattr(bot, "api", sahte)
    return giden, istekler


KAYITLI = {"ciftci": "Mehmet", "ciftci_id": 1, "bildirim_acik": True,
           "seralar": [{"id": 7, "ad": "Biber serası", "urun": "biber", "don": None, "sicak": None}]}


def test_durdur_devam(monkeypatch):
    giden, istekler = _kur_islem(monkeypatch, KAYITLI)
    bot.isle(mesaj("/durdur"))
    bot.isle(mesaj("/devam"))
    acik = [kw["json"]["acik"] for y, yol, kw in istekler if yol == "/api/telegram/bildirim"]
    assert acik == [False, True] and "durduruldu" in giden[0][0] and "yeniden açık" in giden[1][0]


def test_sil_onay_ister_sonra_siler(monkeypatch):
    giden, istekler = _kur_islem(monkeypatch, KAYITLI)
    bot.isle(mesaj("/sil"))
    assert "Emin misiniz" in giden[-1][0] and not any(y == "DELETE" for y, *_ in istekler)
    bot.geri_cagirim({"id": "1", "message": {"chat": {"id": 42}}, "data": "sil:kayit"})
    assert ("DELETE", "/api/telegram/kayit") in [(y, yol) for y, yol, _ in istekler] and "silindi" in giden[-1][0]


def test_seralar_urun_degistir_ve_sil(monkeypatch):
    giden, istekler = _kur_islem(monkeypatch, KAYITLI)
    bot.isle(mesaj("/seralar"))
    dugmeler = giden[-1][1]["reply_markup"]["inline_keyboard"][0]
    assert [d["callback_data"] for d in dugmeler] == ["sera:urun:7", "sera:sil:7"]
    bot.geri_cagirim({"id": "1", "message": {"chat": {"id": 42}}, "data": "urunyap:7:domates"})
    assert "Domates serası 2" in giden[-1][0]
    bot.geri_cagirim({"id": "2", "message": {"chat": {"id": 42}}, "data": "sera:sil:7"})
    assert "silinsin mi" in giden[-1][0]
    bot.geri_cagirim({"id": "3", "message": {"chat": {"id": 42}}, "data": "sil:sera:7"})
    assert "silindi" in giden[-1][0]


def test_durum_uyarilar_kapaliysa_soyler():
    metin = bot.durum_metni({**KAYITLI, "bildirim_acik": False})
    assert "durdurulmuş" in metin


def test_web_kodu(monkeypatch):
    """/web: kodu backend doğrudan sohbete gönderir; bot yalnızca hata durumunda yazar."""
    giden, istekler = kur(monkeypatch, KAYITLI)
    sonuc = {"cevap": Cevap(200, {"durum": "gonderildi", "web_hesabi_var": False})}
    monkeypatch.setattr(bot, "api", lambda y, yol, **kw: istekler.append((y, yol, kw)) or sonuc["cevap"])
    bot.isle(mesaj("/web"))
    assert istekler[-1][:2] == ("POST", "/api/telegram/web-kodu") and istekler[-1][2]["json"] == {"chat_id": "42"}
    assert giden == []
    for kod, beklenen in [(404, "kayda bağlı değil"), (429, "15 dakika"), (500, "gönderilemedi")]:
        sonuc["cevap"] = Cevap(kod, {})
        bot.isle(mesaj("/web"))
        assert beklenen in giden[-1][0]
    sonuc["cevap"] = Cevap(200, {"durum": "hata"})
    bot.isle(mesaj("/web"))
    assert "gönderilemedi" in giden[-1][0]


def test_start_kod_cakismasi_dogru_mesaj(monkeypatch):
    """Kod başka Telegram'a bağlıysa (409) kullanıcıya doğru açıklama gider, "biraz sonra deneyin" değil."""
    giden, istekler = kur(monkeypatch)
    monkeypatch.setattr(bot, "api", lambda y, yol, **kw: Cevap(409, {}))
    bot.isle(mesaj("/start ABC123"))
    assert "zaten bir kayda bağlı" in giden[-1][0] and "biraz sonra" not in giden[-1][0]


def test_gonder_gecici_hatada_yeniden_dener(monkeypatch):
    """İlk deneme ağ hatası verirse mesaj kaybolmaz: yeniden denenir (komutun ikinci yazışta çalışması hatası)."""
    cagri = []

    def sahte_tg(yontem, **veri):
        cagri.append(yontem)
        if len(cagri) == 1:
            raise bot.httpx.ConnectError("kopuk")
        return {"ok": True}

    monkeypatch.setattr(bot, "tg", sahte_tg)
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    assert bot.gonder(42, "selam") is True and len(cagri) == 2


def test_api_baglanti_hatasinda_yeniden_dener(monkeypatch):
    cagri = []

    class SahteIstemci:
        def request(self, yontem, adres, **kw):
            cagri.append(adres)
            if len(cagri) == 1:
                raise bot.httpx.RemoteProtocolError("sunucu bağlantıyı kapattı")
            return Cevap(200, {"tamam": True})

    monkeypatch.setattr(bot, "_API", SahteIstemci())
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)
    assert bot.api("GET", "/api/telegram/durum").status_code == 200 and len(cagri) == 2


def test_islenemeyen_komutta_kullaniciya_haber_gider(monkeypatch):
    giden, _ = kur(monkeypatch)
    bot._hata_bildir({"message": mesaj("/seraekle")})
    assert "yeniden gönderin" in giden[-1][0]


def test_akis_kaybolunca_urun_dugmesi_sessiz_kalmaz(monkeypatch):
    """Bot yeniden başlayınca AKIS boşalır; eski ürün düğmesine basan kullanıcıya ne yapacağı söylenir."""
    giden, istekler = kur(monkeypatch)
    bot.geri_cagirim({"id": "1", "data": "urun:domates", "message": {"chat": {"id": 42}}})
    assert "süresi doldu" in giden[-1][0] and "/seraekle" in giden[-1][0] and "/kayit" in giden[-1][0]
    assert 42 not in bot.AKIS and istekler == []
    bot.geri_cagirim({"id": "2", "data": "bilinmeyen", "message": {"chat": {"id": 42}}})
    assert "artık geçerli değil" in giden[-1][0]


def test_durum_metni_anlik_sicaklik():
    """/durum her sera için şu anki sıcaklığı da verir: dış hava (tahmin) ve varsa taze sensör okuması."""
    sera = {"ad": "Sera 1", "urun": "domates", "don": None, "sicak": None}
    m = bot.durum_metni({"ciftci": "Ayşe", "seralar": [{**sera, "anlik": {"dis_c": 7.4, "ic_c": None}}]})
    assert "🌡 Şu an: dış hava 7.4°C (tahmin)" in m
    m = bot.durum_metni({"ciftci": "Ayşe", "seralar": [{**sera, "anlik": {"dis_c": 7.4, "ic_c": 12.13, "ic_kaynak": "cihaz"}}]})
    assert "sera içi 12.1°C (sensör) · dış hava 7.4°C (tahmin)" in m
    m = bot.durum_metni({"ciftci": "Ayşe", "seralar": [{**sera, "anlik": {"dis_c": -2.5, "demo": True}}]})
    assert "dış hava -2.5°C (demo senaryosu)" in m
    # veri yoksa (henüz hesap yapılmadı, eski backend) satır hiç çıkmaz
    assert "Şu an" not in bot.durum_metni({"ciftci": "Ayşe", "seralar": [sera, {**sera, "anlik": {}}]})
