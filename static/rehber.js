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
  const d = await istek("/api/durum");
  if (d.ok === false) return;
  hal("adim-cv", d.cv, d.cv ? `Tamam, ${d.ad}` : "Adın kayıtlı değil");
  hal("adim-ai", d.ai_hazir, !d.ai ? "Bağlı değil" : d.ai_hazir ? "Kayıtlı" : "Kayıtlı, 2. sekmede adını kaydetmeni bekliyor");
  hal("adim-mail", d.mail, d.mail ? `Kayıtlı, ${d.mail_adresi}` : "Bağlı değil");
  hal("adim-alan", d.alan_cv > 0, d.alan_cv ? `${d.alan_cv} CV hazır` : "Yapılmadı");
  hal("adim-liste", d.liste > 0, d.liste ? `${d.liste} yer listede` : "Yapılmadı");
  $("ai-kapat").hidden = !d.ai;
  $("mail-kapat").hidden = !d.mail;
  if (ilk) {
    ilk = false;
    if (d.ai_provider !== "none") $("ai-saglayici").value = d.ai_provider;
    saglayiciDegisti();
    $("mail-adres").value = d.mail_adresi;
    const hedef = location.hash && $(location.hash.slice(1));
    const acilacak = hedef || document.querySelector(".adim:not(.tamam)");
    if (acilacak) acilacak.open = true;
    if (hedef) hedef.scrollIntoView();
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
  if (r.ok && deneme) r = await istek(deneme, {});
  yaz(r);
  dugmeler.forEach((b) => (b.disabled = false));
  await durum();
  if (deneme && !r.ok) hal(form.closest(".adim").id, false, "Kaydedildi ama çalışmadı");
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
  kaydetVeDene(e.target, { smtp_user: adres, smtp_password: sifre, send_mode: "smtp" }, "/api/settings/test-email");
});
$("mail-kapat").addEventListener("click", () => kaydetVeDene($("mail-form"), { clear_smtp_password: true, send_mode: "draft" }));

durum();
