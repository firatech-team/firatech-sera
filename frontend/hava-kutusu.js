/* Tekrar kullanılabilir il/ilçe hava kutusu (giriş sayfası gibi herkese açık sayfalar için).
   Sayfada #hk-il (açılır kutu) ve #hk-govde olmalı. /api/hava/* uçları herkese açıktır (giriş gerekmez). */
(function () {
  "use strict";
  var sel = document.getElementById("hk-il");
  var govde = document.getElementById("hk-govde");
  if (!sel || !govde) return;

  function svgHava(kod, gunduz) {
    function w(ic, renk) {
      return '<span class="svg"><svg viewBox="0 0 24 24" fill="none" stroke="' + renk +
        '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ic + "</svg></span>";
    }
    var gunes = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>';
    var ay = '<path d="M21 12.8A8.5 8.5 0 1 1 11.2 3 6.6 6.6 0 0 0 21 12.8z"/>';
    var bulut = '<path d="M17.5 19a4.5 4.5 0 1 0-1.4-8.8A6 6 0 0 0 4.5 12.5 3.5 3.5 0 0 0 6 19z"/>';
    if (kod == null) return w('<circle cx="12" cy="12" r="9"/>', "#9aa6a0");
    if (kod <= 1) return gunduz ? w(gunes, "#E9A23B") : w(ay, "#8aa0b4");
    if (kod === 2) return w(bulut + (gunduz ? '<circle cx="17.5" cy="7" r="2.3" fill="#E9A23B" stroke="none"/>' : ""), "#90a4ae");
    if (kod === 3 || kod === 45 || kod === 48) return w(bulut, "#90a4ae");
    if ((kod >= 71 && kod <= 77) || kod === 85 || kod === 86) return w(bulut + '<path d="M9 20h.01M13 20h.01M11 22h.01"/>', "#7fb8d8");
    if (kod >= 95) return w(bulut + '<path d="M12 14l-2 4h4l-2 4"/>', "#8a6fd0");
    if (kod >= 51) return w(bulut + '<path d="M9 19l-1 2M13 19l-1 2M17 19l-1 2"/>', "#4b94d6");
    return w(bulut, "#90a4ae");
  }
  function renk(t) {
    if (t == null) return "var(--soluk)";
    if (t <= -3) return "#2563c9";
    if (t < 6) return "#2f80d0";
    if (t < 14) return "#1F9D55";
    if (t < 22) return "#157A42";
    if (t < 29) return "#E9A23B";
    return "#B42318";
  }
  function derece(t) { return t == null ? "—" : Math.round(t) + "°"; }

  function ciz(d) {
    var il = d.il;
    var h = '<div class="hk-il">' + svgHava(il.durum_kodu, il.gunduz) +
      '<div><div class="ad">' + il.ad + '</div><div class="d">' + il.durum + "</div></div>" +
      '<div class="derece" style="color:' + renk(il.sicaklik_c) + '">' + derece(il.sicaklik_c) + "</div></div>";
    h += '<div class="hk-grid">';
    d.ilceler.forEach(function (ic) {
      h += '<div class="hk-ilce">' + svgHava(ic.durum_kodu, ic.gunduz) +
        '<div class="ad">' + ic.ad + '</div><div class="derece" style="color:' + renk(ic.sicaklik_c) + '">' + derece(ic.sicaklik_c) + "</div></div>";
    });
    h += "</div>";
    govde.innerHTML = h;
  }

  function yukle(plaka) {
    govde.innerHTML = '<div class="hk-bos">Yükleniyor…</div>';
    fetch("/api/hava/il/" + plaka, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(ciz)
      .catch(function () { govde.innerHTML = '<div class="hk-bos">Hava verisi şu an alınamadı.</div>'; });
  }

  fetch("/api/hava/iller", { credentials: "same-origin" })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      d.iller.forEach(function (il) {
        var o = document.createElement("option");
        o.value = il.plaka; o.textContent = il.ad;
        if (il.plaka === 7) o.selected = true;          // Antalya (Kumluca pilotu)
        sel.appendChild(o);
      });
      yukle(sel.value || 7);
    })
    .catch(function () { govde.innerHTML = '<div class="hk-bos">İl listesi alınamadı.</div>'; });

  sel.addEventListener("change", function () { yukle(sel.value); });
})();
