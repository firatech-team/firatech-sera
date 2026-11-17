/* Çiftçi ekranları: Seralarım, sera detayı, uyarılar, hesabım. Adres çubuğu: #seralar, #sera=ID, #uyarilar, #hesap.
   Sunucu yalnızca bu çiftçinin seralarını döndürür (rol bazlı kapsam). */
(function () {
  const { $, kacis, derece, saat, gunSaat, gunUzun, pencereCumlesi, seraDurumu, api, jsonGonder, OLAY, DURUM, SIRA } = window.F;
  const durum = { veri: null, ozet: null, ben: null, grafik: null, seraId: null };
  const URUN_IKON = { domates: "🍅", biber: "🫑", salatalik: "🥒" };

  function ozetSeritCiz(liste) {
    const uyariSayisi = liste.filter((s) => s.durum === "onlem" || s.durum === "takip").length;
    const yakin = liste.map((s) => s.pencere).filter(Boolean).sort((a, b) => (a.baslangic < b.baslangic ? -1 : 1))[0];
    const ilk = liste[0] && liste[0].p;
    const cipler = [];
    if (ilk) cipler.push(`<span class="ozet-cip" id="hava-cip">📍 ${kacis(ilk.ilce || "–")}</span>`);
    cipler.push(`<span class="ozet-cip"><b>${liste.length}</b> sera</span>`);
    cipler.push(uyariSayisi ? `<span class="ozet-cip vurgu"><b>${uyariSayisi}</b> uyarı</span>` : `<span class="ozet-cip">Risk yok</span>`);
    if (yakin) cipler.push(`<span class="ozet-cip">En yakın risk: ${gunUzun(yakin.baslangic)} ${saat(yakin.baslangic)}</span>`);
    $("ozet-serit").innerHTML = cipler.join("");
    if (ilk) api(`/api/seralar/${ilk.id}/canli`).then((cv) => {
      if (cv && cv.dis && cv.dis.sicaklik_c != null && $("hava-cip")) $("hava-cip").innerHTML = `📍 ${kacis(ilk.ilce || "")} · ${F.sayi(cv.dis.sicaklik_c)}°`;
    }).catch(() => {});
  }

  async function yukle() {
    const [veri, ozet] = await Promise.all([api("/api/risk-map?olay=hepsi"), api("/api/ozet")]);
    durum.veri = veri; durum.ozet = ozet;
  }
  const seralar = () => durum.veri.features.map((f) => ({ p: f.properties, ...seraDurumu(f.properties, "hepsi") }))
    .sort((a, b) => (SIRA[b.durum] - SIRA[a.durum]) || a.p.ad.localeCompare(b.p.ad, "tr"));

  /* ---------------- Seralarım ---------------- */
  function seralarCiz() {
    $("bugun").textContent = F.bugunMetni();
    const liste = seralar();
    const enOnemli = liste.find((s) => s.durum === "onlem") || liste.find((s) => s.durum === "takip");
    if (!liste.length) {
      $("ozet-kutu").innerHTML = `<div class="uyari-kutu yok"><p class="baslik">Hoş geldiniz</p>
        <p class="ana">Henüz seranız yok. Sağ üstteki + düğmesiyle seranızı ekleyin; riski hemen hesaplayalım.</p></div>`;
    } else if (enOnemli) {
      const s = enOnemli, ad = s.p.ad;
      const ana = s.durum === "onlem"
        ? `${kacis(ad)}: ${kacis(pencereCumlesi(s.pencere, s.olay, s.esik))} Önlem alın.`
        : `${kacis(ad)}: ${kacis(pencereCumlesi(s.pencere, s.olay, s.esik))} Şimdilik önlem gerekmiyor, takipte kalın.`;
      $("ozet-kutu").innerHTML = `<div class="uyari-kutu ${s.durum}"><p class="baslik">${DURUM[s.durum]} · ${OLAY[s.olay]}</p>
        <p class="ana">${ana}</p><p class="ek">${s.durum === "onlem" ? "Ayrıntı ve ne yapacağınız için seraya dokunun."
          : "Tahmin netleşirse \"önlem alın\" uyarısı Telegram'a da gelir."}</p></div>`;
    } else {
      $("ozet-kutu").innerHTML = `<div class="uyari-kutu yok"><p class="baslik">Önümüzdeki ${durum.ozet.tahmin_gun} gün</p>
        <p class="ana">Seralarınız için don ya da aşırı sıcak riski görünmüyor.</p></div>`;
    }
    if (liste.length) ozetSeritCiz(liste); else $("ozet-serit").innerHTML = "";
    $("sera-listesi").innerHTML = liste.map(({ p, durum: d, pencere }) => {
      const ne = d === "veri_yok" ? "Hesaplanıyor" : DURUM[d] + (pencere ? ` · ${gunUzun(pencere.baslangic)} ${saat(pencere.baslangic)}` : "");
      const ic = p.sensor && p.sensor.ic_sicaklik_c != null
        ? `<span class="sag"><span class="sicaklik">${F.sayi(p.sensor.ic_sicaklik_c)}°</span><small>sera içi</small></span>` : "";
      const ikon = URUN_IKON[p.urun] || "🌱";
      const rozet = d === "veri_yok" ? "" : `<span class="etiket ${d}">${DURUM[d]}</span>`;
      return `<a class="sera-kart" href="#sera=${p.id}"><span class="sera-ikon" aria-hidden="true">${ikon}</span>
        <span class="orta"><span class="ad">${kacis(p.ad)}${rozet}</span><span class="alt">${kacis(F.buyuk(p.urun_adi))} · ${ne}</span></span>${ic}</a>`;
    }).join("");
    telegramKartCiz();
  }
  async function telegramKartCiz() {
    let h; try { h = await api("/api/hesap"); } catch (e) { $("telegram-kart").innerHTML = ""; return; }
    const c = h.ciftci;
    if (!c) { $("telegram-kart").innerHTML = ""; return; }
    $("telegram-kart").innerHTML = c.telegram_bagli
      ? `<div class="kart" style="display:flex;align-items:center;gap:12px;padding:12px 14px">
          <svg class="ikon" viewBox="0 0 24 24" aria-hidden="true" style="color:var(--marka)"><path d="M21 4L3 11l6 2.5M21 4l-4 16-8-6.5M21 4L9 13.5V19l3-3"/></svg>
          <span style="flex:1;font-size:14px">Telegram uyarıları ${c.bildirim_acik ? "açık" : "kapalı"}</span><a href="#hesap" style="font-size:14px;font-weight:600;text-decoration:none;padding:10px 0">Ayarlar</a></div>`
      : `<div class="uyari-kutu"><p class="baslik">Telegram uyarılarını açın</p>
          <p class="ana" style="font-size:15px">Uyarıların telefonunuza mesaj olarak gelmesi için Telegram'da botumuzu açıp şunu yazın:</p>
          <div class="kod-goster">/start ${kacis(c.kayit_kodu)}</div></div>`;
  }

  /* ---------------- Sera detayı ---------------- */
  async function seraCiz(id) {
    durum.seraId = id;
    $("d-hata").textContent = "";
    const f = durum.veri.features.find((x) => x.properties.id === id);
    if (!f) { $("d-ad").textContent = "Sera bulunamadı"; $("d-alt").textContent = ""; ["d-uyari", "d-simdi", "d-pencereler", "d-esikler"].forEach((x) => ($(x).innerHTML = "")); return; }
    const p = f.properties, s = seraDurumu(p, "hepsi");
    $("d-ad").textContent = p.ad;
    $("d-alt").textContent = `${F.buyuk(p.urun_adi)} · ${p.ilce}`;
    $("d-urun").value = p.urun;
    $("d-uyari").innerHTML = s.pencere
      ? `<div class="uyari-kutu ${s.durum}"><span class="etiket ${s.durum}">${DURUM[s.durum]}</span>
          <p class="ana" style="margin-top:10px">${kacis(pencereCumlesi(s.pencere, s.olay, s.esik))}</p>
          <p class="ek">${s.durum === "onlem" ? `${s.pencere.model_sayisi || 2} hava modeli eşiği aşıyor. Telegram'a gelen uyarıdaki önlemleri uygulayın.`
            : `3 hava modelinden ${s.pencere.model_sayisi || 1}'i eşiğe yaklaşıyor. Önlem için en az 2 modelin aynı şeyi söylemesini bekliyoruz.`}</p></div>`
      : `<div class="uyari-kutu yok"><p class="baslik">Sorun yok</p><p class="ana">Önümüzdeki ${durum.ozet.tahmin_gun} günde don ya da aşırı sıcak eşiğine yaklaşılmıyor.</p></div>`;
    let d, cv;
    try { [d, cv] = await Promise.all([api(`/api/seralar/${id}/risk`), api(`/api/seralar/${id}/canli`).catch(() => null)]); }
    catch (e) { $("d-hata").textContent = "Ayrıntılar alınamadı: " + e.message; return; }
    if (durum.seraId !== id) return;
    const sn = cv?.sensor, dis = cv?.dis;
    $("d-simdi").innerHTML = `<div class="sk"><div class="b">Sera içi</div><div class="d">${sn ? derece(sn.ic_sicaklik_c) : "–"}</div><div class="e">${sn ? (sn.kaynak === "simulasyon" ? "simülasyon" : sn.cevrimici ? sn.yas_dk + " dk önce" : "cihaz çevrim dışı") : "sensör yok"}</div></div>
      <div class="sk"><div class="b">Nem</div><div class="d">${sn && sn.ic_nem_yuzde != null ? "%" + Math.round(sn.ic_nem_yuzde) : "–"}</div><div class="e">sera içi</div></div>
      <div class="sk"><div class="b">Dışarısı</div><div class="d">${dis ? derece(dis.sicaklik_c) : "–"}</div><div class="e">${dis ? "şimdi" : "alınamadı"}</div></div>`;
    durum.grafik = F.grafikCiz($("d-grafik"), d, ["don", "sicak"].filter((o) => d.olaylar[o]), cv, durum.grafik, true);
    $("d-grafik-baslik").textContent = `Önümüzdeki ${durum.ozet.tahmin_gun} gün`;
    $("d-grafik-not").textContent = (d.olaylar.don || d.olaylar.sicak)?.kalibrasyon ? "sera içi tahmin" : "dış hava tahmini";
    const pencereler = ["don", "sicak"].flatMap((o) => (d.olaylar[o]?.pencereler || []).map((x) => ({ ...x, olay: o, esik: d.olaylar[o].esik_c })))
      .sort((a, b) => a.baslangic < b.baslangic ? -1 : 1);
    $("d-pencereler").innerHTML = pencereler.length > 1 ? pencereler.map((x) => {
      const k = x.kademe || "onlem";
      return `<div class="pencere"><div class="ust"><span>${OLAY[x.olay]}</span><span class="etiket ${k}">${DURUM[k]}</span></div>
        <div style="margin-top:4px">${kacis(pencereCumlesi(x, x.olay, x.esik))}</div></div>`;
    }).join("") : "";
    $("d-esikler").innerHTML = `<div><span>Don eşiği</span><b>${derece(d.olaylar.don?.esik_c)}</b></div>
      <div><span>Aşırı sıcak eşiği</span><b>${derece(d.olaylar.sicak?.esik_c)}</b></div>
      ${sn ? `<div><span>Isıtıcı</span><b>${sn.isitici_acik ? "Açık" : "Kapalı"}</b></div>` : ""}
      <div><span>Son hesap</span><b>${gunSaat((d.olaylar.don || d.olaylar.sicak)?.hesaplama_zamani)}</b></div>`;
  }
  $("d-urun-kaydet").onclick = async () => {
    try { await jsonGonder(`/api/seralar/${durum.seraId}`, "PATCH", { urun: $("d-urun").value });
          await yukle(); setTimeout(async () => { await yukle(); git(); }, 2500); git(); }
    catch (e) { $("d-hata").textContent = "Kaydedilemedi: " + e.message; }
  };
  $("d-sil").onclick = async () => {
    if (!confirm(`"${$("d-ad").textContent}" ve geçmiş uyarıları kalıcı olarak silinsin mi?`)) return;
    try { await api(`/api/seralar/${durum.seraId}`, { method: "DELETE" }); await yukle(); location.hash = "#seralar"; }
    catch (e) { $("d-hata").textContent = "Silinemedi: " + e.message; }
  };

  /* ---------------- Uyarılar ---------------- */
  function uyarilarCiz() {
    const b = durum.ozet.son_bildirimler;
    $("uyari-listesi").innerHTML = b.length ? b.map((x) => `<li><div class="ust"><span><b>${kacis(x.sera)}</b> · ${OLAY[x.olay] || kacis(x.olay)}</span>
      <span>${gunSaat(x.zaman)}</span></div><div class="metin">${kacis(x.mesaj)}</div></li>`).join("")
      : `<li class="bos">Henüz uyarı yok. Risk yaklaştığında burada ve Telegram'da görünür.</li>`;
  }

  /* ---------------- sera ekle (tek nokta ya da dikdörtgen alan) ---------------- */
  let ekleHarita = null, ekleIsaret = null, konum = null;          // tek nokta (ya da çizilen alanın merkezi)
  let cizimModu = "nokta", koseIlk = null, alanDikdortgen = null, alanPoligon = null;
  const konumYaz = (lat, lng) => {
    konum = [lat, lng];
    if (ekleIsaret) ekleIsaret.setLatLng(konum); else ekleIsaret = L.marker(konum).addTo(ekleHarita);
    $("konum-yazi").textContent = `Seçilen konum: ${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  };
  const noktaTemizle = () => { konum = null; if (ekleIsaret) { ekleHarita.removeLayer(ekleIsaret); ekleIsaret = null; } };
  const alaniTemizle = () => {
    koseIlk = null; alanPoligon = null; konum = null;
    if (alanDikdortgen) { ekleHarita.removeLayer(alanDikdortgen); alanDikdortgen = null; }
  };
  const yaziGuncelle = () => {
    if (cizimModu === "nokta") { $("konum-yazi").textContent = konum ? `Seçilen konum: ${konum[0].toFixed(5)}, ${konum[1].toFixed(5)}` : "Haritada seranızın üstüne dokunun."; return; }
    $("konum-yazi").textContent = alanPoligon ? "Alan çizildi. Değiştirmek için yeni köşeler seçin ya da temizleyin."
      : koseIlk ? "Şimdi karşı köşeye dokunun." : "Tarlanızın bir köşesine, sonra karşı köşesine dokunun.";
  };
  const haritaTik = (e) => {
    const { lat, lng } = e.latlng;
    if (cizimModu === "nokta") { alaniTemizle(); konumYaz(lat, lng); return; }
    noktaTemizle();
    if (!koseIlk) { koseIlk = [lat, lng]; yaziGuncelle(); return; }
    const sinir = L.latLngBounds(koseIlk, [lat, lng]);
    if (alanDikdortgen) ekleHarita.removeLayer(alanDikdortgen);
    alanDikdortgen = L.rectangle(sinir, { color: "#2e7d32", weight: 2, fillOpacity: 0.15 }).addTo(ekleHarita);
    const g = sinir.getSouthWest(), k = sinir.getNorthEast(), m = sinir.getCenter();
    alanPoligon = { type: "Polygon", coordinates: [[[g.lng, g.lat], [k.lng, g.lat], [k.lng, k.lat], [g.lng, k.lat], [g.lng, g.lat]]] };
    konum = [m.lat, m.lng];                                        // merkez konum olarak da gönderilir
    koseIlk = null; yaziGuncelle();
  };
  const moduAyarla = (m) => { cizimModu = m; $("btn-alan-temizle").style.display = m === "alan" ? "" : "none"; yaziGuncelle(); };
  document.querySelectorAll('input[name="konum-mod"]').forEach((r) => r.addEventListener("change", () => { if (r.checked) moduAyarla(r.value); }));
  $("btn-alan-temizle").onclick = () => { alaniTemizle(); yaziGuncelle(); };
  $("btn-sera-ekle").onclick = () => {
    const f = $("ekle-formu"); f.reset(); f.querySelector(".hata").textContent = ""; f.querySelector("button[type=submit]").disabled = false;
    $("ekle-modal").showModal();
    if (!ekleHarita) {
      ekleHarita = L.map("ekle-harita").setView([36.356, 30.288], 13);
      L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        { maxZoom: 19, attribution: "Görüntü &copy; Esri" }).addTo(ekleHarita);
      ekleHarita.on("click", haritaTik);
    }
    noktaTemizle(); alaniTemizle(); moduAyarla("nokta");          // f.reset() radyoyu "nokta"ya aldı
    const ilk = durum.veri.features[0];
    ekleHarita.setView(ilk ? ilk.properties.merkez : [36.356, 30.288], ilk ? 15 : 13);
    setTimeout(() => ekleHarita.invalidateSize(), 50);
  };
  $("btn-konumum").onclick = () => {
    const nokta = document.querySelector('input[name="konum-mod"][value="nokta"]');
    if (nokta) { nokta.checked = true; moduAyarla("nokta"); }
    alaniTemizle();
    if (!navigator.geolocation) { $("konum-yazi").textContent = "Tarayıcınız konum vermiyor; haritada seçin."; return; }
    $("konum-yazi").textContent = "Konum alınıyor…";
    navigator.geolocation.getCurrentPosition((p) => { konumYaz(p.coords.latitude, p.coords.longitude); ekleHarita.setView(konum, 16); },
      () => { $("konum-yazi").textContent = "Konum alınamadı; haritada seranızın üstüne dokunun."; }, { enableHighAccuracy: true, timeout: 10000 });
  };
  $("ekle-formu").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, hata = f.querySelector(".hata"), dugme = f.querySelector("button[type=submit]");
    hata.textContent = "";
    if (!f.ad.value.trim()) return (hata.textContent = "Sera adını yazın.");
    if (!konum) return (hata.textContent = cizimModu === "alan" ? "Tarlanızın iki köşesine dokunarak alanı çizin." : "Haritada seranızın yerine dokunun ya da konumunuzu kullanın.");
    dugme.disabled = true;
    const govde = { ad: f.ad.value.trim(), urun: f.urun.value, enlem: +konum[0].toFixed(6), boylam: +konum[1].toFixed(6) };
    if (alanPoligon) govde.poligon = alanPoligon;
    try {
      const v = await jsonGonder(`/api/ciftciler/${durum.ben.ciftci_id}/seralar`, "POST", govde);
      $("ekle-modal").close();
      await yukle(); location.hash = `#sera=${v.sera_id}`; git();
      setTimeout(async () => { await yukle(); git(); }, 3000);     // ilk risk hesabı arka planda biter
    } catch (er) { hata.textContent = er.message; dugme.disabled = false; }
  });
  document.querySelectorAll("dialog").forEach((d) => {
    d.querySelectorAll("[data-kapat]").forEach((b) => b.addEventListener("click", () => d.close()));
  });

  /* ---------------- yönlendirme ---------------- */
  function git(kaydir = true) {
    if (!durum.veri) return;
    const h = location.hash || "#seralar";
    const m = h.match(/^#sera=(\d+)/);
    const ekran = m ? "sera" : ({ "#uyarilar": "uyarilar", "#hesap": "hesap" }[h] || "seralar");
    document.querySelectorAll("[data-ekran]").forEach((s) => { s.hidden = s.dataset.ekran !== ekran; });
    document.querySelectorAll(".alt-menu a").forEach((a) => {
      const secili = a.dataset.menu === (ekran === "sera" ? "seralar" : ekran);
      if (secili) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    if (ekran === "seralar") seralarCiz();
    else if (ekran === "sera") seraCiz(+m[1]);
    else if (ekran === "uyarilar") uyarilarCiz();
    else if (ekran === "hesap") F.hesabimCiz($("hesap-govde"));
    if (kaydir) window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", git);
  F.temaDinleyicileri.push(() => { if (durum.seraId && location.hash.startsWith("#sera=")) seraCiz(durum.seraId); });

  (async () => {
    const b = await api("/api/ben");
    if (b.rol !== "ciftci") { location.replace("/panel/"); return; }
    durum.ben = b;
    try { await yukle(); } catch (e) { $("ozet-kutu").innerHTML = `<p class="hata">Servise ulaşılamadı: ${kacis(e.message)}</p>`; return; }
    git();
    setInterval(async () => { if (document.hidden || $("ekle-modal").open) return; try { await yukle(); if (!location.hash.startsWith("#hesap")) git(false); } catch (e) {} }, 60_000);
  })();
})();
