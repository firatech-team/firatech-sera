/* Fıratech kurum paneli: /api/risk-map → Leaflet, /api/seralar/{id}/risk → Chart.js */
/* Renkler CSS değişkenlerinden okunur; tema değişince yeniden okunur (bkz. temaUygula) */
const cssDegisken = (ad) => getComputedStyle(document.documentElement).getPropertyValue(ad).trim();
let RENK = {}, CR = {};
function renkleriOku() {
  RENK = { "yüksek": cssDegisken("--yuksek"), "orta": cssDegisken("--orta"), "düşük": cssDegisken("--dusuk"), "veri_yok": cssDegisken("--yok") };
  CR = { cizgi: cssDegisken("--grafik-cizgi"), izgara: cssDegisken("--grafik-izgara"), soluk: cssDegisken("--soluk"),
         don: cssDegisken("--mavi"), sicak: cssDegisken("--turuncu"), marka: cssDegisken("--marka"), kart: cssDegisken("--kart") };
  if (window.Chart) { Chart.defaults.color = CR.soluk; Chart.defaults.borderColor = CR.izgara; Chart.defaults.font.family = "Inter, system-ui, sans-serif"; }
}
renkleriOku();

/* "Şimdi" çizgisi ve geçmiş saatlerin gölgelenmesi (Chart.js eklentisi) */
const simdiEklentisi = {
  id: "simdi",
  beforeDatasetsDraw(ch, _a, o) {
    if (o.indeks == null || o.indeks < 0) return;
    const { ctx, chartArea: a, scales: { x } } = ch;
    const xs = x.getPixelForValue(o.indeks);
    ctx.save();
    ctx.fillStyle = cssDegisken("--kart-2"); ctx.globalAlpha = .6;
    ctx.fillRect(a.left, a.top, Math.max(0, xs - a.left), a.bottom - a.top);
    ctx.globalAlpha = 1; ctx.strokeStyle = CR.cizgi; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(xs, a.top); ctx.lineTo(xs, a.bottom); ctx.stroke();
    ctx.setLineDash([]); ctx.fillStyle = CR.cizgi; ctx.font = "600 10px Inter, system-ui, sans-serif";
    ctx.fillText("şimdi", xs + 4, a.top + 10);
    ctx.restore();
  },
};
function simdiIndeksi(saatler) {
  const n = new Date(); const simdi = n.getTime();
  let k = -1;
  saatler.forEach((s, i) => { if (new Date(s).getTime() <= simdi) k = i; });
  return k;
}
const SINIF = { "yüksek": "yuksek", "orta": "orta", "düşük": "dusuk" };
const KADEME = { onlem: "⚠️ Önlem alın (en az 2 model eşiği aşıyor)", takip: "👀 Takip edin (henüz netleşmedi)" };
const OLAY_ADI = { don: "Don", sicak: "Aşırı sıcak" };
const GUN = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];

const durum = { olay: "hepsi", katmanlar: {}, secili: null, grafik: null, cizelge: null, veri: null, secimIsareti: null };

const harita = L.map("harita", { zoomControl: false }).setView([36.356, 30.288], 14);
L.control.zoom({ position: "topleft" }).addTo(harita);
// Altlık: Esri World Street Map (sokak) + Esri World Imagery (uydu; seralar görünür). İkisi de anahtarsız,
// atıf zorunlu. (OpenStreetMap karoları doğrudan kullanımda engellendiği için Esri sağlayıcısı kullanılıyor.)
const sokak = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", {
  maxZoom: 19, className: "sokak-katmani", attribution: "Harita &copy; Esri, HERE, Garmin, OpenStreetMap katkıcıları",
});
const uydu = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
  maxZoom: 19, attribution: "Görüntü &copy; Esri, Maxar, Earthstar Geographics",
});
uydu.addTo(harita);
// Kap tam boyutuna geç gelirse Leaflet'e yeni boyutu bildir; yoksa harita tek sıra karo yükleyip siyah kalır.
let haritaRaf;
new ResizeObserver(() => { cancelAnimationFrame(haritaRaf); haritaRaf = requestAnimationFrame(() => harita.invalidateSize({ pan: false })); }).observe(document.getElementById("harita"));
/* Karo hataları birikirse (internet yok) altlığı gizle; ilk başarılı karoda geri getir */
let karoHatasi = 0;
[uydu, sokak].forEach((k) => {
  k.on("tileerror", () => { if (++karoHatasi >= 4) $("harita").classList.add("harita-cevrimdisi"); });
  k.on("tileload", () => { karoHatasi = 0; $("harita").classList.remove("harita-cevrimdisi"); });
});
L.control.layers({ "Uydu": uydu, "Harita": sokak }, null, { position: "topleft" }).addTo(harita);
const seraKatmani = L.layerGroup().addTo(harita);

const $ = (id) => document.getElementById(id);
const api = async (yol, secenek) => {
  const r = await fetch(yol, secenek);
  if (r.status === 401 && !yol.startsWith("/api/ben")) { location.href = "/giris?sonra=" + encodeURIComponent(location.pathname + location.hash); }
  if (!r.ok) throw new Error(`${yol}: ${r.status}`);
  return r.json();
};
const saat = (iso) => iso ? iso.slice(11, 16) : "";
const gunSaat = (iso) => { const d = new Date(iso); return `${GUN[d.getDay()]} ${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")} ${saat(iso)}`; };
const skorYazi = (s) => (s ?? 0).toFixed(2);
const kacis = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ---------------- özet ---------------- */
async function ozetiYukle() {
  const o = await api("/api/ozet");
  const olaylar = durum.olay === "hepsi" ? ["don", "sicak"] : [durum.olay];
  // Tümü görünümünde sera başına en kötü seviye sayılır (harita ile tutarlı)
  if (durum.olay === "hepsi" && durum.veri) {
    const s = { "yüksek": 0, "orta": 0, "düşük": 0 };
    durum.veri.features.forEach((f) => { if (s[f.properties.seviye] !== undefined) s[f.properties.seviye]++; });
    $("say-yuksek").textContent = s["yüksek"]; $("say-orta").textContent = s.orta; $("say-dusuk").textContent = s["düşük"];
  } else {
    const t = (sev) => olaylar.reduce((a, k) => a + (o.seviyeler[k]?.[sev] || 0), 0);
    $("say-yuksek").textContent = t("yüksek"); $("say-orta").textContent = t("orta"); $("say-dusuk").textContent = t("düşük");
  }
  $("ilce-baslik").textContent = `${o.ilce ? o.ilce + " · " : ""}${o.sera_sayisi} sera · ${o.ciftci_sayisi} çiftçi`;
  const bant = $("cevrimdisi-bant");
  if (o.cevrimdisi) {
    bant.innerHTML = `<b>Çevrim dışı mod</b> — tahminler ${o.tahmin_onbellek_zamani ? gunSaat(o.tahmin_onbellek_zamani) : "son kayıt"} önbelleğinden; ` +
      `sensörler ve risk hesabı yerel olarak çalışmaya devam ediyor. Telegram mesajları bağlantı gelince gönderilecek.`;
    bant.classList.remove("gizli");
  } else bant.classList.add("gizli");

  const cipler = [];
  if (o.senaryo) cipler.push(`<span class="cip demo">DEMO: ${OLAY_ADI[o.senaryo]} senaryosu</span>`);
  if (o.cevrimdisi) cipler.push(`<span class="cip uyari">İnternet yok · önbellek</span>`);
  if (o.son_hesaplama) cipler.push(`<span class="cip">Son hesaplama ${gunSaat(o.son_hesaplama)}</span>`);
  if (o.sonraki_calisma) cipler.push(`<span class="cip">Sonraki ${saat(o.sonraki_calisma)}</span>`);
  o.veri_kaynaklari.forEach((k) => cipler.push(`<span class="cip ${k === "canli" ? "iyi" : "uyari"}">Tahmin: ${k === "canli" ? "canlı" : "önbellek"}</span>`));
  cipler.push(`<span class="cip ${o.dinamik_esik ? "iyi" : "uyari"}">Dinamik eşik ${o.dinamik_esik ? "açık" : "yok"}</span>`);
  // yeni panelle aynı: model eğitilmiş olsa da model_agirligi 0 iken skora girmez
  cipler.push(o.model_etkin ? `<span class="cip iyi">ML modeli skorda</span>`
    : o.model ? `<span class="cip">ML modeli: eğitildi, skora girmiyor (doğrulama bekliyor)</span>`
    : `<span class="cip">ML modeli yok</span>`);
  if (o.sensorlu_sera) cipler.push(`<span class="cip ${o.cevrimici_sensor ? "iyi" : "uyari"}">Sensör ${o.cevrimici_sensor}/${o.sensorlu_sera} çevrimiçi</span>`);
  if (o.simulasyon) cipler.push(`<span class="cip demo">Sensör simülasyonu</span>`);
  if (o.temsili_esik) cipler.push(`<span class="cip uyari">Eşik uzman teyidi bekliyor</span>`);
  if (o.llm) cipler.push(`<span class="cip iyi" title="Metindeki her saat ve sıcaklık kodla doğrulanır">Uyarı metni: ${kacis(o.llm)} (yerel)</span>`);
  cipler.push(`<span class="cip ${o.bildirim_modu === "gercek" ? "iyi" : ""}">Telegram: ${o.bildirim_modu === "gercek" ? "aktif" : "kuru çalışma"}</span>`);
  $("durum").innerHTML = cipler.join("");

  $("bildirim-listesi").innerHTML = o.son_bildirimler.length
    ? o.son_bildirimler.map((b) => `<li><div class="ust"><span>${kacis(b.sera)} · ${OLAY_ADI[b.olay]}</span><span>${gunSaat(b.zaman)} · ${kacis(b.durum.replace("_", " "))}</span></div>${kacis(b.mesaj)}</li>`).join("")
    : `<li class="bos">Henüz bildirim yok.</li>`;
}

/* ---------------- harita + liste ---------------- */
function seraSeviyesi(p) {
  if (durum.olay === "hepsi") return { seviye: p.seviye, skor: p.skor };
  const r = p[durum.olay];
  return r ? { seviye: r.seviye, skor: r.skor } : { seviye: "veri_yok", skor: null };
}

async function haritayiYukle(ilk = false) {
  durum.veri = await api(`/api/risk-map?olay=${durum.olay}`);
  seraKatmani.clearLayers();
  durum.katmanlar = {};
  const sinirlar = [];
  const ozellikler = [...durum.veri.features].sort((a, b) => (b.properties.skor ?? -1) - (a.properties.skor ?? -1));

  ozellikler.forEach((f) => {
    const p = f.properties, { seviye, skor } = seraSeviyesi(p), renk = RENK[seviye] || RENK.veri_yok;
    const poligon = L.geoJSON(f.geometry, { style: { color: renk, weight: 2, fillColor: renk, fillOpacity: .45 } });
    const isaret = L.circleMarker(p.merkez, {
      radius: seviye === "yüksek" ? 11 : 8, color: "#fff", weight: 2, fillColor: renk, fillOpacity: 1,
    });
    const satir = (o) => p[o] ? `<div class="satir"><span>${OLAY_ADI[o]}</span><b style="color:${RENK[p[o].seviye]}">${p[o].seviye} · ${skorYazi(p[o].skor)}</b></div>` : "";
    const sn = p.sensor;
    const snSatir = sn ? `<div class="satir"><span>Sera içi${sn.kaynak === "simulasyon" ? " (sim.)" : ""}</span><b>${sn.ic_sicaklik_c ?? "–"}°C · toprak %${sn.toprak_nemi_yuzde ?? "–"}</b></div>` : "";
    const popup = `<div class="popup"><b>${kacis(p.ad)}</b><div class="soluk">${kacis(p.urun_adi)} · ${kacis(p.ciftci)}</div>${satir("don")}${satir("sicak")}${snSatir}</div>`;
    [poligon, isaret].forEach((k) => { k.bindPopup(popup); k.on("click", () => seraSec(p.id)); k.addTo(seraKatmani); });
    durum.katmanlar[p.id] = { isaret };
    sinirlar.push(p.merkez);
  });
  if (ilk && sinirlar.length) harita.fitBounds(sinirlar, { padding: [60, 60], maxZoom: 15 });

  $("sera-sayisi").textContent = `${ozellikler.length} sera`;
  $("sera-listesi").innerHTML = ozellikler.map((f) => {
    const p = f.properties, { seviye, skor } = seraSeviyesi(p), renk = RENK[seviye] || RENK.veri_yok;
    return `<li data-id="${p.id}" class="${durum.secili === p.id ? "secili" : ""}">
      <span class="nokta" style="background:${renk}"></span>
      <div><div class="ad">${kacis(p.ad)}</div><div class="alt">${kacis(p.urun_adi)} · ${kacis(p.ciftci)}${p.sensor && p.sensor.ic_sicaklik_c != null
        ? `<span class="ic-cip" title="Sera içi (sensör)">iç ${p.sensor.ic_sicaklik_c.toFixed(1)}° · %${Math.round(p.sensor.toprak_nemi_yuzde ?? 0)}</span>` : ""}</div></div>
      <div><div class="skor" style="color:${renk}">${skor == null ? "–" : skorYazi(skor)}</div>
      <div class="cubuk"><i style="width:${(skor || 0) * 100}%;background:${renk}"></i></div></div></li>`;
  }).join("");
  document.querySelectorAll("#sera-listesi li").forEach((li) => li.addEventListener("click", () => seraSec(+li.dataset.id, true)));
}

/* ---------------- sera detayı ---------------- */
async function seraSec(id, ucus = false) {
  durum.secili = id;
  history.replaceState(null, "", `#sera=${id}`);
  document.querySelectorAll("#sera-listesi li").forEach((li) => li.classList.toggle("secili", +li.dataset.id === id));
  const [d, cv] = await Promise.all([api(`/api/seralar/${id}/risk`), api(`/api/seralar/${id}/canli`).catch(() => null)]);
  simdiKartlari(cv);
  const f = durum.veri.features.find((x) => x.properties.id === id);
  if (ucus && f) harita.flyTo(f.properties.merkez, 16, { duration: .6 });

  $("detay-ad").textContent = d.ad;
  $("detay-alt").textContent = `${d.urun_adi} · ${d.ilce}${f ? " · " + f.properties.ciftci : ""}`;
  const olaylar = durum.olay === "hepsi" ? ["don", "sicak"] : [durum.olay];
  $("detay-rozetler").innerHTML = olaylar.filter((o) => d.olaylar[o]).map((o) => {
    const r = d.olaylar[o];
    return `<span class="rozet ${SINIF[r.seviye]}">${OLAY_ADI[o]}: ${r.seviye} · ${skorYazi(r.skor)}</span>`;
  }).join("");

  const pencereler = olaylar.flatMap((o) => (d.olaylar[o]?.pencereler || []).map((p) => ({ ...p, olay: o })));
  $("detay-pencereler").innerHTML = pencereler.length
    ? pencereler.map((p) => `<div class="pencere ${SINIF[p.seviye]}">
        <b>${OLAY_ADI[p.olay]} · ${gunSaat(p.baslangic)}–${saat(p.bitis)}</b>
        Skor ${skorYazi(p.skor)} (${p.seviye}) · ${p.olay === "don" ? "en düşük" : "en yüksek"} ${p.uc_deger_c}°C (${saat(p.uc_saat)})<br>
        ${p.model_sayisi} model, güven ${p.guven} · hazırlık ${gunSaat(p.hazirlik_saati)}${KADEME[p.kademe] ? "<br>" + KADEME[p.kademe] : ""}</div>`).join("")
    : `<p class="bos">Tahmin ufkunda eşik aşımı yok.</p>`;

  grafikCiz(d, olaylar, cv);
  $("detay").classList.remove("gizli");
}

function grafikCiz(d, olaylar, cv) {
  const ana = d.olaylar[olaylar[0]] || d.olaylar.don || d.olaylar.sicak;
  if (!ana) return;
  const etiketler = ana.saatlik.map((h) => gunSaat(h.saat));
  const kalibre = !!ana.kalibrasyon;
  const veri = [{
    type: "line", label: kalibre ? "Sera içi tahmin °C (sensörle kalibre)" : "Dış sıcaklık tahmini °C (model ort.)",
    data: ana.saatlik.map((h) => h.sicaklik_c),
    borderColor: CR.cizgi, backgroundColor: CR.cizgi, borderWidth: 2, pointRadius: 0, tension: .3, yAxisID: "y",
  }];
  if (kalibre) veri.push({
    type: "line", label: "Dış tahmin °C", data: ana.saatlik.map((h) => h.dis_c),
    borderColor: CR.soluk, borderWidth: 1, borderDash: [2, 3], pointRadius: 0, tension: .3, yAxisID: "y",
  });
  if (cv && cv.seri.length) {
    // sensör ölçümlerini grafiğin saat eksenine oturt (saat başına ortalama)
    const saatlik = {};
    cv.seri.forEach((o) => { if (o.ic_sicaklik_c == null) return; const k = o.zaman.slice(0, 13); (saatlik[k] ||= []).push(o.ic_sicaklik_c); });
    const olcum = ana.saatlik.map((h) => { const v = saatlik[h.saat.slice(0, 13)]; return v ? +(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1) : null; });
    if (olcum.some((v) => v != null)) veri.push({
      type: "line", label: `Sera içi ölçüm °C${cv.sensor?.kaynak === "simulasyon" ? " (simülasyon)" : ""}`, data: olcum,
      borderColor: CR.marka, backgroundColor: CR.marka, borderWidth: 2, pointRadius: 1.5, spanGaps: false, tension: .2, yAxisID: "y",
    });
  }
  olaylar.forEach((o) => {
    const r = d.olaylar[o]; if (!r) return;
    const renk = CR[o];
    veri.push({
      type: "line", label: `${OLAY_ADI[o]} eşiği ${r.esik_c}°C${r.temsili_esik ? " (teyit bekliyor)" : ""}`,
      data: r.saatlik.map(() => r.esik_c), borderColor: renk, borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0, yAxisID: "y",
    });
    veri.push({
      type: "bar", label: `${OLAY_ADI[o]} risk skoru`, data: r.saatlik.map((h) => h.skor), yAxisID: "y2",
      backgroundColor: r.saatlik.map((h) => (h.skor >= .6 ? RENK["yüksek"] : h.skor >= .3 ? RENK.orta : renk) + "99"),
      borderRadius: 1, barPercentage: 1, categoryPercentage: 1,
    });
  });
  if (durum.grafik) durum.grafik.destroy();
  durum.grafik = new Chart($("grafik"), {
    plugins: [simdiEklentisi],
    data: { labels: etiketler, datasets: veri },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } },
                 simdi: { indeks: simdiIndeksi(ana.saatlik.map((h) => h.saat)) } },
      scales: {
        x: { ticks: { maxTicksLimit: 12, font: { size: 10 } }, grid: { display: false } },
        y: { title: { display: true, text: "°C" }, grid: { color: CR.izgara } },
        y2: { position: "right", min: 0, max: 1, title: { display: true, text: "Risk skoru" }, grid: { display: false } },
      },
    },
  });
}

/* ---------------- olaylar ---------------- */
document.querySelectorAll(".sekme button").forEach((b) => b.addEventListener("click", async () => {
  document.querySelectorAll(".sekme button").forEach((x) => { x.classList.toggle("aktif", x === b); x.setAttribute("aria-selected", x === b); });
  durum.olay = b.dataset.olay;
  await yenile();
  if (durum.secili) seraSec(durum.secili);
}));
$("detay-kapat").addEventListener("click", () => {
  $("detay").classList.add("gizli"); durum.secili = null;
  history.replaceState(null, "", location.pathname);
  document.querySelectorAll("#sera-listesi li").forEach((li) => li.classList.remove("secili"));
});

async function hesapla(senaryo) {
  const dugmeler = document.querySelectorAll(".dugmeler button");
  dugmeler.forEach((x) => (x.disabled = true));
  try {
    await api(`/api/hesapla${senaryo ? `?senaryo=${senaryo}` : ""}`, { method: "POST" });
    await yenile();
    if (durum.secili) seraSec(durum.secili);
  } catch (e) { alert("Hesaplama başarısız: " + e.message); }
  finally { dugmeler.forEach((x) => (x.disabled = false)); }
}
/* ---------------- ısıtma ve sulama: otomatik mod, elle kapatma (POST /mod, bütün cihazlar) ---------------- */
async function modYukle() {
  const m = await api("/mod").catch(() => null);
  if (!m) return;
  $("mod-otomatik").checked = m.otomatik_mod;
  $("mod-kapat").checked = m.elle_kapatma;
  const acik = Object.entries(m.cihazlar).filter(([, d]) => d.isitici_acik).map(([c]) => c);
  const n = Object.keys(m.cihazlar).length;
  $("mod-not").textContent = n
    ? `${n} cihaz bağlı${acik.length ? ` · ısıtıcı açık: ${acik.join(", ")}` : " · ısıtıcılar kapalı"}.`
    : "Henüz bağlı cihaz yok. Sera içi sıcaklık ürün eşiğinin altına inerse otomatik mod kapalıyken de ısıtıcı açılır; elle kapatma her şeyi kapatır.";
}
async function modDegistir(govde, kutu) {
  kutu.disabled = true;
  try { await api("/mod", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(govde) }); }
  catch (e) { alert("Değiştirilemedi: " + e.message); }
  finally { kutu.disabled = false; await modYukle(); }
}
$("mod-otomatik").addEventListener("change", (e) => modDegistir({ otomatik_mod: e.target.checked }, e.target));
$("mod-kapat").addEventListener("change", (e) => modDegistir({ elle_kapatma: e.target.checked }, e.target));
$("otomasyon").addEventListener("toggle", (e) => { if (e.target.open) modYukle(); });

$("btn-hesapla").addEventListener("click", () => hesapla());
$("btn-don").addEventListener("click", () => hesapla("don"));
$("btn-sicak").addEventListener("click", () => hesapla("sicak"));

/* ---------------- şu an: canlı hava + sensör ---------------- */
function simdiKartlari(cv) {
  const k = $("simdi-kartlar");
  if (!cv) { k.innerHTML = ""; return; }
  const h = cv.dis, sn = cv.sensor, kal = cv.kalibrasyon;
  const saatYaz = (iso) => iso ? iso.slice(11, 16) : "–";
  const dis = h ? `<div class="sk"><h4><span class="nokta-canli ${h.kaynak === "canli" ? "" : "kapali"}"></span>Dış hava · canlı</h4>
      <div class="deger">${h.sicaklik_c?.toFixed(1) ?? "–"}°<small>${kacis(h.durum)}</small></div>
      <div class="ek">Nem <b>%${h.nem_yuzde ?? "–"}</b> · çiy noktası <b>${h.ciy_noktasi_c ?? "–"}°</b><br>
      Rüzgâr <b>${h.ruzgar_kmh ?? "–"}</b> km/s (hamle ${h.hamle_kmh ?? "–"}) · bulut %${h.bulut_yuzde ?? "–"}<br>Open-Meteo · ${saatYaz(h.zaman)}</div></div>`
    : `<div class="sk"><h4>Dış hava</h4><p class="bos">Canlı veri alınamadı.</p></div>`;
  let ic, toprak;
  if (sn) {
    const sim = sn.kaynak === "simulasyon" ? `<span class="sim-etiket">simülasyon</span>` : "";
    const yasMetni = sn.cevrimici ? `${sn.yas_dk} dk önce` : `<b style="color:var(--yuksek-metin)">çevrim dışı · ${sn.yas_dk} dk</b>`;
    const fark = (sn.ic_sicaklik_c != null && sn.dis_sicaklik_c != null) ? (sn.ic_sicaklik_c - sn.dis_sicaklik_c) : null;
    ic = `<div class="sk"><h4><span class="nokta-canli ${sn.cevrimici ? "" : "kapali"}"></span>Sera içi · sensör ${sim}</h4>
      <div class="deger">${sn.ic_sicaklik_c?.toFixed(1) ?? "–"}°<small>nem %${sn.ic_nem_yuzde ?? "–"}</small></div>
      <div class="ek">${fark != null ? `Dışarıdan <b>${fark > 0 ? "+" : ""}${fark.toFixed(1)}°</b> · ` : ""}ısıtıcı <b>${sn.isitici_acik ? "açık" : "kapalı"}</b><br>${yasMetni} · ${kacis(sn.cihaz_id)}</div></div>`;
    const t = sn.toprak_nemi_yuzde, esik = cv.toprak_nemi_esik_yuzde, kuru = t != null && t < esik;
    toprak = `<div class="sk ${kuru ? "uyari" : ""}"><h4>Toprak nemi ${sim}</h4>
      <div class="deger">%${t != null ? Math.round(t) : "–"}<small>${kuru ? "sulama gerekli" : "yeterli"}</small></div>
      <div class="nem-cubuk" role="img" aria-label="Toprak nemi yüzde ${Math.round(t ?? 0)}, eşik yüzde ${esik}"><i style="width:${Math.min(100, t ?? 0)}%"></i><u style="left:${esik}%"></u></div>
      <div class="ek">Eşik %${esik}${sn.pompa_acik ? " · <b>pompa çalıştı</b>" : ""}</div><canvas id="toprak-mini" aria-hidden="true"></canvas></div>`;
  } else {
    ic = `<div class="sk"><h4>Sera içi · sensör</h4><p class="bos">Bu seraya cihaz bağlı değil.<br>Bağlamak için: <code>POST /api/cihazlar</code></p></div>`;
    toprak = `<div class="sk"><h4>Toprak nemi</h4><p class="bos">Sensör yok.</p></div>`;
  }
  const geceFark = kal ? ["0", "1"].map((g) => kal.dilimler[g]).filter((v) => v != null) : [];
  const kalKart = kal
    ? `<div class="sk"><h4>Kalibrasyon</h4><div class="deger">${geceFark.length ? (geceFark.reduce((a, b) => a + b, 0) / geceFark.length > 0 ? "+" : "") + (geceFark.reduce((a, b) => a + b, 0) / geceFark.length).toFixed(1) : "–"}°<small>gece iç−dış</small></div>
       <div class="ek">Ortalama ${kal.ortalama > 0 ? "+" : ""}${kal.ortalama}° · ${kal.okuma} okuma<br><b>Risk sera içi tahminle</b> hesaplanıyor</div></div>`
    : `<div class="sk"><h4>Kalibrasyon</h4><div class="deger">–</div><div class="ek">${sn ? "Yeterli okuma birikince" : "Sensör bağlanınca"} risk sera içi tahminle hesaplanır.<br>Şimdilik dış tahmin kullanılıyor.</div></div>`;
  k.innerHTML = dis + ic + toprak + kalKart;
  if (sn && cv.seri.length > 2) {
    if (durum.toprakMini) durum.toprakMini.destroy();
    durum.toprakMini = new Chart($("toprak-mini"), {
      type: "line", data: { labels: cv.seri.map((o) => o.zaman), datasets: [{ data: cv.seri.map((o) => o.toprak_nemi_yuzde),
        borderColor: CR.don, borderWidth: 1.5, pointRadius: 0, tension: .3 }] },
      options: { responsive: false, animation: false, plugins: { legend: { display: false }, tooltip: { enabled: false } },
                 scales: { x: { display: false }, y: { display: false, min: 0, max: 100 } } },
    });
  }
}

/* ---------------- bölge zaman çizelgesi ---------------- */
async function cizelgeYukle() {
  const z = await api("/api/zaman-cizelgesi");
  const olaylar = durum.olay === "hepsi" ? ["don", "sicak"] : [durum.olay];
  const renk = { don: CR.don, sicak: CR.sicak };
  if (durum.cizelge) durum.cizelge.destroy();
  durum.cizelge = new Chart($("cizelge"), {
    type: "bar",
    data: {
      labels: z.map((h) => gunSaat(h.saat)),
      datasets: olaylar.map((o) => ({
        label: OLAY_ADI[o], data: z.map((h) => h[o]), backgroundColor: renk[o], borderRadius: 2,
        barPercentage: 1, categoryPercentage: 1, stack: "s",
      })),
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${c.raw} sera` } } },
      scales: {
        x: { stacked: true, ticks: { maxTicksLimit: 4, font: { size: 10 }, maxRotation: 0 }, grid: { display: false } },
        y: { stacked: true, beginAtZero: true, ticks: { precision: 0, maxTicksLimit: 3, font: { size: 10 } }, grid: { color: CR.izgara } },
      },
    },
  });
}

/* ---------------- ürün eşikleri ve model ---------------- */
async function esikleriYukle() {
  const [urunler, model, vd] = await Promise.all([api("/api/urunler"), api("/api/model"), api("/api/veri-durumu").catch(() => null)]);
  const DURUM = { teyitli: ["iyi", "teyitli"], kaynakli: ["bilgi", "resmi · teyit bekliyor"], temsili: ["", "temsili"] };
  $("esik-tablosu").innerHTML = `<tr><th>Ürün</th><th>Don</th><th>Aşırı sıcak</th><th>Durum</th></tr>` +
    urunler.map((u) => `<tr><td>${kacis(u.ad)}</td><td class="sayi">${u.don_esik_c}°C</td><td class="sayi">${u.sicak_esik_c}°C</td>
      <td><span class="etiket ${DURUM[u.durum][0]}" title="${kacis(u.kaynak || "")}">${DURUM[u.durum][1]}</span></td></tr>`).join("");
  const kaynaklar = urunler.filter((u) => u.baglanti);
  $("esik-kaynak").innerHTML = kaynaklar.length
    ? "Kaynak: T.C. Tarım ve Orman Bakanlığı yayınları — " + kaynaklar.map((u) =>
        `<a href="${kacis(u.baglanti)}" target="_blank" rel="noopener">${kacis(u.ad)}</a>`).join(" · ")
    : "";
  const tarih = (x) => x ? new Date(x).toLocaleString("tr-TR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "–";
  $("veri-durumu").innerHTML = vd ? `<div>Tahmin: <b>${vd.gecmis_gun} gün geri, ${vd.tahmin_gun} gün ileri</b> (saatlik, 3 model)</div>
    <div>Geçmiş veri: <b>${vd.egitim_verisi_son ? vd.egitim_verisi_son.slice(0, 10) + " tarihine kadar" : "güncellenmedi"}</b>
      · son güncelleme ${tarih(vd.son_guncelleme)} · sıradaki ${tarih(vd.sonraki_guncelleme)}</div>` : "";
  const satir = (o) => {
    const m = model[o];
    if (!m) return `<div>${OLAY_ADI[o]}: <b>model yok</b> — skor ürün eşiği ve dinamik eşikle hesaplanıyor.</div>`;
    const k = m.metrikler;
    return `<div>${OLAY_ADI[o]}: <b>${kacis(m.algoritma)}</b> · PR-AUC ${k.pr_auc} (rastgeleye göre ${k.kazanc}×) · veri: ${kacis(m.egitim.kaynak)}${model.skora_giriyor ? "" : " · <b>skora girmiyor</b>"}</div>`;
  };
  const dz = model.duzeltme;
  const duz = dz && model.duzeltme_acik ? `<div>Tahmin düzeltme: <b>açık</b> · gece sapması ${Object.entries(dz).map(([m, r]) =>
      `${m} ${r.gece_sapma_once > 0 ? "+" : ""}${r.gece_sapma_once}→${r.gece_sapma_sonra > 0 ? "+" : ""}${r.gece_sapma_sonra}°C`).join(", ")}</div>`
    : `<div>Tahmin düzeltme: <b>kapalı</b>${dz ? " (tablo hazır, doğrulama bekliyor)" : ""} — ham model tahmini kullanılıyor.</div>`;
  $("model-durumu").innerHTML = duz + satir("don") + satir("sicak");
}

/* ---------------- kayıt formu ---------------- */
const form = $("kayit-formu");
function kayitAc() {
  form.reset(); $("kayit-hata").textContent = ""; $("kod-kutusu").classList.add("gizli");
  form.querySelector("button[type=submit]").disabled = false;
  const m = harita.getCenter();
  form.enlem.value = m.lat.toFixed(6); form.boylam.value = m.lng.toFixed(6);
  $("kayit-modal").classList.remove("gizli");
  form.ad.focus();
}
function kayitKapat() {
  $("kayit-modal").classList.add("gizli");
  if (durum.secimIsareti) { harita.removeLayer(durum.secimIsareti); durum.secimIsareti = null; }
}
function secimBitir() { document.body.classList.remove("secim-modu"); $("secim-ipucu").classList.add("gizli"); }
$("btn-kayit").addEventListener("click", kayitAc);
$("kayit-kapat").addEventListener("click", kayitKapat);
$("kayit-modal").addEventListener("click", (e) => { if (e.target.id === "kayit-modal") kayitKapat(); });
$("btn-konum-sec").addEventListener("click", () => {
  $("kayit-modal").classList.add("gizli");
  document.body.classList.add("secim-modu");
  $("secim-ipucu").classList.remove("gizli");
});
$("secim-iptal").addEventListener("click", (e) => { e.preventDefault(); secimBitir(); $("kayit-modal").classList.remove("gizli"); });
harita.on("click", (e) => {
  if (!document.body.classList.contains("secim-modu")) return;
  form.enlem.value = e.latlng.lat.toFixed(6); form.boylam.value = e.latlng.lng.toFixed(6);
  if (durum.secimIsareti) harita.removeLayer(durum.secimIsareti);
  durum.secimIsareti = L.circleMarker(e.latlng, { radius: 9, color: CR.marka, weight: 3, fillColor: CR.kart, fillOpacity: 1 }).addTo(harita);
  secimBitir();
  $("kayit-modal").classList.remove("gizli");
});
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(form), dugme = form.querySelector("button[type=submit]");
  dugme.disabled = true; $("kayit-hata").textContent = "";
  try {
    const r = await fetch("/api/register-farmer", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({
        ad: f.get("ad"), telefon: f.get("telefon") || null,
        seralar: [{ ad: f.get("sera_ad"), urun: f.get("urun"), enlem: +f.get("enlem"), boylam: +f.get("boylam") }],
      }),
    });
    const v = await r.json();
    if (!r.ok) throw new Error(Array.isArray(v.detail) ? v.detail.map((d) => d.msg).join(", ") : v.detail);
    $("kod-kutusu").innerHTML = `Kayıt tamam. Çiftçiye bu kodu verin:<div class="kod">${kacis(v.kayit_kodu)}</div>
      Telegram'da botu açıp <code>/start ${kacis(v.kayit_kodu)}</code> yazınca uyarılar başlar.`;
    $("kod-kutusu").classList.remove("gizli");
    await yenile();
  } catch (err) {
    $("kayit-hata").textContent = "Kaydedilemedi: " + err.message;
    dugme.disabled = false;
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { secimBitir(); kayitKapat(); } });

async function yenile(ilk = false) {
  try { await haritayiYukle(ilk); await Promise.all([ozetiYukle(), cizelgeYukle()]); }
  catch (e) { console.error(e); $("durum").innerHTML = `<span class="cip uyari">Servise ulaşılamadı: ${kacis(e.message)}</span>`; }
}
/* ---------------- tema ---------------- */
function temaEtiketi() {
  const koyu = document.documentElement.dataset.tema === "koyu";
  const d = $("btn-tema");
  d.setAttribute("aria-label", koyu ? "Açık temaya geç" : "Koyu temaya geç");
  d.title = koyu ? "Açık tema" : "Koyu tema";
}
function temaUygula(tema, kaydet) {
  document.documentElement.dataset.tema = tema;
  if (kaydet) { try { localStorage.setItem("firatech-tema", tema); } catch (e) {} }
  temaEtiketi();
  renkleriOku();
  if (durum.veri) { yenile(); if (durum.secili) seraSec(durum.secili); }
}
$("btn-tema").addEventListener("click", () =>
  temaUygula(document.documentElement.dataset.tema === "koyu" ? "acik" : "koyu", true));
/* Kayıtlı tercih yoksa işletim sistemi teması değişince panel de değişir */
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
  let kayitli = null;
  try { kayitli = localStorage.getItem("firatech-tema"); } catch (er) {}
  if (!kayitli) temaUygula(e.matches ? "koyu" : "acik", false);
});
temaEtiketi();

/* ---------------- kullanıcı ve rol ---------------- */
async function kullaniciYukle() {
  const b = await api("/api/ben").catch(() => null);
  if (!b) return;
  document.body.classList.toggle("izleyici", b.rol !== "yonetici");   // CSS sınıfı: yönetici dışındakilere düğmeleri gizler
  if (!b.giris_gerekli) return;
  const k = $("kullanici-satiri");
  k.innerHTML = `<span>${kacis(b.kullanici)} · ${({ yonetici: "yönetici", kooperatif: "kooperatif", ciftci: "çiftçi" })[b.rol] || ""}</span><button type="button" id="btn-cikis">Çıkış</button>`;
  k.hidden = false;
  $("btn-cikis").addEventListener("click", async () => { await fetch("/api/cikis", { method: "POST" }); location.href = "/giris"; });
}
kullaniciYukle();

esikleriYukle().catch(console.error);
yenile(true).then(() => {
  const m = location.hash.match(/sera=(\d+)/);  // paylaşılabilir bağlantı: /panel/#sera=3
  if (m) seraSec(+m[1], true);
});
setInterval(() => yenile().then(() => { if (durum.secili) seraSec(durum.secili); }), 60_000);
