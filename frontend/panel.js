/* Yönetim paneli (yönetici, kooperatif). Çiftçi bu sayfaya gelirse kendi ekranına yönlendirilir.
   Veri: /api/risk-map (seralar, durum, pencereler, sensör), /api/ozet (sayılar, sistem durumu, son uyarılar),
   /api/seralar/{id}/risk ve /canli (detay), /api/urunler, /api/model, /api/veri-durumu (ayrıntılar). */
(function () {
  const { $, kacis, sayi, derece, saat, gunKisa, gunAy, gunSaat, aralik, pencereCumlesi, seraDurumu, api, jsonGonder,
    cikis, basHarfler, renk, OLAY, DURUM, SIRA } = window.F;
  const durum = { olay: "hepsi", veri: null, ozet: null, ben: null, secili: null, grafik: null, katman: null, ilk: true,
    secimIsareti: null, arama: "" };
  const yazabilir = () => ["yonetici", "kooperatif"].includes(durum.ben?.rol);
  const yonetici = () => durum.ben?.rol === "yonetici";

  /* ---------------- harita ---------------- */
  const harita = L.map("harita", { zoomControl: true }).setView([36.356, 30.288], 14);
  const uydu = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, attribution: "Görüntü &copy; Esri, Maxar, Earthstar Geographics" });
  const sokak = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 19, className: "sokak-katmani", attribution: "Harita &copy; Esri, HERE, Garmin, OpenStreetMap katkıcıları" });
  uydu.addTo(harita);
  L.control.layers({ "Uydu": uydu, "Harita": sokak }, null, { position: "topright" }).addTo(harita);
  // Kap tam boyutuna geç gelirse (grid yerleşimi, sekme geçişi, pencere boyutu) Leaflet'e yeni boyutu bildir;
  // yoksa harita tek sıra karo yükleyip gerisi siyah kalır.
  let haritaRaf;
  new ResizeObserver(() => { cancelAnimationFrame(haritaRaf); haritaRaf = requestAnimationFrame(() => harita.invalidateSize({ pan: false })); }).observe($("harita"));
  let karoHatasi = 0;
  [uydu, sokak].forEach((k) => {
    k.on("tileerror", () => { if (++karoHatasi >= 4) $("harita").classList.add("harita-cevrimdisi"); });
    k.on("tileload", () => { karoHatasi = 0; $("harita").classList.remove("harita-cevrimdisi"); });
  });
  durum.katman = L.layerGroup().addTo(harita);
  const durumRengi = (d) => ({ onlem: renk("--onlem"), takip: renk("--takip"), yok: renk("--yok"), veri_yok: renk("--yok") }[d]);

  /* ---------------- yükleme ---------------- */
  async function yenile() {
    try {
      const [veri, ozet] = await Promise.all([api(`/api/risk-map?olay=hepsi`), api("/api/ozet")]);
      durum.veri = veri; durum.ozet = ozet;
      ciz();
    } catch (e) {
      console.error(e);
      $("durum-satiri").className = "durum-satiri hata-durum";
      $("durum-metni").textContent = "Servise ulaşılamadı: " + e.message;
    }
  }
  function seralar() {
    return durum.veri.features.map((f) => {
      const p = f.properties, s = seraDurumu(p, durum.olay);
      return { p, ...s };
    }).sort((a, b) => (SIRA[b.durum] - SIRA[a.durum]) || ((a.pencere?.baslangic || "z") < (b.pencere?.baslangic || "z") ? -1 : 1)
      || a.p.ad.localeCompare(b.p.ad, "tr"));
  }
  function ciz() {
    const liste = seralar();
    ozetCiz(liste); haritaCiz(liste); takipCiz(liste); gunlerCiz(liste); tabloCiz(liste); bildirimCiz();
    if (durum.secili && $("detay").open) detayAc(durum.secili, false);
  }

  /* ---------------- özet ve durum satırı ---------------- */
  function ozetCiz(liste) {
    const o = durum.ozet, say = { onlem: 0, takip: 0, yok: 0, veri_yok: 0 };
    liste.forEach((s) => say[s.durum]++);
    // ilce yalnızca bütün seralar pilot bölgedeyse gelir; Telegram'dan başka ilde açılan sera varsa yansız başlık
    $("baslik").textContent = o.ilce || "Tüm seralar";
    $("alt-baslik").textContent = `${o.sera_sayisi} sera · ${o.ciftci_sayisi} çiftçi · don ve aşırı sıcak takibi`;
    $("say-onlem").textContent = say.onlem; $("say-takip").textContent = say.takip; $("say-yok").textContent = say.yok;
    const olayAdi = durum.olay === "hepsi" ? "risk" : (durum.olay === "don" ? "don riski" : "aşırı sıcak riski");
    $("acik-onlem").textContent = say.onlem ? "En az 2 hava modeli eşiği aşıyor" : `Önümüzdeki ${o.tahmin_gun} günde ${olayAdi} için önlem gerekmiyor`;
    $("acik-takip").textContent = say.takip ? "Tek model eşiğe yaklaşıyor; şimdilik önlem gerekmiyor" : "Takip edilecek sera yok";
    $("acik-yok").textContent = say.veri_yok ? `${say.veri_yok} serada henüz hesap yok` : "Eşiğe yaklaşan saat yok";
    const ds = $("durum-satiri"), dm = $("durum-metni");
    ds.className = "durum-satiri";
    if (o.senaryo) { ds.classList.add("uyari"); dm.textContent = `Demo: ${OLAY[o.senaryo].toLowerCase()} senaryosu etkin · "Demo senaryosu" menüsünden gerçek tahmine dönün`; }
    else if (o.tahmin_eski) { ds.classList.add("hata-durum"); dm.textContent = `Dikkat: tahmin ${o.tahmin_eski.saat} saattir güncellenemedi · risk bilgisi eski, güvenmeyin`; }
    else if (o.cevrimdisi) { ds.classList.add("uyari"); dm.textContent = `İnternet yok · kayıtlı tahmin kullanılıyor${o.tahmin_onbellek_zamani ? " (" + gunSaat(o.tahmin_onbellek_zamani) + ")" : ""}`; }
    else if (!o.son_hesaplama) { ds.classList.add("uyari"); dm.textContent = "Henüz risk hesabı yapılmadı"; }
    else dm.textContent = `Sistem çalışıyor · son hesap ${saat(o.son_hesaplama)}${o.sonraki_calisma ? " · sonraki " + saat(o.sonraki_calisma) : ""}`;
    const bant = $("cevrimdisi-bant");
    bant.hidden = !o.cevrimdisi;
    if (o.cevrimdisi) bant.textContent = "Çevrim dışı çalışıyor: tahminler son kayıttan, sensörler ve risk hesabı yerel olarak sürüyor. Telegram mesajları bağlantı gelince gönderilecek.";
  }

  /* ---------------- harita ---------------- */
  function haritaCiz(liste) {
    durum.katman.clearLayers();
    const sinir = [];
    [...liste].reverse().forEach(({ p, durum: d, pencere, olay, esik }) => {
      const r = durumRengi(d);
      const isaret = L.circleMarker(p.merkez, { radius: d === "onlem" ? 11 : d === "takip" ? 9 : 7, color: "#fff", weight: 2,
        fillColor: r, fillOpacity: 1 });
      const cumle = pencere ? `<div style="margin-top:4px">${kacis(pencereCumlesi(pencere, olay, esik))}</div>` : "";
      isaret.bindTooltip(`<b>${kacis(p.ad)}</b><br>${kacis(F.buyuk(p.urun_adi))} · ${DURUM[d]}${cumle}`, { direction: "top", offset: [0, -8] });
      isaret.on("click", () => detayAc(p.id, true));
      isaret.addTo(durum.katman);
      sinir.push(p.merkez);
    });
    if (durum.ilk && sinir.length) { harita.fitBounds(sinir, { padding: [50, 50], maxZoom: 15 }); durum.ilk = false; }
  }
  document.querySelectorAll(".sekme button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".sekme button").forEach((x) => x.setAttribute("aria-selected", x === b));
    durum.olay = b.dataset.olay;
    if (durum.veri) ciz();
  }));

  /* ---------------- dikkat gereken seralar ---------------- */
  function takipCiz(liste) {
    const dikkat = liste.filter((s) => s.durum === "onlem" || s.durum === "takip");
    $("takip-aciklama").textContent = dikkat.length
      ? (dikkat.some((s) => s.durum === "onlem") ? "Önlem: en az 2 hava modeli eşiği aşıyor. Takip: tek model yaklaşıyor." : "Tek hava modeli eşiğe yaklaşıyor; şimdilik önlem gerekmiyor.")
      : "";
    $("takip-liste").innerHTML = dikkat.length ? dikkat.slice(0, 8).map((s) => `
      <button type="button" class="takip-oge" data-sera="${s.p.id}">
        <div class="ust"><div><div class="ad">${kacis(s.p.ad)}</div><div class="alt">${kacis(F.buyuk(s.p.urun_adi))} · ${kacis(s.p.ciftci)}</div></div>
          <span class="etiket ${s.durum}">${DURUM[s.durum]}</span></div>
        <div class="cumle">${s.olay && durum.olay === "hepsi" ? OLAY[s.olay] + ": " : ""}${kacis(pencereCumlesi(s.pencere, s.olay, s.esik))}</div>
      </button>`).join("") + (dikkat.length > 8 ? `<p class="soluk kucuk">ve ${dikkat.length - 8} sera daha (tabloda)</p>` : "")
      : `<p class="bos">${durum.veri.features.length ? `Önümüzdeki ${durum.ozet.tahmin_gun} günde eşiğe yaklaşan sera yok.` : "Henüz sera yok. \"Sera ekle\" ile başlayın."}</p>`;
    $("takip-liste").querySelectorAll("[data-sera]").forEach((b) => b.onclick = () => detayAc(+b.dataset.sera, true));
  }

  /* ---------------- önümüzdeki günler ---------------- */
  function gunlerCiz(liste) {
    const gunler = [];
    for (let i = 0; i < (durum.ozet.tahmin_gun || 5); i++) { const d = new Date(); d.setDate(d.getDate() + i); gunler.push(F.yerelGun(d)); }
    const olaylar = durum.olay === "hepsi" ? ["don", "sicak"] : [durum.olay];
    $("gun-serit").innerHTML = gunler.map((g) => {
      const say = { onlem: new Set(), takip: new Set() };
      liste.forEach(({ p }) => olaylar.forEach((o) => (p[o]?.pencereler || []).forEach((w) => {
        if (w.baslangic.slice(0, 10) <= g && (w.bitis || w.baslangic).slice(0, 10) >= g) say[w.kademe === "takip" ? "takip" : "onlem"].add(p.id);
      })));
      const sinif = say.onlem.size ? "onlem" : say.takip.size ? "takip" : "";
      const etiket = say.onlem.size ? `${say.onlem.size} önlem` + (say.takip.size ? `<br>${say.takip.size} takip` : "")
        : say.takip.size ? `${say.takip.size} takip` : "Sorun yok";
      return `<div class="gun ${sinif}"><div class="g">${gunKisa(g)}</div><div class="t">${gunAy(g)}</div><div class="e">${etiket}</div></div>`;
    }).join("");
  }

  /* ---------------- tablo ---------------- */
  function tabloCiz(liste) {
    const a = durum.arama.toLocaleLowerCase("tr-TR");
    const gorunen = liste.filter(({ p }) => !a || `${p.ad} ${p.ciftci} ${p.urun_adi}`.toLocaleLowerCase("tr-TR").includes(a));
    $("sera-sayisi").textContent = `· ${liste.length}`;
    $("sera-tablosu").innerHTML = gorunen.length ? gorunen.map(({ p, durum: d, pencere }) => {
      const sn = p.sensor;
      const ic = sn && sn.ic_sicaklik_c != null ? `${derece(sn.ic_sicaklik_c)} · %${sn.ic_nem_yuzde != null ? Math.round(sn.ic_nem_yuzde) : "–"}${sn.kaynak === "simulasyon" ? " <span class=\"soluk kucuk\">(sim.)</span>" : ""}` : `<span class="soluk">Sensör yok</span>`;
      const ne = pencere && d !== "yok" ? ` · ${gunKisa(pencere.baslangic)} ${saat(pencere.baslangic)}` : "";
      return `<tr data-sera="${p.id}" tabindex="0"><td class="ad">${kacis(p.ad)}</td><td>${kacis(p.ciftci)}</td><td>${kacis(F.buyuk(p.urun_adi))}</td>
        <td><span class="etiket ${d}">${DURUM[d]}${ne}</span></td><td>${ic}</td><td>${p.telegram_bagli ? "Bağlı" : "<span class=\"soluk\">Bağlı değil</span>"}</td></tr>`;
    }).join("") : `<tr><td colspan="6" class="bos">${liste.length ? "Aramaya uyan sera yok." : "Henüz sera yok."}</td></tr>`;
    $("sera-tablosu").querySelectorAll("tr[data-sera]").forEach((tr) => {
      tr.onclick = () => detayAc(+tr.dataset.sera, true);
      tr.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); detayAc(+tr.dataset.sera, true); } };
    });
  }
  $("arama").addEventListener("input", (e) => { durum.arama = e.target.value.trim(); if (durum.veri) tabloCiz(seralar()); });

  /* ---------------- son uyarılar ---------------- */
  function bildirimCiz() {
    const b = durum.ozet.son_bildirimler;
    const DURUM_ADI = { gonderildi: "gönderildi", kuru_calisma: "deneme modu (Telegram bağlı değil)", sohbet_yok: "çiftçinin Telegram'ı bağlı değil",
      kuyrukta: "bağlantı bekliyor", hata: "gönderilemedi" };
    $("bildirim-listesi").innerHTML = b.length ? b.map((x) => `<li><div class="ust"><span><b>${kacis(x.sera)}</b> · ${OLAY[x.olay] || kacis(x.olay)}</span>
      <span>${gunSaat(x.zaman)} · ${DURUM_ADI[x.durum] || kacis(x.durum)}</span></div><div class="metin">${kacis(x.mesaj)}</div></li>`).join("")
      : `<li class="bos">Henüz uyarı gönderilmedi.</li>`;
  }

  /* ---------------- sera detayı ---------------- */
  async function detayAc(id, ucus) {
    durum.secili = id;
    history.replaceState(null, "", `#sera=${id}`);
    const dlg = $("detay");
    if (!dlg.open) dlg.showModal();
    $("detay-hata").textContent = "";
    const f = durum.veri?.features.find((x) => x.properties.id === id);
    if (ucus && f) harita.flyTo(f.properties.merkez, 16, { duration: .5 });
    let d, cv;
    try { [d, cv] = await Promise.all([api(`/api/seralar/${id}/risk`), api(`/api/seralar/${id}/canli`).catch(() => null)]); }
    catch (e) { $("detay-ad").textContent = "Sera bulunamadı"; $("detay-alt").textContent = e.message; return; }
    const olaylar = durum.olay === "hepsi" ? ["don", "sicak"] : [durum.olay];
    $("detay-ad").textContent = d.ad;
    $("detay-alt").textContent = `${F.buyuk(d.urun_adi)} · ${d.ilce}${f ? " · " + f.properties.ciftci : ""}`;
    $("detay-rozetler").innerHTML = ["don", "sicak"].filter((o) => d.olaylar[o]).map((o) => {
      const r = d.olaylar[o], dd = f?.properties[o]?.durum || "yok";
      return `<span class="etiket ${dd}">${OLAY[o]}: ${DURUM[dd]}</span>`;
    }).join("");
    const s = f ? seraDurumu(f.properties, durum.olay) : { durum: "veri_yok" };
    $("detay-uyari").innerHTML = s.pencere ? `<div class="uyari-kutu ${s.durum}"><p class="baslik">${DURUM[s.durum]} · ${OLAY[s.olay]}</p>
        <p class="ana">${kacis(pencereCumlesi(s.pencere, s.olay, s.esik))}</p>
        <p class="ek">${s.durum === "onlem" ? `${s.pencere.model_sayisi || "En az 2"} hava modeli eşiği aşıyor; güven ${s.pencere.guven || "–"}. Çiftçiye "önlem alın" uyarısı gider.`
          : "Tek hava modeli eşiğe yaklaşıyor. Önlem için en az 2 modelin aynı şeyi söylemesi bekleniyor."}</p></div>`
      : `<div class="uyari-kutu yok"><p class="baslik">Sorun yok</p><p class="ana">Önümüzdeki ${durum.ozet.tahmin_gun} günde ${olaylar.length > 1 ? "don ya da aşırı sıcak" : OLAY[olaylar[0]].toLowerCase()} eşiğine yaklaşılmıyor.</p></div>`;
    $("detay-simdi").innerHTML = F.simdiKartlari(cv);
    durum.grafik = F.grafikCiz($("detay-grafik"), d, olaylar, cv, durum.grafik);
    const pencereler = olaylar.flatMap((o) => (d.olaylar[o]?.pencereler || []).map((p) => ({ ...p, olay: o, esik: d.olaylar[o].esik_c })))
      .sort((a, b) => a.baslangic < b.baslangic ? -1 : 1);
    $("detay-pencereler").innerHTML = pencereler.length ? pencereler.map((p) => {
      const k = p.kademe || "onlem";
      return `<div class="pencere"><div class="ust"><span>${OLAY[p.olay]} · ${aralik(p.baslangic, p.bitis)}</span><span class="etiket ${k}">${DURUM[k]}</span></div>
        <div class="ek">${p.olay === "don" ? "En düşük" : "En yüksek"} ${derece(p.uc_deger_c)} (${saat(p.uc_saat)}) · eşik ${derece(p.esik)} · ${p.model_sayisi} model, güven ${p.guven}${p.hazirlik_saati ? " · hazırlık " + gunSaat(p.hazirlik_saati) : ""}</div></div>`;
    }).join("") : `<p class="bos">Tahmin ufkunda eşiğe yaklaşan saat yok.</p>`;
    $("detay-urun").value = d.urun;
  }
  $("detay").addEventListener("close", () => { durum.secili = null; history.replaceState(null, "", location.pathname); });
  $("detay-urun-kaydet").onclick = async () => {
    const id = durum.secili;
    try { await jsonGonder(`/api/seralar/${id}`, "PATCH", { urun: $("detay-urun").value }); await yenile(); detayAc(id, false); }
    catch (e) { $("detay-hata").textContent = "Kaydedilemedi: " + e.message; }
  };
  $("detay-sil").onclick = async () => {
    const id = durum.secili, ad = $("detay-ad").textContent;
    if (!confirm(`"${ad}" ve geçmiş uyarıları kalıcı olarak silinsin mi?`)) return;
    try { await api(`/api/seralar/${id}`, { method: "DELETE" }); $("detay").close(); await yenile(); }
    catch (e) { $("detay-hata").textContent = "Silinemedi: " + e.message; }
  };

  /* ---------------- sera ekle ---------------- */
  const form = $("kayit-formu");
  function kipGuncelle() {
    const kip = form.elements.kip.value;
    form.querySelectorAll("[data-kip]").forEach((el) => { el.hidden = el.dataset.kip !== kip; });
  }
  form.querySelectorAll("input[name=kip]").forEach((r) => r.addEventListener("change", kipGuncelle));
  $("btn-sera-ekle").onclick = () => {
    form.reset(); form.querySelector(".hata").textContent = ""; $("kod-kutusu").hidden = true;
    form.querySelector("button[type=submit]").disabled = false;
    const ciftciler = new Map();
    (durum.veri?.features || []).forEach((f) => ciftciler.set(f.properties.ciftci_id, f.properties.ciftci));
    form.elements.ciftci_id.innerHTML = [...ciftciler].sort((a, b) => a[1].localeCompare(b[1], "tr"))
      .map(([id, ad]) => `<option value="${id}">${kacis(ad)}</option>`).join("");
    form.querySelector("input[value=mevcut]").disabled = !ciftciler.size;
    kipGuncelle();
    const m = harita.getCenter();
    form.elements.enlem.value = m.lat.toFixed(6); form.elements.boylam.value = m.lng.toFixed(6);
    $("kayit-modal").showModal();
  };
  $("btn-konum-sec").onclick = () => { $("kayit-modal").close(); document.body.classList.add("secim-modu"); $("secim-ipucu").hidden = false;
    $("genel").scrollIntoView({ behavior: "smooth" }); };
  const secimBitir = () => { document.body.classList.remove("secim-modu"); $("secim-ipucu").hidden = true; $("kayit-modal").showModal(); };
  $("secim-iptal").onclick = secimBitir;
  harita.on("click", (e) => {
    if (!document.body.classList.contains("secim-modu")) return;
    form.elements.enlem.value = e.latlng.lat.toFixed(6); form.elements.boylam.value = e.latlng.lng.toFixed(6);
    if (durum.secimIsareti) harita.removeLayer(durum.secimIsareti);
    durum.secimIsareti = L.circleMarker(e.latlng, { radius: 9, color: renk("--marka"), weight: 3, fillColor: "#fff", fillOpacity: 1 }).addTo(harita);
    secimBitir();
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = form.elements, hata = form.querySelector(".hata"), dugme = form.querySelector("button[type=submit]");
    hata.textContent = "";
    const sera = { ad: f.sera_ad.value.trim(), urun: f.urun.value, enlem: +f.enlem.value, boylam: +f.boylam.value };
    if (!sera.ad) return (hata.textContent = "Sera adını yazın.");
    if (!f.enlem.value || !f.boylam.value) return (hata.textContent = "Konumu yazın ya da haritadan seçin.");
    dugme.disabled = true;
    try {
      if (f.kip.value === "yeni") {
        if (!f.ad.value.trim()) throw new Error("Çiftçi adını yazın.");
        const v = await jsonGonder("/api/register-farmer", "POST", { ad: f.ad.value.trim(), telefon: f.telefon.value.trim() || null, seralar: [sera] });
        $("kod-kutusu").innerHTML = `Kayıt tamam. Çiftçiye bu kodu verin:<div class="kod-goster">${kacis(v.kayit_kodu)}</div>
          Telegram'da botu açıp <b>/start ${kacis(v.kayit_kodu)}</b> yazınca uyarılar başlar. Sitede kaydolurken bu kodu yazarsa seraları hesabına gelir.`;
        $("kod-kutusu").hidden = false;
      } else {
        await jsonGonder(`/api/ciftciler/${f.ciftci_id.value}/seralar`, "POST", sera);
        $("kod-kutusu").textContent = "Sera eklendi. Riski birkaç saniye içinde hesaplanır.";
        $("kod-kutusu").hidden = false;
      }
      if (durum.secimIsareti) { harita.removeLayer(durum.secimIsareti); durum.secimIsareti = null; }
      setTimeout(yenile, 1500);
    } catch (er) { hata.textContent = er.message; dugme.disabled = false; }
  });

  /* ---------------- sistem ayrıntıları ---------------- */
  $("btn-ayrintilar").onclick = async () => {
    $("ayrintilar").showModal();
    const o = durum.ozet || {};
    const c = [];
    if (o.son_hesaplama) c.push(`<span class="cip">Son hesap ${gunSaat(o.son_hesaplama)}</span>`);
    if (o.sonraki_calisma) c.push(`<span class="cip">Sonraki ${saat(o.sonraki_calisma)}</span>`);
    (o.veri_kaynaklari || []).forEach((k) => c.push(`<span class="cip ${k === "canli" ? "iyi" : "uyari"}">Tahmin: ${k === "canli" ? "canlı" : "kayıtlı (önbellek)"}</span>`));
    c.push(`<span class="cip ${o.dinamik_esik ? "iyi" : ""}">Dinamik eşik ${o.dinamik_esik ? "açık" : "yok"}</span>`);
    c.push(o.model_etkin ? `<span class="cip iyi">ML modeli skorda</span>`
      : o.model ? `<span class="cip">ML modeli: eğitildi, skora girmiyor (doğrulama bekliyor)</span>`
      : `<span class="cip">ML modeli yok</span>`);
    if (o.sensorlu_sera) c.push(`<span class="cip ${o.cevrimici_sensor ? "iyi" : "uyari"}">Sensör ${o.cevrimici_sensor}/${o.sensorlu_sera} çevrimiçi</span>`);
    if (o.simulasyon) c.push(`<span class="cip">Sensör simülasyonu</span>`);
    if (o.demo_gercek_seralar) c.push(`<span class="cip uyari" title="DEMO_GERCEK_SERALAR=1: demo senaryosu gerçek seralara uygulanır ve bağlı çiftçilere DEMO mesajı gider">Demo kapsamı: gerçek seralar dahil</span>`);
    c.push(`<span class="cip ${o.temsili_esik ? "uyari" : "iyi"}">Ürün eşikleri ${o.temsili_esik ? "teyit bekliyor" : "uzman onaylı"}</span>`);
    if (o.llm) c.push(`<span class="cip iyi" title="Metindeki her saat ve sıcaklık kodla doğrulanır">Uyarı metni: ${kacis(o.llm)} (yerel)</span>`);
    c.push(`<span class="cip ${o.bildirim_modu === "gercek" ? "iyi" : "uyari"}">Telegram ${o.bildirim_modu === "gercek" ? "aktif" : "deneme modu"}</span>`);
    $("ayrinti-cipler").innerHTML = c.join("");
    try {
      const [urunler, model, vd] = await Promise.all([api("/api/urunler"), api("/api/model"), api("/api/veri-durumu").catch(() => null)]);
      const DUR = { teyitli: "uzman onaylı", kaynakli: "resmi kaynak · teyit bekliyor", temsili: "temsili" };
      $("esik-tablosu").innerHTML = `<tr><th>Ürün</th><th>Don</th><th>Aşırı sıcak</th><th>Durum</th></tr>` + urunler.map((u) =>
        `<tr><td>${kacis(u.ad)}</td><td>${derece(u.don_esik_c)}</td><td>${derece(u.sicak_esik_c)}</td><td title="${kacis(u.kaynak || "")}">${DUR[u.durum] || kacis(u.durum)}</td></tr>`).join("");
      const kay = urunler.filter((u) => u.baglanti);
      $("esik-kaynak").innerHTML = kay.length ? "Kaynak: T.C. Tarım ve Orman Bakanlığı yayınları · " + kay.map((u) =>
        `<a href="${kacis(u.baglanti)}" target="_blank" rel="noopener">${kacis(u.ad)}</a>`).join(" · ") : "";
      const tarih = (x) => x ? new Date(x).toLocaleString("tr-TR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";
      const satir = (o2) => { const m = model[o2]; const etkin = durum.ozet?.model_etkin;
        return `<div><span>${OLAY[o2]} modeli</span><b>${m ? `${kacis(m.algoritma)} · PR-AUC ${m.metrikler.pr_auc}${etkin ? "" : " · skora girmiyor"}` : "yok (ürün eşiği ve dinamik eşik)"}</b></div>`; };
      $("model-durumu").innerHTML = (vd ? `<div><span>Tahmin</span><b>${vd.gecmis_gun} gün geri, ${vd.tahmin_gun} gün ileri · saatlik, 3 model</b></div>
          <div><span>Geçmiş veri</span><b>${vd.egitim_verisi_son ? vd.egitim_verisi_son.slice(0, 10) + " tarihine kadar" : "güncellenmedi"}</b></div>
          <div><span>Son / sıradaki güncelleme</span><b>${tarih(vd.son_guncelleme)} / ${tarih(vd.sonraki_guncelleme)}</b></div>` : "")
        + `<div><span>Tahmin düzeltme</span><b>${model.duzeltme_acik ? "açık" : model.duzeltme ? "kapalı (tablo hazır, doğrulama bekliyor; ham model tahmini)" : "kapalı (ham model tahmini)"}</b></div>` + satir("don") + satir("sicak");
    } catch (e) { $("model-durumu").innerHTML = `<p class="bos">Alınamadı: ${kacis(e.message)}</p>`; }
  };
  $("btn-veri-guncelle").onclick = async (e) => {
    e.target.disabled = true;
    try { await api("/api/veri-guncelle", { method: "POST" }); $("veri-guncelle-not").textContent = " Başladı; yaklaşık bir dakika sürer."; }
    catch (er) { $("veri-guncelle-not").textContent = " Başlatılamadı: " + er.message; e.target.disabled = false; }
  };

  /* ---------------- demo senaryosu ---------------- */
  document.querySelectorAll("[data-hesapla]").forEach((b) => b.addEventListener("click", async () => {
    const menu = b.closest("details"), dugmeler = menu.querySelectorAll("button");
    dugmeler.forEach((x) => (x.disabled = true));
    $("durum-metni").textContent = "Hesaplanıyor…";
    try { await api(`/api/hesapla${b.dataset.hesapla ? `?senaryo=${b.dataset.hesapla}` : ""}`, { method: "POST" }); menu.open = false; await yenile(); }
    catch (e) { alert("Hesaplama başarısız: " + e.message); }
    finally { dugmeler.forEach((x) => (x.disabled = false)); }
  }));

  /* ---------------- ısıtma ve sulama ---------------- */
  async function modYukle() {
    const m = await api("/mod").catch(() => null);
    if (!m) return;
    $("mod-otomatik").checked = m.otomatik_mod; $("mod-kapat").checked = m.elle_kapatma;
    durum.mod = m;
    if (document.activeElement !== $("maket-formu").elements.esik) {
      $("maket-acik").checked = m.maket_esik_c != null;
      if (m.maket_esik_c != null) $("maket-formu").elements.esik.value = m.maket_esik_c;
    }
    cihazlariYukle();
    const n = Object.keys(m.cihazlar).length, acik = Object.entries(m.cihazlar).filter(([, d]) => d.isitici_acik).map(([c]) => c);
    $("mod-not").textContent = n ? `${n} cihaz bağlı${acik.length ? " · ısıtıcı açık: " + acik.join(", ") : " · ısıtıcılar kapalı"}.`
      : "Henüz bağlı cihaz yok. Otomatik ısıtma kapalıyken ısıtıcı yalnızca son çare olarak, sera içi ürünün don eşiğine inince açılır.";
  }
  const modDegistir = async (govde, kutu) => {
    kutu.disabled = true;
    try { await jsonGonder("/mod", "POST", govde); } catch (e) { alert("Değiştirilemedi: " + e.message); }
    finally { kutu.disabled = false; modYukle(); }
  };
  /* ---------------- sera cihazı ve maket modu ---------------- */
  async function cihazlariYukle() {
    const liste = await api("/api/cihazlar").catch(() => []);
    const gercek = liste.filter((c) => c.tur !== "simulasyon"), m = durum.mod?.cihazlar || {};
    $("cihaz-listesi").innerHTML = gercek.length ? gercek.map((c) => {
      const d = m[c.cihaz_id];
      const canli = d && d.son_okuma ? `${derece(d.ic_sicaklik_c)} · ısıtıcı ${d.isitici_acik ? "<b style=\"color:var(--onlem-metin)\">açık</b>" : "kapalı"} · ${saat(d.son_okuma)}`
        : (c.son_gorulme ? `son okuma ${gunSaat(c.son_gorulme)}` : "henüz okuma gelmedi");
      return `<div style="display:flex;justify-content:space-between;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--cizgi)">
        <div><b>${kacis(c.cihaz_id)}</b> → ${kacis(c.sera)}<div class="soluk kucuk">${canli}</div></div>
        <button type="button" class="dugme kucuk" data-ayir="${kacis(c.cihaz_id)}">Ayır</button></div>`;
    }).join("") : `<p class="soluk kucuk">Bağlı gerçek cihaz yok. Kart açılınca ekranında "Seraya bagla!" yazar; aşağıdan bir seraya bağlayın.</p>`;
    $("cihaz-listesi").querySelectorAll("[data-ayir]").forEach((b) => b.onclick = async () => {
      if (!confirm(`"${b.dataset.ayir}" cihazı seradan ayrılsın mı?`)) return;
      try { await api(`/api/cihazlar/${encodeURIComponent(b.dataset.ayir)}`, { method: "DELETE" }); modYukle(); yenile(); }
      catch (e) { $("cihaz-hata").textContent = e.message; }
    });
    const sec = $("cihaz-formu").elements.sera_id, onceki = sec.value;
    sec.innerHTML = (durum.veri?.features || []).map((f) => f.properties).sort((a, b) => a.ad.localeCompare(b.ad, "tr"))
      .map((p) => `<option value="${p.id}">${kacis(p.ad)}</option>`).join("");
    if (onceki) sec.value = onceki;
  }
  $("cihaz-formu").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target.elements;
    $("cihaz-hata").textContent = "";
    if (!/^[A-Za-z0-9_.-]+$/.test(f.cihaz_id.value)) return ($("cihaz-hata").textContent = "Cihaz adı yalnızca harf, rakam, tire içerebilir (ayarlar.h'deki CIHAZ_ID).");
    if (!f.sera_id.value) return ($("cihaz-hata").textContent = "Önce bir sera ekleyin.");
    try { await jsonGonder("/api/cihazlar", "POST", { cihaz_id: f.cihaz_id.value, sera_id: +f.sera_id.value }); await modYukle(); yenile(); }
    catch (er) { $("cihaz-hata").textContent = "Bağlanamadı: " + er.message; }
  });
  const maketGonder = async (govde) => {
    $("cihaz-hata").textContent = "";
    try { await jsonGonder("/mod", "POST", govde); } catch (e) { $("cihaz-hata").textContent = "Değiştirilemedi: " + e.message; }
    modYukle();
  };
  $("maket-acik").onchange = (e) => maketGonder(e.target.checked ? { maket: true, maket_esik_c: +$("maket-formu").elements.esik.value || 24 } : { maket: false });
  $("maket-formu").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = parseFloat(e.target.elements.esik.value);
    if (isNaN(v) || v < -10 || v > 50) return ($("cihaz-hata").textContent = "Eşik −10 ile 50 °C arasında olmalı.");
    maketGonder({ maket: true, maket_esik_c: v });
  });

  $("mod-otomatik").onchange = (e) => modDegistir({ otomatik_mod: e.target.checked }, e.target);
  $("mod-kapat").onchange = (e) => modDegistir({ elle_kapatma: e.target.checked }, e.target);

  /* ---------------- hesaplar (yönetici) ---------------- */
  async function hesaplariYukle() {
    let h;
    try { h = await api("/api/hesaplar"); } catch (e) { $("hesap-tablosu").innerHTML = `<tr><td colspan="7" class="bos">Alınamadı: ${kacis(e.message)}</td></tr>`; return; }
    const bekleyen = h.filter((x) => !x.onayli).length;
    $("bekleyen-sayi").textContent = bekleyen ? `(${bekleyen})` : "";
    const tarih = (x) => x ? new Date(x).toLocaleString("tr-TR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";
    $("hesap-tablosu").innerHTML = h.map((x) => `<tr style="cursor:default"><td class="ad">${kacis(x.ad)}</td><td>${F.ROL[x.rol] || kacis(x.rol)}</td>
      <td>${kacis(x.telefon || x.eposta || "")}</td><td>${kacis(x.kurum || "–")}</td>
      <td>${x.onayli ? "Aktif" : '<span class="etiket takip">Onay bekliyor</span>'}</td><td>${tarih(x.son_giris)}</td>
      <td style="white-space:nowrap;text-align:right">${!x.onayli ? `<button type="button" class="dugme birincil kucuk" data-onayla="${x.id}">Onayla</button> ` : ""}
        ${x.sunucu_sifreli ? '<span class="soluk kucuk">şifresi .env\'de</span>' : x.id !== durum.ben.kullanici_id ? `<button type="button" class="dugme kucuk" data-sifre="${x.id}">Geçici şifre</button>
        <button type="button" class="dugme tehlike kucuk" data-sil="${x.id}" data-ad="${kacis(x.ad)}">${x.onayli ? "Sil" : "Reddet"}</button>` : '<span class="soluk kucuk">siz</span>'}</td></tr>`).join("");
    const t = $("hesap-tablosu");
    // Bottan kaydolmuş, web hesabı olmayan çiftçiler: ayrı satırlar (giriş yapamazlar; şifre/silme yok)
    let tg = [];
    try { tg = await api("/api/hesaplar/telegram"); } catch (e) { tg = []; }
    if (tg.length) {
      t.insertAdjacentHTML("beforeend", `<tr style="cursor:default"><td colspan="7" class="soluk kucuk" style="padding-top:14px">Telegram'dan kaydolanlar · web hesabı yok (açmak için bota /web yazarlar)</td></tr>`
        + tg.map((x) => `<tr style="cursor:default"><td class="ad">${kacis(x.ad)}</td><td>${F.ROL.ciftci || "Çiftçi"}</td>
          <td>${kacis(x.telefon || "–")}</td><td>${kacis(x.kurum || "–")}</td>
          <td>${x.telegram_bagli ? (x.bildirim_acik ? "Telegram" : '<span class="etiket takip">Telegram · uyarılar kapalı</span>') : '<span class="etiket takip">Telegram bağlı değil</span>'}</td>
          <td>–</td><td style="text-align:right" class="soluk kucuk">${x.sera_sayisi} sera · kayıt ${tarih(x.olusturma)}</td></tr>`).join(""));
    }
    t.querySelectorAll("[data-onayla]").forEach((b) => b.onclick = async () => { try { await api(`/api/hesaplar/${b.dataset.onayla}/onayla`, { method: "POST" }); hesaplariYukle(); } catch (e) { alert(e.message); } });
    t.querySelectorAll("[data-sifre]").forEach((b) => b.onclick = async () => {
      if (!confirm("Bu hesaba yeni geçici şifre verilsin mi? Eski şifre çalışmaz olur.")) return;
      try { const v = await api(`/api/hesaplar/${b.dataset.sifre}/gecici-sifre`, { method: "POST" }); prompt("Geçici şifre (yalnızca şimdi görünür; kişiye iletin):", v.sifre); }
      catch (e) { alert(e.message); }
    });
    t.querySelectorAll("[data-sil]").forEach((b) => b.onclick = async () => {
      if (!confirm(`"${b.dataset.ad}" web hesabı silinsin mi? (Çiftçinin sera kayıtları silinmez.)`)) return;
      try { await api(`/api/hesaplar/${b.dataset.sil}`, { method: "DELETE" }); hesaplariYukle(); } catch (e) { alert(e.message); }
    });
  }

  /* ---------------- ortak: modallar, menü, kullanıcı ---------------- */
  document.querySelectorAll("dialog").forEach((d) => {
    d.querySelectorAll("[data-kapat]").forEach((b) => b.addEventListener("click", () => d.close()));
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });     // dışına tıklayınca kapanır
  });
  document.addEventListener("click", (e) => {
    document.querySelectorAll("details.menu-kutu[open]").forEach((m) => { if (!m.contains(e.target)) m.open = false; });
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.body.classList.contains("secim-modu")) secimBitir(); });
  $("btn-cikis").onclick = cikis;
  $("btn-hesabim").onclick = () => { $("kullanici-menu").open = false; $("hesabim").showModal(); F.hesabimCiz($("hesabim-govde")); };
  document.addEventListener("hesap-degisti", kullaniciYukle);
  F.temaDinleyicileri.push(() => { if (durum.veri) ciz(); });
  const menuIsaretle = () => {
    const h = location.hash.startsWith("#sera=") ? "#genel" : (location.hash || "#genel");
    document.querySelectorAll(".ust-menu a").forEach((a) => a.toggleAttribute("aria-current", a.getAttribute("href") === h));
    document.querySelectorAll(".ust-menu a[aria-current]").forEach((a) => a.setAttribute("aria-current", "page"));
  };
  window.addEventListener("hashchange", menuIsaretle);

  async function kullaniciYukle() {
    const b = await api("/api/ben");
    if (b.rol === "ciftci") { location.replace("/panel/ciftci.html"); return false; }
    durum.ben = b;
    $("kullanici-ad").textContent = b.giris_gerekli ? (b.ad || b.kullanici || "–") : "Giriş kapalı";
    $("kullanici-rol").textContent = F.ROL[b.rol] || "";
    $("kullanici-avatar").textContent = b.giris_gerekli ? basHarfler(b.ad || b.kullanici) : "–";
    document.querySelectorAll(".yalniz-yonetici").forEach((el) => { el.hidden = !yonetici(); });
    document.querySelectorAll(".yazan").forEach((el) => { el.hidden = !yazabilir(); });
    $("btn-hesabim").hidden = !b.giris_gerekli; $("btn-cikis").hidden = !b.giris_gerekli;
    return true;
  }

  (async () => {
    if (!(await kullaniciYukle())) return;
    await yenile();
    menuIsaretle();
    if (yonetici()) { modYukle(); hesaplariYukle(); }
    const m = location.hash.match(/sera=(\d+)/);
    if (m) detayAc(+m[1], true);
    setInterval(() => { if (!document.hidden) yenile(); }, 60_000);
    setInterval(() => { if (!document.hidden && yonetici()) modYukle(); }, 10_000);   // cihazın canlı durumu
  })();
})();
