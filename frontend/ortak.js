/* Kurum paneli ve çiftçi ekranlarının ortak yardımcıları (window.F). */
(function () {
  const $ = (id) => document.getElementById(id);
  const GUN_KISA = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];
  const GUN_UZUN = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"];
  const AY = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
  const AY_UZUN = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  const OLAY = { don: "Don", sicak: "Aşırı sıcak" };
  const DURUM = { onlem: "Önlem alın", takip: "Takip edin", yok: "Sorun yok", veri_yok: "Henüz hesap yok" };
  const SIRA = { onlem: 3, takip: 2, yok: 1, veri_yok: 0 };
  const GUVEN = { "yüksek": "yüksek", orta: "orta", "düşük": "düşük" };

  const kacis = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  /* 1.2 → "1,2"; 0.0 → "0"; -2 → "-2" */
  const sayi = (x, basamak = 1) => x == null || x === "" || isNaN(x) ? "–"
    : Number(x).toFixed(basamak).replace(/\.0+$/, "").replace(".", ",").replace(/^-0$/, "0");
  const buyuk = (x) => x ? x.charAt(0).toLocaleUpperCase("tr-TR") + x.slice(1) : "";
  const derece = (x) => x == null ? "–" : `${sayi(x)}\u00a0°C`;   // sayı ile birim aynı satırda kalır
  // Tarih dizeleri sunucunun yerel saatidir ("2026-11-12T04:00" ya da "+03:00" ekli); tarayıcı saat dilimine çevrilmez
  const tarih = (iso) => { const [y, a, g] = iso.slice(0, 10).split("-").map(Number); return new Date(y, a - 1, g); };
  const saat = (iso) => iso ? iso.slice(11, 16) : "";
  const gunKisa = (iso) => GUN_KISA[tarih(iso).getDay()];
  const gunUzun = (iso) => GUN_UZUN[tarih(iso).getDay()];
  const gunAy = (iso) => { const d = tarih(iso); return `${d.getDate()} ${AY[d.getMonth()]}`; };
  const bugunMetni = () => { const d = new Date(); return `${GUN_UZUN[d.getDay()]}, ${d.getDate()} ${AY_UZUN[d.getMonth()]}`; };
  const gunSaat = (iso) => iso ? `${gunKisa(iso)} ${gunAy(iso)} ${saat(iso)}` : "–";
  const yerelGun = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const bugunIso = () => yerelGun(new Date());
  /* "Perşembe 04:00–07:00" · gün değişiyorsa "Çarşamba 23:00 – Perşembe 07:00" · bugünse "Bu gece/Bugün" yok, gün adı yazılır */
  const aralik = (bas, bit) => bas.slice(0, 10) === (bit || bas).slice(0, 10)
    ? `${gunUzun(bas)} ${saat(bas)}–${saat(bit)}` : `${gunUzun(bas)} ${saat(bas)} – ${gunUzun(bit)} ${saat(bit)}`;

  /** Pencere cümlesi: "Perşembe 04:00–07:00 arası 1,2 °C'ye inebilir. Eşik 0 °C." */
  function pencereCumlesi(p, olay, esik) {
    if (!p) return "";
    const uc = p.uc_deger_c != null ? (olay === "don" ? ` ${derece(p.uc_deger_c)}'ye inebilir` : ` ${derece(p.uc_deger_c)}'ye çıkabilir`) : " eşiğe yaklaşabilir";
    return `${aralik(p.baslangic, p.bitis)} arası${uc}.${esik != null ? ` Eşik ${derece(esik)}.` : ""}`;
  }
  /** Seranın seçili olay(lar)daki durumu ve en yakın önemli penceresi. p: risk-map properties */
  function seraDurumu(p, olay) {
    const olaylar = olay === "hepsi" ? ["don", "sicak"] : [olay];
    let durum = "veri_yok", pencere = null, pOlay = null, esik = null;
    olaylar.forEach((o) => {
      const r = p[o];
      if (!r) return;
      const d = r.durum || "yok";
      if (SIRA[d] > SIRA[durum]) durum = d;
      (r.pencereler || []).forEach((x) => {
        const k = x.kademe || "onlem";
        const daha = !pencere || (SIRA[k] > SIRA[pencere.kademe || "onlem"]) ||
          (k === (pencere.kademe || "onlem") && x.baslangic < pencere.baslangic);
        if (daha) { pencere = x; pOlay = o; esik = r.esik_c; }
      });
    });
    return { durum, pencere, olay: pOlay, esik };
  }

  const api = async (yol, secenek = {}) => {
    const r = await fetch(yol, secenek);
    if (r.status === 401 && !yol.startsWith("/api/ben")) {
      location.href = "/giris?sonra=" + encodeURIComponent(location.pathname + location.hash);
      throw new Error("Oturum kapandı");
    }
    if (!r.ok) {
      let m = `${r.status}`;
      try { const v = await r.json(); m = Array.isArray(v.detail) ? v.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(", ") : (v.detail || m); } catch (e) {}
      throw new Error(m);
    }
    return r.json();
  };
  const jsonGonder = (yol, yontem, govde) => api(yol, { method: yontem, headers: { "content-type": "application/json" }, body: JSON.stringify(govde ?? {}) });
  const cikis = async () => { try { await fetch("/api/cikis", { method: "POST" }); } catch (e) {} location.href = "/giris"; };
  const basHarfler = (ad) => (ad || "?").trim().split(/\s+/).slice(0, 2).map((x) => x[0]).join("").toLocaleUpperCase("tr-TR");

  /* ---- tema ---- */
  const renk = (ad) => getComputedStyle(document.documentElement).getPropertyValue(ad).trim();
  const temaDinleyicileri = [];
  function temaUygula(tema, kaydet) {
    document.documentElement.dataset.tema = tema;
    if (kaydet) { try { localStorage.setItem("firatech-tema", tema); } catch (e) {} }
    document.querySelectorAll("[data-tema-dugme]").forEach((d) => {
      const koyu = tema === "koyu";
      d.setAttribute("aria-label", koyu ? "Açık temaya geç" : "Koyu temaya geç");
      d.title = koyu ? "Açık tema" : "Koyu tema";
    });
    if (window.Chart) { Chart.defaults.color = renk("--soluk"); Chart.defaults.borderColor = renk("--cizgi"); Chart.defaults.font.family = renk("--yazi"); }
    temaDinleyicileri.forEach((f) => f());
  }
  const temaDegistir = () => temaUygula(document.documentElement.dataset.tema === "koyu" ? "acik" : "koyu", true);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
    let k = null; try { k = localStorage.getItem("firatech-tema"); } catch (er) {}
    if (!k) temaUygula(e.matches ? "koyu" : "acik", false);
  });

  /* ---- grafik: sıcaklık tahmini, eşik, sensör ölçümü, risk pencereleri gölgeli, "şimdi" çizgisi ---- */
  const golgeEklentisi = {
    id: "pencereGolge",
    beforeDatasetsDraw(ch, _a, o) {
      const { ctx, chartArea: a, scales: { x } } = ch;
      ctx.save();
      (o.araliklar || []).forEach((g) => {
        if (g.i1 < 0) return;
        const x0 = x.getPixelForValue(g.i0) - 3, x1 = x.getPixelForValue(g.i1) + 3;
        ctx.fillStyle = g.renk; ctx.fillRect(x0, a.top, Math.max(4, x1 - x0), a.bottom - a.top);
      });
      if (o.simdi != null && o.simdi >= 0) {
        const xs = x.getPixelForValue(o.simdi);
        ctx.strokeStyle = renk("--soluk"); ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(xs, a.top); ctx.lineTo(xs, a.bottom); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = renk("--soluk"); ctx.font = `600 11px ${renk("--yazi")}`; ctx.fillText("şimdi", xs + 4, a.top + 11);
      }
      ctx.restore();
    },
  };
  function grafikCiz(tuval, d, olaylar, cv, eski, sade = false) {
    if (eski) eski.destroy();
    const ana = olaylar.map((o) => d.olaylar[o]).find(Boolean) || d.olaylar.don || d.olaylar.sicak;
    if (!ana || !ana.saatlik || !ana.saatlik.length) return null;
    const saatler = ana.saatlik.map((h) => h.saat);
    const etiket = saatler.map((s) => `${gunKisa(s)} ${saat(s)}`);
    const kalibre = !!ana.kalibrasyon;
    const veri = [{ label: kalibre ? "Sera içi tahmin (sensörle düzeltilmiş)" : "Dış hava tahmini (3 model ortalaması)",
      data: ana.saatlik.map((h) => h.sicaklik_c), borderColor: renk("--marka"), backgroundColor: renk("--marka"),
      borderWidth: 2.5, pointRadius: 0, tension: .3 }];
    if (kalibre && !sade) veri.push({ label: "Dış hava tahmini", data: ana.saatlik.map((h) => h.dis_c), borderColor: renk("--soluk"),
      borderWidth: 1, borderDash: [2, 3], pointRadius: 0, tension: .3 });
    if (cv && cv.seri && cv.seri.length) {
      const sa = {};
      cv.seri.forEach((o) => { if (o.ic_sicaklik_c == null) return; (sa[o.zaman.slice(0, 13)] ||= []).push(o.ic_sicaklik_c); });
      const olcum = saatler.map((s) => { const v = sa[s.slice(0, 13)]; return v ? +(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1) : null; });
      if (olcum.some((v) => v != null)) veri.push({ label: `Sera içi ölçüm${cv.sensor?.kaynak === "simulasyon" ? " (simülasyon)" : ""}`,
        data: olcum, borderColor: renk("--don"), backgroundColor: renk("--don"), borderWidth: 2, pointRadius: 1.5, tension: .2 });
    }
    const araliklar = [];
    olaylar.forEach((o) => {
      const r = d.olaylar[o]; if (!r) return;
      veri.push({ label: `${OLAY[o]} eşiği ${sayi(r.esik_c)} °C`, data: saatler.map(() => r.esik_c), borderColor: o === "don" ? renk("--don") : renk("--sicak"),
        borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0 });
      (r.pencereler || []).forEach((p) => {
        const i0 = saatler.findIndex((s) => s.slice(0, 16) >= p.baslangic.slice(0, 16));
        let i1 = saatler.findIndex((s) => s.slice(0, 16) >= p.bitis.slice(0, 16));
        if (i1 < 0) i1 = saatler.length - 1;
        const k = p.kademe || "onlem";
        araliklar.push({ i0, i1, renk: k === "onlem" ? "rgba(180,35,24,.14)" : "rgba(233,162,59,.22)" });
      });
    });
    const simdi = new Date(); let si = -1;
    saatler.forEach((s, i) => { const t = tarih(s); t.setHours(+s.slice(11, 13), +s.slice(14, 16)); if (t <= simdi) si = i; });
    return new Chart(tuval, {
      type: "line", plugins: [golgeEklentisi],
      data: { labels: etiket, datasets: veri },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: !sade, position: "bottom", labels: { boxWidth: 12, font: { size: 12 } } },
                   tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${sayi(c.raw)} °C` } },
                   pencereGolge: { araliklar, simdi: si } },
        scales: { x: { ticks: { maxTicksLimit: sade ? 4 : 10, font: { size: 11 }, maxRotation: 0 }, grid: { display: false } },
                  y: { title: { display: !sade, text: "°C" }, grid: { color: renk("--cizgi") } } },
      },
    });
  }

  /* ---- şu an kartları: dış hava, sera içi, toprak nemi, kalibrasyon ---- */
  function simdiKartlari(cv) {
    if (!cv) return `<p class="bos">Canlı veri alınamadı.</p>`;
    const h = cv.dis, sn = cv.sensor, kal = cv.kalibrasyon;
    const dis = h ? `<div class="sk"><div class="b">Dışarısı · şimdi</div><div class="d">${derece(h.sicaklik_c)}<small>${kacis(h.durum || "")}</small></div>
        <div class="e">Nem %${h.nem_yuzde ?? "–"} · rüzgâr ${h.ruzgar_kmh ?? "–"} km/s · ${saat(h.zaman)}</div></div>`
      : `<div class="sk"><div class="b">Dışarısı</div><div class="e">Canlı hava verisi alınamadı.</div></div>`;
    if (!sn) return dis + `<div class="sk"><div class="b">Sera içi</div><div class="e">Bu seraya sensör cihazı bağlı değil. Risk dış hava tahminiyle hesaplanıyor.</div></div>`;
    const sim = sn.kaynak === "simulasyon" ? " · simülasyon" : "";
    const yas = sn.cevrimici ? `${sn.yas_dk} dk önce` : `çevrim dışı (${sn.yas_dk} dk)`;
    const ic = `<div class="sk"><div class="b">Sera içi${sim}</div><div class="d">${derece(sn.ic_sicaklik_c)}<small>nem %${sn.ic_nem_yuzde ?? "–"}</small></div>
        <div class="e">Isıtıcı ${sn.isitici_acik ? "açık" : "kapalı"} · ${yas}</div></div>`;
    const t = sn.toprak_nemi_yuzde, esik = cv.toprak_nemi_esik_yuzde, kuru = t != null && t < esik;
    const toprak = `<div class="sk ${kuru ? "uyari" : ""}"><div class="b">Toprak nemi${sim}</div><div class="d">%${t != null ? Math.round(t) : "–"}<small>${kuru ? "sulama gerekli" : "yeterli"}</small></div>
        <div class="e">Eşik %${esik}${sn.pompa_acik ? " · pompa çalıştı" : ""}</div></div>`;
    const kalK = kal ? `<div class="sk"><div class="b">Sensörle düzeltme</div><div class="d">${kal.ortalama > 0 ? "+" : ""}${sayi(kal.ortalama)}°<small>iç − dış</small></div>
        <div class="e">${kal.okuma} okumadan öğrenildi; risk sera içi tahminle hesaplanıyor.</div></div>` : "";
    return dis + ic + toprak + kalK;
  }

  window.F = { $, kacis, sayi, buyuk, derece, saat, gunKisa, gunUzun, gunAy, gunSaat, bugunMetni, bugunIso, yerelGun, tarih, aralik,
    pencereCumlesi, seraDurumu, api, jsonGonder, cikis, basHarfler, renk, temaUygula, temaDegistir, temaDinleyicileri,
    grafikCiz, simdiKartlari, OLAY, DURUM, SIRA, GUVEN };
  temaUygula(document.documentElement.dataset.tema || "acik", false);
})();
