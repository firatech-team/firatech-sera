/* Fıratech kurum paneli: /api/risk-map → Leaflet, /api/seralar/{id}/risk → Chart.js */
const RENK = { "yüksek": "#d64541", "orta": "#e39b2d", "düşük": "#2f9e5f", "veri_yok": "#9aa5a0" };
const SINIF = { "yüksek": "yuksek", "orta": "orta", "düşük": "dusuk" };
const OLAY_ADI = { don: "Don", sicak: "Aşırı sıcak" };
const GUN = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];

const durum = { olay: "hepsi", katmanlar: {}, secili: null, grafik: null, veri: null };

const harita = L.map("harita", { zoomControl: false }).setView([36.356, 30.288], 14);
L.control.zoom({ position: "bottomright" }).addTo(harita);
L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
  maxZoom: 19, subdomains: "abcd",
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>',
}).addTo(harita);
const seraKatmani = L.layerGroup().addTo(harita);

const $ = (id) => document.getElementById(id);
const api = async (yol, secenek) => {
  const r = await fetch(yol, secenek);
  if (!r.ok) throw new Error(`${yol}: ${r.status}`);
  return r.json();
};
const saat = (iso) => iso ? iso.slice(11, 16) : "";
const gunSaat = (iso) => { const d = new Date(iso); return `${GUN[d.getDay()]} ${saat(iso)}`; };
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
  $("ilce-baslik").textContent = `${o.ilce} · ${o.sera_sayisi} sera · ${o.ciftci_sayisi} çiftçi`;

  const cipler = [];
  if (o.senaryo) cipler.push(`<span class="cip demo">DEMO: ${OLAY_ADI[o.senaryo]} senaryosu</span>`);
  if (o.son_hesaplama) cipler.push(`<span class="cip">Son hesaplama ${gunSaat(o.son_hesaplama)}</span>`);
  if (o.sonraki_calisma) cipler.push(`<span class="cip">Sonraki ${saat(o.sonraki_calisma)}</span>`);
  o.veri_kaynaklari.forEach((k) => cipler.push(`<span class="cip ${k === "canli" ? "iyi" : "uyari"}">Tahmin: ${k === "canli" ? "canlı" : "önbellek"}</span>`));
  cipler.push(`<span class="cip ${o.dinamik_esik ? "iyi" : "uyari"}">Dinamik eşik ${o.dinamik_esik ? "açık" : "yok"}</span>`);
  if (o.temsili_esik) cipler.push(`<span class="cip uyari">Temsili ürün eşiği</span>`);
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
    const popup = `<div class="popup"><b>${kacis(p.ad)}</b><div class="soluk">${kacis(p.urun_adi)} · ${kacis(p.ciftci)}</div>${satir("don")}${satir("sicak")}</div>`;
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
      <div><div class="ad">${kacis(p.ad)}</div><div class="alt">${kacis(p.urun_adi)} · ${kacis(p.ciftci)}</div></div>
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
  const d = await api(`/api/seralar/${id}/risk`);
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
        ${p.model_sayisi} model, güven ${p.guven} · hazırlık ${gunSaat(p.hazirlik_saati)}</div>`).join("")
    : `<p class="bos">Önümüzdeki 3 günde eşik aşımı yok.</p>`;

  grafikCiz(d, olaylar);
  $("detay").classList.remove("gizli");
}

function grafikCiz(d, olaylar) {
  const ana = d.olaylar[olaylar[0]] || d.olaylar.don || d.olaylar.sicak;
  if (!ana) return;
  const etiketler = ana.saatlik.map((h) => gunSaat(h.saat));
  const veri = [{
    type: "line", label: "Dış sıcaklık (model ort.) °C", data: ana.saatlik.map((h) => h.sicaklik_c),
    borderColor: "#14251c", backgroundColor: "#14251c", borderWidth: 2, pointRadius: 0, tension: .3, yAxisID: "y",
  }];
  olaylar.forEach((o) => {
    const r = d.olaylar[o]; if (!r) return;
    const renk = o === "don" ? "#2f6fd6" : "#e0662b";
    veri.push({
      type: "line", label: `${OLAY_ADI[o]} eşiği ${r.esik_c}°C${r.temsili_esik ? " (temsili)" : ""}`,
      data: r.saatlik.map(() => r.esik_c), borderColor: renk, borderDash: [6, 4], borderWidth: 1.5, pointRadius: 0, yAxisID: "y",
    });
    veri.push({
      type: "bar", label: `${OLAY_ADI[o]} risk skoru`, data: r.saatlik.map((h) => h.skor), yAxisID: "y2",
      backgroundColor: r.saatlik.map((h) => (h.skor >= .6 ? "#d64541" : h.skor >= .3 ? "#e39b2d" : renk) + "99"),
      borderRadius: 1, barPercentage: 1, categoryPercentage: 1,
    });
  });
  if (durum.grafik) durum.grafik.destroy();
  durum.grafik = new Chart($("grafik"), {
    data: { labels: etiketler, datasets: veri },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: {
        x: { ticks: { maxTicksLimit: 12, font: { size: 10 } }, grid: { display: false } },
        y: { title: { display: true, text: "°C" }, grid: { color: "#eef1ed" } },
        y2: { position: "right", min: 0, max: 1, title: { display: true, text: "Risk skoru" }, grid: { display: false } },
      },
    },
  });
}

/* ---------------- olaylar ---------------- */
document.querySelectorAll(".sekme button").forEach((b) => b.addEventListener("click", async () => {
  document.querySelectorAll(".sekme button").forEach((x) => x.classList.toggle("aktif", x === b));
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
$("btn-hesapla").addEventListener("click", () => hesapla());
$("btn-don").addEventListener("click", () => hesapla("don"));
$("btn-sicak").addEventListener("click", () => hesapla("sicak"));

async function yenile(ilk = false) {
  try { await haritayiYukle(ilk); await ozetiYukle(); }
  catch (e) { console.error(e); $("durum").innerHTML = `<span class="cip uyari">Servise ulaşılamadı: ${kacis(e.message)}</span>`; }
}
yenile(true).then(() => {
  const m = location.hash.match(/sera=(\d+)/);  // paylaşılabilir bağlantı: /panel/#sera=3
  if (m) seraSec(+m[1], true);
});
setInterval(yenile, 60_000);
