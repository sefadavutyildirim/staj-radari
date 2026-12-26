"use strict";
// Eski rehberin bu iki adımı Bağlantılar ve ayarlar sayfasına taşındı
if (["#adim-ai", "#adim-mail"].includes(location.hash)) location.replace("/baglantilar" + location.hash);

(async () => {
  const d = await durumAl();
  if (!d) return;
  const hal = (id, tamam, metin) => {
    const e = document.getElementById(id);
    e.classList.toggle("tamam", !!tamam);
    e.querySelector(".hal").textContent = metin;
  };
  hal("adim-cv", d.cv, d.cv ? "Tamam" : "Adın kayıtlı değil");
  hal("tanitim-ai", d.ai_hazir, !d.ai ? "Bağlı değil" : d.ai_hazir ? "Kayıtlı" : "Adını kaydetmeni bekliyor");
  hal("tanitim-mail", d.mail, d.mail ? "Kayıtlı" : "Bağlı değil");
  hal("adim-alan", d.alan_cv, d.alan_cv ? `${d.alan_cv} CV hazır` : "Yapılmadı");
  hal("adim-liste", d.liste, d.liste ? `${d.liste} yer listede` : "Yapılmadı");
  hal("adim-gonder", false, d.bekleyen ? `${d.bekleyen} yer bekliyor` : "");
  document.getElementById("sinir").textContent = d.gunluk_sinir;
})();
