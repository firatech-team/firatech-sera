/* Tarım asistanı sohbet balonu (panel). Yalnızca backend'de asistan açıkken (GEMINI_API_ANAHTARI) görünür.
   window.F yardımcılarını kullanır: api (401'de girişe atar), jsonGonder, kacis. */
(function () {
  "use strict";
  var F = window.F || {};
  var kok = document.getElementById("asistan");
  if (!kok) return;
  var fab = document.getElementById("asistan-ac");
  var pencere = document.getElementById("asistan-pencere");
  var kapat = document.getElementById("asistan-kapat");
  var form = document.getElementById("asistan-form");
  var giris = document.getElementById("asistan-soru");
  var gonder = document.getElementById("asistan-gonder");
  var akis = document.getElementById("asistan-akis");

  function kacis(s) {
    if (F.kacis) return F.kacis(s);
    return String(s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function balon(metin, sinif) {
    var d = document.createElement("div");
    d.className = "asistan-balon " + sinif;
    d.innerHTML = kacis(metin).replace(/\n/g, "<br>");
    akis.appendChild(d);
    akis.scrollTop = akis.scrollHeight;
    return d;
  }

  function ac(goster) {
    pencere.hidden = !goster;
    fab.setAttribute("aria-expanded", goster ? "true" : "false");
    if (goster) setTimeout(function () { giris.focus(); }, 50);
  }

  fab.addEventListener("click", function () { ac(pencere.hidden); });
  kapat.addEventListener("click", function () { ac(false); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !pencere.hidden) ac(false);
  });

  var mesgul = false;
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var soru = giris.value.trim();
    if (!soru || mesgul) return;
    balon(soru, "ben");
    giris.value = "";
    mesgul = true;
    giris.disabled = true;
    gonder.disabled = true;
    var yaziliyor = balon("Yazıyor…", "bot yaziliyor");

    var istek = F.jsonGonder
      ? F.jsonGonder("/api/asistan", "POST", { soru: soru })
      : fetch("/api/asistan", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ soru: soru }) })
          .then(function (r) { if (!r.ok) throw new Error("Asistana ulaşılamadı"); return r.json(); });

    istek
      .then(function (d) { yaziliyor.remove(); balon((d && d.yanit) || "Yanıt alınamadı.", "bot"); })
      .catch(function (err) { yaziliyor.remove(); balon((err && err.message) || "Bir sorun oluştu, tekrar deneyin.", "bot hata"); })
      .finally(function () { mesgul = false; giris.disabled = false; gonder.disabled = false; giris.focus(); });
  });

  // Asistan yalnızca backend açıkken gösterilir (/api/saglik -> asistan: true)
  var saglik = F.api ? F.api("/api/saglik") : fetch("/api/saglik").then(function (r) { return r.json(); });
  saglik.then(function (d) { if (d && d.asistan) kok.hidden = false; }).catch(function () {});
})();
