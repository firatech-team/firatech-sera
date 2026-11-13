/* Giriş, kayıt ve şifre sayfaları. Sunucu hata mesajlarını Türkçe döndürür; burada olduğu gibi gösterilir. */
(function () {
  const sonraki = (yonlendir) => {
    const sonra = new URLSearchParams(location.search).get("sonra");
    // yalnızca site içi panel adresine dön (açık yönlendirme olmasın)
    return sonra && /^\/panel(\/|$)/.test(sonra) ? sonra : (yonlendir || "/panel/");
  };
  const hataMetni = async (r) => {
    try {
      const v = await r.json();
      if (Array.isArray(v.detail)) return v.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(", ");
      return v.detail || "İşlem yapılamadı";
    } catch (e) { return "Sunucuya ulaşılamadı"; }
  };
  const gonder = async (form, yol, govde) => {
    const hata = form.querySelector(".hata"), dugme = form.querySelector("button[type=submit]");
    if (hata) hata.textContent = "";
    dugme.disabled = true;
    try {
      const r = await fetch(yol, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(govde) });
      if (!r.ok) throw new Error(await hataMetni(r));
      return await r.json();
    } catch (e) {
      if (hata) hata.textContent = e.message === "Failed to fetch" ? "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin." : e.message;
      return null;
    } finally { dugme.disabled = false; }
  };

  /* ---- giriş ---- */
  const giris = document.getElementById("giris-formu");
  if (giris) {
    giris.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = giris.elements;
      if (!f.kullanici.value.trim() || !f.sifre.value) { giris.querySelector(".hata").textContent = "Telefon/e-posta ve şifreyi yazın."; return; }
      const v = await gonder(giris, "/api/giris", { kullanici: f.kullanici.value.trim(), sifre: f.sifre.value });
      if (v) location.href = sonraki(v.yonlendir); else f.sifre.select();
    });
  }

  /* ---- kayıt ---- */
  const kayit = document.getElementById("kayit-formu");
  if (kayit) {
    const turGuncelle = () => {
      const tur = kayit.elements.tur.value;
      kayit.querySelectorAll("[data-tur]").forEach((el) => { el.hidden = el.dataset.tur !== tur; });
    };
    kayit.querySelectorAll("input[name=tur]").forEach((r) => r.addEventListener("change", turGuncelle));
    if (new URLSearchParams(location.search).get("tur") === "kurum") kayit.elements.tur.value = "kurum";
    turGuncelle();
    kayit.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = kayit.elements, tur = f.tur.value, hata = kayit.querySelector(".hata");
      if (!f.kvkk.checked) { hata.textContent = "Devam etmek için aydınlatma metnini onaylayın."; return; }
      if (f.sifre.value.length < 8) { hata.textContent = "Şifre en az 8 karakter olmalı."; return; }
      const govde = { tur, ad: f.ad.value.trim(), sifre: f.sifre.value, kvkk: true };
      if (tur === "ciftci") Object.assign(govde, { telefon: f.telefon.value, kayit_kodu: f.kayit_kodu.value.trim() || null });
      else Object.assign(govde, { eposta: f.eposta.value.trim(), kurum_adi: f.kurum_adi.value.trim(), kurum_turu: f.kurum_turu.value });
      const v = await gonder(kayit, "/api/hesap/kayit", govde);
      if (!v) return;
      if (v.onay_bekliyor) {
        const b = kayit.querySelector(".basari");
        b.textContent = "Başvurunuz alındı. Yönetici onaylayınca bu e-posta ve şifreyle giriş yapabilirsiniz.";
        b.hidden = false;
        kayit.querySelector("button[type=submit]").disabled = true;
      } else location.href = v.yonlendir;
    });
  }

  /* ---- Telegram koduyla şifre ---- */
  const kodFormu = document.getElementById("kod-formu");
  const sifre = document.getElementById("sifre-formu");
  if (kodFormu) {
    kodFormu.addEventListener("submit", async (e) => {
      e.preventDefault();
      const m = document.getElementById("kod-mesaj");
      m.hidden = true;
      const v = await gonder(kodFormu, "/api/hesap/kod-iste", { telefon: kodFormu.elements.telefon.value });
      m.textContent = v ? v.mesaj : "Kod şu an gönderilemedi. Bota /web yazarak da kod alabilirsiniz.";
      m.hidden = false;
      if (v && !sifre.elements.telefon.value) sifre.elements.telefon.value = kodFormu.elements.telefon.value;
      sifre.elements.kod.focus();
    });
  }
  if (sifre) {
    sifre.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = sifre.elements, hata = sifre.querySelector(".hata");
      if (!/^\d{8}$/.test(f.kod.value.replace(/\D/g, ""))) { hata.textContent = "Telegram'a gelen 8 haneli kodu yazın."; return; }
      if (f.sifre.value.length < 8) { hata.textContent = "Şifre en az 8 karakter olmalı."; return; }
      const v = await gonder(sifre, "/api/hesap/telegram-sifre", { kod: f.kod.value, telefon: f.telefon.value, sifre: f.sifre.value });
      if (v) location.href = v.yonlendir;
    });
  }
})();
