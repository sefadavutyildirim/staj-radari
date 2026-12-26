"use strict";
// Her sayfada çalışır: menünün altındaki bilgiler, telefonda menü düğmesi, eski adresler, kaydedilmemiş yazı uyarısı.
(() => {
  // Menü tek listeye inmeden önceki adresler; yer imi ve eski bağlantılar çalışmaya devam eder
  const ESKI = { "#cv": "/cv", "#profil": "/profil", "#alanlar": "/profil#alanlar", "#radar": "/ilanlar", "#basvurularim": "/basvurularim", "#ayarlar": "/baglantilar#ayarlar" };
  if (location.pathname === "/" && ESKI[location.hash]) location.replace(ESKI[location.hash]);

  // Son bilinen bilgiler hemen yazılır; sayfa değişince menünün altı boşalıp dolmasın
  const yaz = (id, metin) => {
    document.getElementById(id).textContent = metin;
    sessionStorage.setItem(id, metin);
  };
  for (const id of ["menuAd", "menuAi", "menuMail", "menuGiden"]) if (sessionStorage.getItem(id)) yaz(id, sessionStorage.getItem(id));
  const AI_ADI = { gemini: "Gemini", groq: "Groq", openai: "OpenAI", ollama: "Ollama" };

  window.durumAl = async () => {
    let d;
    try {
      d = await (await fetch("/api/durum")).json();
    } catch {
      yaz("menuAd", "Program kapalı görünüyor");
      return null;
    }
    yaz("menuAd", d.ad || "Adın kayıtlı değil");
    yaz("menuAi", !d.ai ? "Yapay zeka bağlı değil" : d.ai_hazir ? `Yapay zeka: ${AI_ADI[d.ai_provider] || d.ai_provider}` : "Yapay zeka adını bekliyor");
    yaz("menuMail", d.mail ? "Mail bağlı" : "Mail bağlı değil");
    yaz("menuGiden", `Bugün giden mail: ${d.bugun_giden} / ${d.gunluk_sinir}`);
    return d;
  };
  window.durumAl();

  // Yazılıp kaydedilmemiş yerler; sayfadan çıkarken tarayıcı sorar
  window.kirli = new Set();
  window.addEventListener("beforeunload", (e) => { if (window.kirli.size) e.preventDefault(); });

  window.showToast = (msg, type = "info") => {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = `toast ${type}`;
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), Math.max(4500, String(msg).length * 60));
  };

  const dugme = document.getElementById("menuDugme"), menu = document.getElementById("menu");
  const ac = (acik) => { menu.classList.toggle("acik", acik); dugme.setAttribute("aria-expanded", String(acik)); };
  window.menuKapat = () => ac(false);
  dugme.addEventListener("click", () => ac(!menu.classList.contains("acik")));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && menu.classList.contains("acik")) { ac(false); dugme.focus(); }
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".sidebar")) ac(false); });

  document.querySelectorAll("[data-kopyala]").forEach((b) => b.addEventListener("click", async () => {
    const metin = document.getElementById(b.dataset.kopyala).textContent.trim();
    try {
      await navigator.clipboard.writeText(metin);
      window.showToast("Kopyalandı.", "success");
    } catch {
      window.showToast("Kopyalanamadı. Metni seçip kendin kopyala.", "error");
    }
  }));
})();
