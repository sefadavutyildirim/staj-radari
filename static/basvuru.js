"use strict";
const $ = (id) => document.getElementById(id);
const DURUM = { yeni: "", taslak: "Taslak hazır", gonderildi: "Gönderildi", takip_gerekli: "Gönderildi, yanıt yok", takip_gonderildi: "Hatırlatma gitti", yanit_geldi: "Yanıt geldi", mulakat: "Mülakat", teklif: "Teklif geldi", red: "Olumsuz" };
const YOL = { form: "Formla", ilan: "İlan sitesinden", diger: "Başka yoldan" };
const GRUP = [["Çok uygun", "75 ve üzeri"], ["Uygun", "60 ile 74 arası"], ["Denenebilir", "60 altı"]];
const PUAN = [["Alan ve görev", 40], ["Bildiğin araçlar", 25], ["Staj şartları", 25], ["Dil ve diğer", 10]];
let kayitlar = [], cvler = [], gonderebilir = false, yapayZeka = false, acik = null;

function el(tag, ozellik = {}, ...cocuk) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(ozellik)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k in e && k !== "list") e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...cocuk.filter((c) => c !== null && c !== undefined && c !== ""));
  return e;
}
const puan = (o) => (o.basvuru.puan || []).reduce((a, b) => a + b, 0);
const grup = (o) => (puan(o) >= 75 ? 0 : puan(o) >= 60 ? 1 : 2);
const formla = (o) => o.basvuru_yolu && o.basvuru_yolu !== "mail";
const gitti = (o) => !["yeni", "taslak"].includes(o.status) && (o.status !== "red" || !!o.sent_at);
const km = (o) => (o.basvuru.km == null ? "Uzaklık bilinmiyor" : `yaklaşık ${String(o.basvuru.km).replace(".", ",")} km`);
// Yalnız web adresi bağlantı olur; ilandan gelen başka türden adres tıklanamaz
const dis = (href, metin) => ["http:", "https:"].includes(new URL(href, location.href).protocol) ? el("a", { href, target: "_blank", rel: "noopener noreferrer" }, metin) : null;

async function istek(yol, veri, yontem = "POST") {
  try {
    const r = await fetch(yol, { method: yontem, headers: { "Content-Type": "application/json" }, body: JSON.stringify(veri) });
    return await r.json();
  } catch {
    return { ok: false, message: "Uygulamaya ulaşılamadı. Staj Radarı kapalı olabilir. Gönder'e bastıysan önce Gmail'de Gönderilenler'e bak." };
  }
}

function bugun() {
  const t = new Date();
  return new Date(t - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
function gun(o) {
  if (!o.sent_at) return "tarihi kayıtlı değil";
  const [g, s] = o.sent_at.split("T");
  return new Date(g + "T00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long" }) + (!s || s === "00:00:00" ? "" : ` ${s.slice(0, 5)}`);
}
function bilgi(o) {
  const b = o.basvuru;
  const harita = b.harita ? dis("https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(b.harita), "Haritada aç") : null;
  return el("section", {},
    el("h3", {}, "Neden uygun"), el("p", {}, b.neden),
    el("h3", {}, "Dikkat"), el("p", { class: "risk" }, b.risk),
    el("h3", {}, "Konum"), el("p", {}, `${b.adres} (${km(o)}) `, harita),
    ...(b.otomatik
      ? [el("h3", {}, "Puan nereden geliyor"), el("p", {}, "Program ilanın metnini CV'ndeki bilgilerle karşılaştırdı. Kimse elle kontrol etmedi.")]
      : [el("h3", {}, "Puanın dağılımı"), el("dl", { class: "kirilim" }, ...PUAN.flatMap(([ad, en], i) => [el("dt", {}, ad), el("dd", {}, `${b.puan[i]} / ${en}`)]))]),
    o.url || b.basvuru_url ? el("h3", {}, "Kaynak") : null,
    o.url || b.basvuru_url ? el("p", {}, dis(o.url || b.basvuru_url, b.tur === "ilan" ? "İlanı aç" : "Şirket sayfasını aç")) : null,
    b.mail_kaynak ? el("p", {}, dis(b.mail_kaynak, "Mail adresinin göründüğü sayfa")) : null,
    o.reply_snippet ? el("p", {}, `Yanıt: ${o.reply_snippet}`) : null);
}
// Başvurulmuş yer: yalnız okunur, düzenleme ve gönderme yok
function basvurulmus(o) {
  const sag = formla(o)
    ? [el("h3", {}, "Başvuru"), el("p", {}, `${YOL[o.basvuru_yolu]} kendin başvurdun (${gun(o)}). Buradan mail gitmedi.`)]
    : [el("h3", {}, "Alıcı"), el("p", {}, o.selected_email), el("h3", {}, "Gönderilme"), el("p", {}, gun(o)),
      el("h3", {}, "Konu"), el("p", {}, o.draft_subject), el("h3", {}, "Giden mail"), el("p", { class: "giden" }, o.draft_body),
      el("h3", {}, "Ekteki CV"), el("p", {}, dis("/files/cv/" + encodeURIComponent(o.custom_cv_path), o.custom_cv_path))];
  return el("div", { class: "ic" }, bilgi(o), el("section", {}, ...sag));
}

function ayrinti(o) {
  if (gitti(o)) return basvurulmus(o);
  const b = o.basvuru;
  const kime = el("input", { type: "email", value: o.selected_email || "", placeholder: "Sitede mail yok; bulursan buraya yaz" });
  const konu = el("input", { value: o.draft_subject || "" });
  const metin = el("textarea", { value: o.draft_body || "" });
  const cv = el("select", {}, ...cvler.map((c) => el("option", { value: c, selected: c === o.custom_cv_path }, c.replace(/^.*_CV_/, "").replace(/_/g, " ").replace(".pdf", ""))));
  const bak = dis("", "CV'yi aç");
  const cvBag = () => { bak.href = "/files/cv/" + encodeURIComponent(cv.value); };
  cvBag();
  const sonuc = el("div", { class: "sonuc", role: "status" });
  const onay = el("div");
  const gonder = el("button", { class: "birincil", type: "button" }, "Gönder");
  const taslak = el("button", { type: "button" }, "Gmail'e taslak koy");
  const yaz = el("button", { type: "button", hidden: !yapayZeka }, "Maili yapay zeka yazsın");
  const veri = () => ({ to_email: kime.value.trim(), subject: konu.value.trim(), body: metin.value.trim() });
  const denetle = () => { gonder.disabled = !gonderebilir || !kime.value.includes("@"); };
  denetle();
  const soyle = (r) => { sonuc.textContent = r.message; sonuc.classList.toggle("hata", !r.ok); };
  const vazgec = () => onay.replaceChildren();
  for (const alan of [kime, konu, metin]) alan.addEventListener("input", () => { denetle(); vazgec(); });
  cv.addEventListener("change", async () => {
    vazgec(); cvBag(); gonder.disabled = true;
    const r = await istek(`/api/opportunities/${o.id}`, { custom_cv_path: cv.value }, "PATCH");
    if (r.ok) o.custom_cv_path = cv.value; else { cv.value = o.custom_cv_path; cvBag(); soyle(r); }
    denetle();
  });
  const calistir = async (yol) => {
    const v = veri();
    vazgec(); gonder.disabled = taslak.disabled = true;
    sonuc.className = "sonuc"; sonuc.textContent = "Bekle...";
    const r = await istek(yol, v);
    if (r.opportunity) Object.assign(o, r.opportunity);
    taslak.disabled = false; denetle(); soyle(r);
    if (gitti(o)) tasi(o, r.message); else if (r.ok) baslikYenile(o);
    ozetYaz();
  };
  taslak.addEventListener("click", () => calistir(`/api/opportunities/${o.id}/mailbox-draft`));
  yaz.addEventListener("click", async () => {
    vazgec(); yaz.disabled = true;
    sonuc.className = "sonuc"; sonuc.textContent = "Yazılıyor...";
    const r = await istek(`/api/opportunities/${o.id}/prepare-draft`, { to_email: kime.value.trim() });
    yaz.disabled = false;
    if (!r.ok) return soyle(r);
    Object.assign(o, r.opportunity); konu.value = r.subject; metin.value = r.body;
    soyle({ ok: true, message: "Mail yenilendi. Göndermeden önce oku." }); baslikYenile(o);
  });
  gonder.addEventListener("click", () => {
    onay.replaceChildren(el("div", { class: "onay" },
      el("div", {}, `Alıcı: ${kime.value.trim()}`), el("div", {}, `Ek: ${cv.value}`),
      el("div", { class: "dugme" },
        el("button", { class: "birincil", type: "button", onclick: () => calistir(`/api/opportunities/${o.id}/send`) }, "Evet, şimdi gönder"),
        el("button", { type: "button", onclick: vazgec }, "Vazgeç"))));
  });
  const basvurdum = el("button", { type: "button" }, "Başvurdum");
  basvurdum.addEventListener("click", () => {
    const yol = el("select", {}, el("option", { value: "form" }, "Şirketin formundan"), el("option", { value: "ilan" }, "İlan sitesinden"), el("option", { value: "mail" }, "Mail ile"), el("option", { value: "diger" }, "Diğer"));
    if (b.tur === "ilan") yol.value = "ilan";
    const tarih = el("input", { type: "date", value: bugun(), max: bugun() });
    const kaydet = el("button", { class: "birincil", type: "button" }, "Başvuruldu olarak işaretle");
    kaydet.addEventListener("click", async () => {
      kaydet.disabled = true;
      const r = await istek(`/api/opportunities/${o.id}/applied`, { basvuru_yolu: yol.value, tarih: tarih.value });
      kaydet.disabled = false;
      if (!r.ok) return soyle(r);
      Object.assign(o, r.opportunity); tasi(o, r.message); ozetYaz();
    });
    onay.replaceChildren(el("div", { class: "onay" }, el("label", {}, "Nasıl başvurdun", yol), el("label", {}, "Tarih", tarih),
      el("div", { class: "dugme" }, kaydet, el("button", { type: "button", onclick: vazgec }, "Vazgeç"))));
  });
  return el("div", { class: "ic" },
    bilgi(o),
    el("section", {},
      el("label", {}, "Alıcı", kime), el("label", {}, "Konu", konu), el("label", {}, "Mail", metin),
      el("label", {}, "Eklenecek CV", cv), bak,
      el("div", { class: "dugme" }, gonder, taslak, yaz, basvurdum, b.basvuru_url ? dis(b.basvuru_url, b.tur === "ilan" ? "İlandan başvur" : "Siteden başvur") : null),
      onay, sonuc));
}

function durumYazi(o) {
  if (formla(o) && ["gonderildi", "takip_gerekli"].includes(o.status)) return el("span", { class: "etiket" }, `${YOL[o.basvuru_yolu]} başvuruldu`);
  if (DURUM[o.status]) return el("span", { class: "etiket" }, DURUM[o.status]);
  return el("span", { class: o.selected_email ? "etiket" : "etiket form" }, o.selected_email ? "Mail hazır" : "Siteden başvuru");
}
function baslikYenile(o) {
  const e = document.querySelector(`#k${o.id} .etiketyer`);
  if (e) e.replaceChildren(durumYazi(o));
}
function kart(o) {
  const b = o.basvuru;
  const k = el("article", { id: "k" + o.id });
  const bas = el("button", { class: "bas", type: "button", "aria-expanded": String(acik === o.id) },
    el("span", { class: "puan" }, String(puan(o)), el("small", {}, "/ 100")),
    el("span", {}, el("span", { class: "ad" }, o.company_name), el("br"), el("span", { class: "isi" }, `${b.tur === "ilan" ? "Açık ilan: " : "Doğrudan başvuru: "}${o.title}`)),
    el("span", { class: "sag" }, el("span", { class: "yer" }, `${b.ilce}, ${km(o)}`), el("br"), el("span", { class: "etiketyer" }, durumYazi(o))));
  bas.addEventListener("click", () => {
    const ac = bas.getAttribute("aria-expanded") !== "true";
    bas.setAttribute("aria-expanded", String(ac));
    const ic = k.querySelector(".ic");
    if (ic) ic.hidden = !ac, ic.style.display = ac ? "" : "none"; else k.append(ayrinti(o));
  });
  k.append(bas);
  return k;
}
function bolum() {
  const d = el("details", { id: "basvurulan", open: true }, el("summary", {}, "Başvurduklarım ", el("small", {})));
  d.hidden = true;
  return d;
}
function say() {
  const d = $("basvurulan"), n = d.querySelectorAll("article").length;
  d.hidden = !n;
  d.querySelector("small").textContent = `${n} yer, yalnız okunur`;
}
// Gönderilen kartı, diğer açık kartlardaki yazıları bozmadan üst bölüme taşır
function tasi(o, mesaj) {
  $("k" + o.id).replaceWith(el("p", { class: "tasindi", role: "status" }, `${o.company_name}: ${mesaj} Başvurduklarım bölümüne taşındı.`));
  $("basvurulan").append(kart(o));
  say();
}
function ozetYaz() {
  const m = kayitlar.filter((o) => o.selected_email && !gitti(o)).length, g = kayitlar.filter(gitti).length;
  if (!kayitlar.length) return void ($("ozet").textContent = "Henüz yer eklenmedi.");
  $("ozet").textContent = `${kayitlar.length} yer, kalanlardan ${m} tanesine doğrudan mail atılabilir, ${g} tanesine başvurdun.` + (gonderebilir ? "" : " Mail adresin bağlı değil, gönderim kapalı. Rehberin 3. adımında anlatılıyor.");
}
function ciz() {
  const f = Object.fromEntries(["ara", "yaka", "alan", "tur", "kanal", "durum", "sirala"].map((i) => [i, $(i).value]));
  const ara = f.ara.trim().toLocaleLowerCase("tr");
  let l = kayitlar.filter((o) => {
    const b = o.basvuru;
    return (!ara || `${o.company_name} ${b.ilce} ${o.title}`.toLocaleLowerCase("tr").includes(ara)) && (!f.yaka || b.yaka === f.yaka) && (!f.alan || b.alan === f.alan)
      && (!f.tur || b.tur === f.tur) && (!f.kanal || (f.kanal === "mail") === !!o.selected_email) && (!f.durum || (f.durum === "giden") === gitti(o));
  });
  const kutu = $("liste");
  kutu.replaceChildren();
  const giden = l.filter(gitti).sort((a, b) => (b.sent_at || "").localeCompare(a.sent_at || ""));
  kutu.append(bolum());
  $("basvurulan").append(...giden.map(kart));
  say();
  l = l.filter((o) => !gitti(o));
  if (!l.length && giden.length) return;
  if (!kayitlar.length) {
    return kutu.append(el("div", { class: "bos" }, el("p", {}, "Bu sayfa, radarda bulduğun yerleri CV'si ve mail metni hazır halde sıralar. Doldurmak için:"),
      el("ol", {}, el("li", {}, el("a", { href: "/#alanlar" }, "Alanlarına göre CV'lerini hazırla")), el("li", {}, el("a", { href: "/#radar" }, "İlanları ve şirketleri tara")),
        el("li", {}, "Yukarıdaki \"Radardaki yeni yerleri ekle\" düğmesine bas"))));
  }
  if (!l.length) return kutu.append(el("p", { class: "bos" }, "Bu süzgeçlere uyan yer yok."));
  if (f.sirala === "yakin") {
    l = [...l].sort((a, b) => (a.basvuru.km ?? 999) - (b.basvuru.km ?? 999));
    return kutu.append(...l.map(kart));
  }
  GRUP.forEach(([ad, not], i) => {
    const g = l.filter((o) => grup(o) === i);
    if (g.length) kutu.append(el("h2", {}, ad + " ", el("small", {}, `${not}, ${g.length} yer`)), ...g.map(kart));
  });
}
$("hazirla").addEventListener("click", async (e) => {
  e.target.disabled = true;
  const r = await istek("/api/basvuru/hazirla");
  if (r.ok) return location.reload();
  $("mesaj").textContent = r.message;
  e.target.disabled = false;
});
(async () => {
  try {
    const d = await (await fetch("/api/basvuru")).json();
    kayitlar = d.items; cvler = d.cvs; gonderebilir = d.can_send; yapayZeka = d.ai;
  } catch { $("ozet").textContent = "Liste yüklenemedi. Staj Radarı açık mı?"; return; }
  [...new Set(kayitlar.map((o) => o.basvuru.alan))].sort().forEach((a) => $("alan").append(el("option", { value: a }, a)));
  document.querySelector(".suzgec").addEventListener("input", ciz);
  ozetYaz(); ciz();
  if (!gonderebilir || !kayitlar.length) return;
  // Gmail taslağından gönderilenler uygulamaya haber vermez; açılışta Gönderilenler'e bakılır
  const e = await istek("/api/basvuru/esitle");
  for (const yeni of e.items || []) {
    const o = kayitlar.find((x) => x.id === yeni.id);
    if (!o) continue;
    Object.assign(o, yeni);
    if ($("k" + o.id)) tasi(o, "Gmail'den gönderdiğin mail bulundu.");
  }
  ozetYaz();
  if (!e.ok) $("ozet").textContent += " Gmail'in Gönderilenler'i okunamadı, taslaktan gönderdiklerin eksik olabilir.";
})();
