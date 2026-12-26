"use strict";
const $ = (id) => document.getElementById(id);
const ANAHTAR_SAYFASI = {
  groq: ["https://console.groq.com/keys", "Groq'un anahtar sayfasını aç, Create API Key düğmesine bas."],
  openai: ["https://platform.openai.com/api-keys", "OpenAI'nin anahtar sayfasını aç. Hesabına önceden para yüklemen gerekir."],
  ollama: ["https://ollama.com/download", "Önce Ollama'yı indirip kur, içinde llama3.2 modelini bir kez çalıştır."],
};
let ilk = true;

async function istek(yol, veri) {
  try {
    const r = await fetch(yol, veri === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(veri) });
    return await r.json();
  } catch {
    return { ok: false, message: "Programa ulaşılamadı. Siyah pencere kapanmış olabilir, BASLAT dosyasıyla yeniden aç." };
  }
}

function hal(id, tamam, metin) {
  $(id).classList.toggle("tamam", tamam);
  $(id).querySelector(".hal").textContent = metin;
}

async function durum() {
  const d = await durumAl();
  if (!d) return;
  hal("adim-ai", d.ai_hazir, !d.ai ? "Bağlı değil" : d.ai_hazir ? "Kayıtlı" : "Kayıtlı, \"Bilgilerim ve CV'lerim\" sayfasında adını kaydetmeni bekliyor");
  hal("adim-mail", d.mail, d.mail ? `Kayıtlı, ${d.mail_adresi}` : "Bağlı değil");
  $("ai-kapat").hidden = !d.ai;
  $("mail-kapat").hidden = !d.mail;
  if (ilk) {
    ilk = false;
    if (d.ai_provider !== "none") $("ai-saglayici").value = d.ai_provider;
    saglayiciDegisti();
    $("mail-adres").value = d.mail_adresi;
  }
}

function saglayiciDegisti() {
  const s = $("ai-saglayici").value, bilgi = ANAHTAR_SAYFASI[s];
  $("ai-anahtar-kutu").hidden = s === "ollama";
  $("ai-adres").replaceChildren();
  if (!bilgi) return;
  const a = document.createElement("a");
  Object.assign(a, { href: bilgi[0], target: "_blank", rel: "noopener noreferrer", textContent: bilgi[1] });
  $("ai-adres").append(a);
}
$("ai-saglayici").addEventListener("change", saglayiciDegisti);

// Kaydeder, sonra gerçekten çalışıyor mu diye dener; düğme iş bitene kadar kapalı kalır
async function kaydetVeDene(form, ayar, deneme) {
  const sonuc = form.querySelector(".sonuc"), dugmeler = form.querySelectorAll("button");
  const yaz = (r) => { sonuc.textContent = r.message; sonuc.className = `sonuc ${r.ok ? "iyi" : "hata"}`; };
  dugmeler.forEach((b) => (b.disabled = true));
  sonuc.className = "sonuc";
  sonuc.textContent = "Bekle...";
  let r = await istek("/api/settings", ayar);
  if (r.ok) ayarlariDoldur(r.settings);
  if (r.ok && deneme) r = await istek(deneme, {});
  yaz(r);
  dugmeler.forEach((b) => (b.disabled = false));
  await durum();
  if (deneme && !r.ok) hal(form.closest("section").id, false, "Kaydedildi ama çalışmadı");
}

$("ai-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const s = $("ai-saglayici").value, anahtar = $("ai-anahtar").value.trim();
  $("ai-anahtar").value = "";
  // Model boş bırakılır; program o sağlayıcının önerilen modelini kullanır
  kaydetVeDene(e.target, { ai_provider: s, ai_api_key: anahtar, ai_model: "" }, "/api/ai/test");
});
$("ai-kapat").addEventListener("click", () => kaydetVeDene($("ai-form"), { ai_provider: "none", clear_ai_api_key: true }));

$("mail-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const adres = $("mail-adres").value.trim(), sifre = $("mail-sifre").value;
  $("mail-sifre").value = "";
  kaydetVeDene(e.target, { smtp_user: adres, smtp_password: sifre }, "/api/settings/test-email");
});
$("mail-kapat").addEventListener("click", () => kaydetVeDene($("mail-form"), { clear_smtp_password: true }));

// ---- Ayarlar ----
const AYARLAR = ["daily_email_limit", "followup_days", "ollama_url", "smtp_host", "smtp_port", "imap_host", "imap_port"];
let ayarlar = {};

function modelleriYaz(liste, secili) {
  $("ai-model").replaceChildren(new Option("Program seçsin (önerilen)", ""), ...liste.map((m) => new Option(m.label || m.id, m.id)));
  if (secili && ![...$("ai-model").options].some((o) => o.value === secili)) $("ai-model").append(new Option(secili, secili));
  $("ai-model").value = secili || "";
}
function ayarlariDoldur(a) {
  ayarlar = a;
  for (const k of AYARLAR) $("ayar-form").elements[k].value = a[k] ?? "";
  modelleriYaz([], a.ai_model);
}
$("ayar-form").addEventListener("submit", (e) => {
  e.preventDefault();
  kaydetVeDene(e.target, Object.fromEntries(new FormData(e.target)));
});
$("modelleri-getir").addEventListener("click", async (e) => {
  const not = $("model-notu"), secili = $("ai-model").value;
  if (ayarlar.ai_provider === "none") return void (not.textContent = "Önce yukarıdan yapay zekanı bağla.");
  e.target.disabled = true;
  not.textContent = "Getiriliyor...";
  const r = await istek("/api/ai/models", { ai_provider: ayarlar.ai_provider, ollama_url: $("ayar-form").elements.ollama_url.value.trim() });
  e.target.disabled = false;
  if (r.models?.length) modelleriYaz(r.models, secili);
  not.textContent = !r.models?.length ? r.message || "Model listesi alınamadı." : r.live ? "Hesabında açık olan modeller." : "Bu iş için önerilen modeller.";
});

// ---- Her şeyi sil: önce sorar ----
$("sil").addEventListener("click", () => {
  const dugme = (sinif, metin, is) => Object.assign(document.createElement("button"), { type: "button", className: `btn ${sinif}`, textContent: metin, onclick: is });
  const yer = $("sil-yer"), eski = $("sil");
  const evet = dugme("btn-danger-outline", "Evet, hepsini sil", async () => {
    evet.disabled = true;
    const r = await istek("/api/reset-data", {});
    if (r.ok) location.href = "/";
    else showToast(r.message, "error");
  });
  const vazgec = dugme("btn-outline", "Vazgeç", () => { yer.replaceChildren(eski); eski.focus(); });
  yer.replaceChildren(vazgec, evet);
  vazgec.focus();
});

(async () => {
  const r = await istek("/api/bootstrap");
  if (r.settings) ayarlariDoldur(r.settings);
  await durum();
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
})();
