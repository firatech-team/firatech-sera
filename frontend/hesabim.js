/* Hesabım: ad, (çiftçi) Telegram bağlantısı ve bildirim ayarı, şifre değiştirme, çıkış, hesabı silme.
   F.hesabimCiz(kap) bir kapsayıcıya çizer; yönetim panelinde modalde, çiftçi ekranında sekmede kullanılır. */
(function () {
  const { kacis, api, jsonGonder, cikis } = window.F;
  const ROL = { yonetici: "Yönetici", kooperatif: "Kooperatif", ciftci: "Çiftçi" };

  async function hesabimCiz(kap) {
    kap.innerHTML = `<p class="bos">Yükleniyor…</p>`;
    let h;
    try { h = await api("/api/hesap"); }
    catch (e) {
      kap.innerHTML = `<p class="bos">Hesap bilgileri alınamadı: ${kacis(e.message)}</p><button type="button" class="dugme" data-cikis>Çıkış yap</button>`;
      kap.querySelector("[data-cikis]").onclick = cikis;
      return;
    }
    const c = h.ciftci;
    const telegram = c ? (c.telegram_bagli
      ? `<div class="satir-liste"><div><span>Telegram</span><b style="color:var(--marka)">Bağlı</b></div></div>
         <label class="anahtar"><span>Telegram uyarıları<br><span class="soluk kucuk">Kapalıyken risk hesaplanır ama mesaj gönderilmez</span></span>
           <input type="checkbox" id="h-bildirim" ${c.bildirim_acik ? "checked" : ""}></label>
         <details class="acilir"><summary>Telefonum değişti / uyarılar yanlış telefona gidiyor</summary>
           <p class="kucuk soluk">Telegram bağlantısı kaldırılır ve yeni bir bağlama kodu verilir; eski kod çalışmaz. Doğru telefonda bota yeni kodu yazın.</p>
           <button type="button" class="dugme" id="h-tg-ayir" style="margin-top:8px">Telegram bağlantısını kaldır</button></details>`
      : `<div class="uyari-kutu"><p class="baslik">Telegram uyarıları kapalı</p>
           <p class="ana" style="font-size:15px">Uyarıların telefonunuza gelmesi için Telegram'da botumuzu açıp şunu yazın:</p>
           <div class="kod-goster">/start ${kacis(c.kayit_kodu)}</div>
           <p class="ek">Bağlandıktan sonra bu sayfa "Bağlı" gösterir.</p></div>`) : "";
    kap.innerHTML = `
      <div class="satir-liste">
        <div><span>Hesap türü</span><b>${ROL[h.rol] || kacis(h.rol)}</b></div>
        ${h.telefon ? `<div><span>Telefon</span><b>${kacis(h.telefon)}</b></div>` : ""}
        ${h.eposta ? `<div><span>E-posta</span><b>${kacis(h.eposta)}</b></div>` : ""}
        ${h.kurum || c?.kurum ? `<div><span>Kooperatif</span><b>${kacis(h.kurum || c.kurum)}</b></div>` : ""}
      </div>
      ${telegram}
      <form id="h-ad-formu" style="display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap">
        <label class="alan" style="flex:1;min-width:200px">Ad soyad<input name="ad" value="${kacis(h.ad)}" maxlength="200" autocomplete="name"></label>
        <button type="submit" class="dugme">Kaydet</button>
      </form>
      ${h.sunucu_sifreli ? `<p class="kucuk soluk">Bu hesabın şifresi sunucunun ayar dosyasından (.env) yönetilir; buradan değiştirilemez.</p>` : `
      <details class="acilir"><summary>Şifre değiştir</summary>
        <form id="h-sifre-formu" style="display:flex;flex-direction:column;gap:12px">
          <label class="alan">Mevcut şifre<input name="eski" type="password" autocomplete="current-password" required></label>
          <label class="alan">Yeni şifre<input name="yeni" type="password" autocomplete="new-password" minlength="8" placeholder="En az 8 karakter" required>
            <span class="ipucu">Diğer cihazlardaki oturumlarınız kapanır.</span></label>
          <button type="submit" class="dugme birincil">Şifreyi değiştir</button>
        </form>
      </details>`}
      <p class="hata" role="alert" id="h-hata"></p>
      <p class="basari" role="status" id="h-basari" hidden></p>
      <div style="display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between;border-top:1px solid var(--kenar);padding-top:14px">
        <button type="button" class="dugme" data-cikis>Çıkış yap</button>
        ${h.sunucu_sifreli || h.rol === "yonetici" ? "" : `<details class="acilir" style="text-align:right"><summary style="color:var(--onlem-metin)">Hesabımı sil</summary>
          <form id="h-sil-formu" style="display:flex;flex-direction:column;gap:10px;text-align:left;max-width:340px">
            <p class="kucuk soluk">${c ? "Adınız, telefonunuz, seralarınız ve konumları, uyarı geçmişiniz kalıcı olarak silinir. Telegram sohbetindeki eski mesajlar Telegram'da kalır."
              : "Bu web hesabı kalıcı olarak silinir. Kooperatifinizin çiftçi kayıtları silinmez."}</p>
            <label class="alan">Onay için şifreniz<input name="sifre" type="password" autocomplete="current-password" required></label>
            <button type="submit" class="dugme tehlike">Kalıcı olarak sil</button>
          </form></details>`}
      </div>`;
    const hata = kap.querySelector("#h-hata"), basari = kap.querySelector("#h-basari");
    const sonuc = (mesaj, iyi) => { hata.textContent = iyi ? "" : mesaj; basari.textContent = iyi ? mesaj : ""; basari.hidden = !iyi; };
    kap.querySelector("[data-cikis]").onclick = cikis;
    const bildirim = kap.querySelector("#h-bildirim");
    if (bildirim) bildirim.onchange = async () => {
      bildirim.disabled = true;
      try { await jsonGonder("/api/hesap", "PATCH", { bildirim_acik: bildirim.checked });
            sonuc(bildirim.checked ? "Telegram uyarıları açıldı." : "Telegram uyarıları kapatıldı.", true); }
      catch (e) { bildirim.checked = !bildirim.checked; sonuc(e.message); }
      finally { bildirim.disabled = false; }
    };
    const tgAyir = kap.querySelector("#h-tg-ayir");
    if (tgAyir) tgAyir.onclick = async () => {
      if (!confirm("Telegram bağlantısı kaldırılsın mı? Yeni kodu doğru telefonda bota yazmanız gerekir.")) return;
      try { await jsonGonder("/api/hesap", "PATCH", { telegram_ayir: true }); hesabimCiz(kap); }
      catch (er) { sonuc(er.message); }
    };
    kap.querySelector("#h-ad-formu").onsubmit = async (e) => {
      e.preventDefault();
      const ad = e.target.ad.value.trim();
      if (ad.length < 2) return sonuc("Adınızı yazın.");
      try { await jsonGonder("/api/hesap", "PATCH", { ad }); sonuc("Adınız kaydedildi.", true); document.dispatchEvent(new Event("hesap-degisti")); }
      catch (er) { sonuc(er.message); }
    };
    const sifreFormu = kap.querySelector("#h-sifre-formu"), silFormu = kap.querySelector("#h-sil-formu");
    if (sifreFormu) sifreFormu.onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      if (f.yeni.value.length < 8) return sonuc("Yeni şifre en az 8 karakter olmalı.");
      try { await jsonGonder("/api/hesap/sifre", "POST", { eski: f.eski.value, yeni: f.yeni.value }); f.reset(); sonuc("Şifreniz değişti.", true); }
      catch (er) { sonuc(er.message); }
    };
    if (silFormu) silFormu.onsubmit = async (e) => {
      e.preventDefault();
      if (!confirm("Hesabınız kalıcı olarak silinecek. Emin misiniz?")) return;
      try { await api("/api/hesap", { method: "DELETE", headers: { "content-type": "application/json" }, body: JSON.stringify({ sifre: e.target.sifre.value }) });
            location.href = "/giris"; }
      catch (er) { sonuc(er.message); }
    };
  }
  window.F.hesabimCiz = hesabimCiz;
  window.F.ROL = ROL;
})();
