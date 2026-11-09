/* Kurum girişi: başarılıysa ?sonra= adresine (yoksa panele) yönlendirir */
const form = document.getElementById("giris-formu");
const hata = document.getElementById("giris-hata");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  hata.textContent = "";
  const dugme = form.querySelector("button");
  dugme.disabled = true;
  try {
    const r = await fetch("/api/giris", {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ kullanici: form.kullanici.value.trim(), sifre: form.sifre.value }),
    });
    if (!r.ok) throw new Error((await r.json()).detail || "Giriş yapılamadı");
    const sonra = new URLSearchParams(location.search).get("sonra");
    location.href = sonra && sonra.startsWith("/panel") ? sonra : "/panel/";
  } catch (err) {
    hata.textContent = err.message;
    form.sifre.select();
  } finally {
    dugme.disabled = false;
  }
});
