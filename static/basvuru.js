"use strict";
const $ = (id) => document.getElementById(id);
const DURUM = { yeni: "", taslak: "Taslak kaydedildi", gonderildi: "Gönderildi", takip_gerekli: "Gönderildi, yanıt yok", takip_gonderildi: "Hatırlatma gitti", yanit_geldi: "Yanıt geldi", mulakat: "Mülakat", teklif: "Kabul", red: "Olumsuz" };
const YOL = { form: "Formla", ilan: "İlan sitesinden", diger: "Başka yoldan" };
const GRUP = [["Çok uygun", "75 ve üzeri"], ["Uygun", "60 ile 74 arası"], ["Denenebilir", "60 altı"]];
const PUAN = [["Alan ve görev", 40], ["Bildiğin araçlar", 25], ["Staj şartları", 25], ["Dil ve diğer", 10]];
let kayitlar = [], cvler = [], gonderebilir = false, yapayZeka = false, genelCv = "";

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
const hatirlatilir = (o) => o.basvuru_yolu === "mail" && o.draft_body && ["gonderildi", "takip_gerekli"].includes(o.status);
const gitti = (o) => !["yeni", "taslak"].includes(o.status) && (o.status !== "red" || !!o.sent_at);
const km = (o) => (o.basvuru.km == null ? "Uzaklık bilinmiyor" : `yaklaşık ${String(o.basvuru.km).replace(".", ",")} km`);
// Yalnız web adresi bağlantı olur; ilandan gelen başka türden adres tıklanamaz
const webAdresi = (href) => { try { return ["http:", "https:"].includes(new URL(href, location.href).protocol); } catch { return false; } };
const dis = (href, metin) => webAdresi(href) ? el("a", { href, target: "_blank", rel: "noopener noreferrer" }, metin) : null;

async function istek(yol, veri, yontem = "POST") {
  try {
    const r = await fetch(yol, { method: yontem, headers: { "Content-Type": "application/json" }, body: yontem === "GET" ? undefined : JSON.stringify(veri || {}) });
    return await r.json();
  } catch {
    return { ok: false, message: "Uygulamaya ulaşılamadı. Staj Radarı kapalı olabilir. Gönder'e bastıysan önce mail kutunda Gönderilenler'e bak." };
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
    o.reply_snippet ? el("p", {}, `Gelen cevap: ${o.reply_snippet}`) : null);
}
// Başvurulmuş yer: yalnız okunur, düzenleme ve gönderme yok
function basvurulmus(o) {
  const sag = formla(o)
    ? [el("h3", {}, "Başvuru"), el("p", {}, `${YOL[o.basvuru_yolu]} kendin başvurdun (${gun(o)}). Buradan mail gitmedi.`)]
    : [el("h3", {}, "Alıcı"), el("p", {}, o.selected_email), el("h3", {}, "Gönderilme"), el("p", {}, gun(o)),
      el("h3", {}, "Konu"), el("p", {}, o.draft_subject), el("h3", {}, "Giden mail"), el("p", { class: "giden" }, o.draft_body),
      o.custom_cv_path ? el("h3", {}, "Ekteki CV") : null, o.custom_cv_path ? el("p", {}, dis("/files/cv/" + encodeURIComponent(o.custom_cv_path), o.custom_cv_path)) : null,
      hatirlatilir(o) ? el("div", { class: "dugme" }, el("a", { class: "btn btn-outline", href: `/basvuru?hatirlat=${o.id}` }, "Hatırlatma maili yaz")) : null].filter(Boolean);
  return el("div", { class: "ic" }, bilgi(o), el("section", {}, ...sag));
}

const cvAdi = (c) => (c === genelCv ? "Genel CV" : /_CV\.pdf$/.test(c) ? "Bu ilana özel CV" : `${c.replace(/^.*_CV_(Staj_)?/, "").replace(/_/g, " ").replace(".pdf", "")} CV'si`);

async function kopyala(metin, ad) {
  try {
    await navigator.clipboard.writeText(metin);
    showToast(`${ad} kopyalandı.`, "success");
  } catch {
    showToast("Kopyalanamadı. Metni seçip kendin kopyala.", "error");
  }
}

// Mail gönderilen tek yer. hatirlatma: daha önce mail atılmış yere ikinci, kısa mail (metin kayda yazılmaz, ilk mail korunur)
function yazma(o, hatirlatma = null) {
  const b = o.basvuru || {}, ek = hatirlatma ? { is_followup: true } : {};
  const kime = el("input", { type: "email", value: o.selected_email || "", placeholder: "Sitede mail yok; bulursan buraya yaz" });
  const konu = el("input", { value: hatirlatma ? hatirlatma.subject : o.draft_subject || "" });
  const metin = el("textarea", { value: hatirlatma ? hatirlatma.body : o.draft_body || "" });
  const dil = el("select", {}, el("option", { value: "tr" }, "Türkçe"), el("option", { value: "en" }, "İngilizce"));
  if (/^(hi|hello|dear)\b/i.test(metin.value.trim())) dil.value = "en";
  const secenek = [...new Set([o.custom_cv_path, ...cvler].filter(Boolean))];
  const cv = el("select", { disabled: !!hatirlatma }, ...secenek.map((c) => el("option", { value: c, selected: c === (o.custom_cv_path || genelCv) }, cvAdi(c))));
  if (!secenek.length) cv.append(el("option", { value: "" }, "Genel CV gönderirken hazırlanır"));
  const bak = dis("", "CV'yi aç");
  const cvBag = () => { bak.href = "/files/cv/" + encodeURIComponent(cv.value); bak.hidden = !cv.value; };
  cvBag();
  const sonuc = el("div", { class: "sonuc", role: "status" });
  const onay = el("div");
  const gonder = el("button", { class: "btn btn-primary", type: "button" }, "Gönder");
  const taslak = el("button", { class: "btn btn-outline", type: "button", hidden: !!hatirlatma || !gonderebilir }, "Mail kutuma taslak koy");
  const yaz = el("button", { class: "btn btn-outline", type: "button", hidden: !yapayZeka }, "Maili yapay zeka yazsın");
  const gmail = dis("https://mail.google.com/", "Gmail'de aç"), outlook = dis("https://outlook.live.com/", "Outlook'ta aç");
  const veri = () => ({ ...ek, to_email: kime.value.trim(), subject: konu.value.trim(), body: metin.value.trim(), cv: cv.value });
  const denetle = () => {
    gonder.disabled = !gonderebilir || !kime.value.includes("@") || !konu.value.trim() || !metin.value.trim();
    const [a, k, m] = [kime, konu, metin].map((e) => encodeURIComponent(e.value.trim()));
    gmail.href = `https://mail.google.com/mail/?view=cm&fs=1&to=${a}&su=${k}&body=${m}`;
    outlook.href = `https://outlook.live.com/mail/0/deeplink/compose?to=${a}&subject=${k}&body=${m}`;
  };
  denetle();
  const soyle = (r) => { sonuc.textContent = r.message; sonuc.className = `sonuc ${r.ok ? "" : "hata"}`; };
  const vazgec = () => onay.replaceChildren();
  for (const alan of [kime, konu, metin]) alan.addEventListener("input", () => { denetle(); vazgec(); kirli.add(o.id); });
  // Yazdığın yer, kutudan çıkınca kaydedilir; başka sayfaya geçince kaybolmaz
  if (!hatirlatma) for (const alan of [kime, konu, metin]) alan.addEventListener("change", async () => {
    const v = veri();
    const r = await istek(`/api/opportunities/${o.id}`, { selected_email: v.to_email, draft_subject: v.subject, draft_body: v.body, ...(o.status === "yeni" ? { status: "taslak" } : {}) }, "PATCH");
    if (!r.ok) return soyle(r);
    if (gitti(o)) return;
    Object.assign(o, r.opportunity); kirli.delete(o.id); baslikYenile(o); ozetYaz();
  });
  cv.addEventListener("change", async () => {
    vazgec(); cvBag(); gonder.disabled = true;
    const r = await istek(`/api/opportunities/${o.id}`, { custom_cv_path: cv.value }, "PATCH");
    if (r.ok) o.custom_cv_path = cv.value; else { cv.value = o.custom_cv_path; cvBag(); soyle(r); }
    denetle();
  });
  const calistir = async (yol, veriler) => {
    vazgec(); gonder.disabled = taslak.disabled = true;
    sonuc.className = "sonuc"; sonuc.textContent = "Bekle...";
    const r = await istek(yol, veriler);
    if (r.opportunity) Object.assign(o, r.opportunity);
    taslak.disabled = false; denetle(); soyle(r);
    if (r.ok) kirli.delete(o.id);
    durumAl();
    if (hatirlatma) {
      if (r.ok) hatirlatmaBitti(o, r.message);
      return;
    }
    if (gitti(o)) tasi(o, r.message); else if (r.ok) baslikYenile(o);
    ozetYaz();
  };
  taslak.addEventListener("click", () => calistir(`/api/opportunities/${o.id}/mailbox-draft`, veri()));

  // Yeniden yazdırmak kutudaki metni değiştirir; önceki metne dönülebilir
  const yenidenYaz = async () => {
    const onceki = [konu.value, metin.value];
    vazgec(); yaz.disabled = dil.disabled = true;
    sonuc.className = "sonuc"; sonuc.textContent = "Yazılıyor...";
    const r = await istek(`/api/opportunities/${o.id}/prepare-draft`, { ...ek, to_email: kime.value.trim(), lang: dil.value });
    yaz.disabled = dil.disabled = false;
    if (!r.ok) return soyle(r);
    Object.assign(o, r.opportunity); konu.value = r.subject; metin.value = r.body;
    denetle(); baslikYenile(o);
    soyle({ ok: true, message: "Mail yenilendi. Göndermeden önce oku. " });
    sonuc.append(el("button", { class: "btn btn-sm btn-outline", type: "button", onclick: () => {
      [konu.value, metin.value] = onceki;
      denetle(); metin.dispatchEvent(new Event("change")); sonuc.textContent = "Önceki metin geri geldi.";
    } }, "Önceki metne dön"));
  };
  yaz.addEventListener("click", yenidenYaz);
  dil.addEventListener("change", yenidenYaz);

  gonder.addEventListener("click", () => {
    const evet = el("button", { class: "btn btn-primary", type: "button" }, "Evet, şimdi gönder");
    evet.addEventListener("click", () => calistir(`/api/opportunities/${o.id}/send`, { ...veri(), onay: true }), { once: true });
    onay.replaceChildren(el("div", { class: "onay", role: "group", "aria-label": "Gönderme onayı" },
      el("strong", {}, hatirlatma ? "Hatırlatma maili gönderilsin mi?" : "Bu mail gönderilsin mi?"),
      el("div", {}, `Alıcı: ${kime.value.trim()}`), el("div", {}, `Konu: ${konu.value.trim()}`), el("div", {}, `Ek: ${cv.value ? cvAdi(cv.value) : "Genel CV"}`),
      el("div", { class: "dugme" }, evet, el("button", { class: "btn btn-outline", type: "button", onclick: () => { vazgec(); gonder.focus(); } }, "Vazgeç"))));
    evet.focus();
  });

  const basvurdum = el("button", { class: "btn btn-outline", type: "button", hidden: !!hatirlatma }, "Başvurdum");
  basvurdum.addEventListener("click", () => {
    const yol = el("select", {}, el("option", { value: "form" }, "Şirketin formundan"), el("option", { value: "ilan" }, "İlan sitesinden"), el("option", { value: "mail" }, "Mail ile"), el("option", { value: "diger" }, "Diğer"));
    if (b.tur === "ilan") yol.value = "ilan";
    const tarih = el("input", { type: "date", value: bugun(), max: bugun() });
    const kaydet = el("button", { class: "btn btn-primary", type: "button" }, "Başvuruldu olarak işaretle");
    kaydet.addEventListener("click", async () => {
      kaydet.disabled = true;
      const r = await istek(`/api/opportunities/${o.id}/applied`, { basvuru_yolu: yol.value, tarih: tarih.value });
      kaydet.disabled = false;
      if (!r.ok) return soyle(r);
      kirli.delete(o.id); Object.assign(o, r.opportunity); tasi(o, r.message); ozetYaz();
    });
    onay.replaceChildren(el("div", { class: "onay" }, el("strong", {}, "Kendin başvurduysan işaretle"), el("label", {}, "Nasıl başvurdun", yol), el("label", {}, "Tarih", tarih),
      el("div", { class: "dugme" }, kaydet, el("button", { class: "btn btn-outline", type: "button", onclick: vazgec }, "Vazgeç"))));
  });

  // Şirketin sitesinde bulunan öteki adresler; tıklanan alıcı kutusuna yazılır
  const adresler = (o.found_emails || []).filter((e) => e.email);
  const haplar = adresler.length > 1 ? el("div", { class: "pill-row", role: "group", "aria-label": "Bulunan adresler" }, ...adresler.map((e) => el("button", {
    type: "button", class: `email-pill ${e.is_guess ? "guess" : ""}`,
    onclick: () => { kime.value = e.email; denetle(); vazgec(); kime.dispatchEvent(new Event("change")); },
  }, e.is_guess ? `${e.email} (tahmini)` : e.email))) : null;

  // CV ekli dosya da LinkedIn mesajı da aynı uçtan gelir; kutudaki metin gönderildiği için yeniden yazılmaz
  const hazirla = async () => {
    const r = await istek(`/api/opportunities/${o.id}/prepare-draft`, { ...veri(), lang: dil.value });
    if (!r.ok) return void soyle(r);
    Object.assign(o, r.opportunity); baslikYenile(o);
    return r;
  };
  const dosya = el("button", { class: "btn btn-sm btn-outline", type: "button", onclick: async () => {
    const r = await hazirla();
    if (r) el("a", { href: `/files/drafts/${encodeURIComponent(r.eml_filename)}`, download: "" }).click();
  } }, "CV ekli mail dosyasını indir");
  const linkedin = el("button", { class: "btn btn-sm btn-outline", type: "button", hidden: !!hatirlatma, onclick: async () => {
    const r = await hazirla();
    if (r) kopyala(r.linkedin_note, "LinkedIn mesajı");
  } }, "Kısa LinkedIn mesajını kopyala");
  gmail.className = outlook.className = "btn btn-sm btn-outline";
  const baska = el("details", { class: "baska-yol", open: !gonderebilir },
    el("summary", {}, "Kendi mail programımdan göndereceğim"),
    el("p", { class: "small muted mt-8" }, "Gmail ve Outlook'ta açınca metin hazır gelir, CV'yi sen eklersin. İndirdiğin dosyada CV de ektedir, çift tıkla ve gönder.", hatirlatma ? "" : " Gönderince \"Başvurdum\"a bas."),
    el("div", { class: "dugme" }, gmail, outlook, dosya,
      el("button", { class: "btn btn-sm btn-outline", type: "button", onclick: () => kopyala(`Alıcı: ${kime.value.trim()}\nKonu: ${konu.value.trim()}\n\n${metin.value.trim()}`, "Mail metni") }, "Metni kopyala"), linkedin));

  return el("section", {},
    el("label", {}, "Alıcı", kime), haplar,
    el("div", { class: "iki" }, el("label", {}, "Konu", konu), el("label", {}, "Mailin dili", dil)),
    el("label", {}, "Mail", metin), el("label", {}, "Eklenecek CV", cv), bak,
    gonderebilir ? null : el("p", { class: "risk mt-12" }, "Mail adresin bağlı olmadığı için Gönder kapalı. ", el("a", { href: "/baglantilar#adim-mail" }, "Mail adresini bağla"), " ya da aşağıdaki yollardan birini kullan."),
    el("div", { class: "dugme" }, gonder, taslak, yaz, basvurdum, hatirlatma ? null : siteden(b)),
    onay, sonuc, baska);
}
function siteden(b) {
  const a = b.basvuru_url ? dis(b.basvuru_url, b.tur === "ilan" ? "İlandan başvur" : "Siteden başvur") : null;
  if (a) a.className = "btn btn-outline";
  return a;
}
const ayrinti = (o) => (gitti(o) ? basvurulmus(o) : el("div", { class: "ic" }, bilgi(o), yazma(o)));

// ?hatirlat=ID: Başvurularım, Özet ya da karttan gelinir
async function hatirlatmaAc(id) {
  const yer = $("hatirlatma"), r = await istek("/api/applications", undefined, "GET");
  const o = (r.items || []).find((x) => x.id === id);
  if (!o || !hatirlatilir(o)) return yer.append(el("p", { class: "tasindi" }, "Bu yere hatırlatma yazılamıyor. Hatırlatma, mailini buradan gönderdiğin ve yanıt gelmeyen başvurular içindir."));
  const d = await istek(`/api/opportunities/${id}/prepare-draft`, { is_followup: true });
  if (!d.ok) return yer.append(el("p", { class: "sonuc hata" }, d.message));
  yer.append(el("article", { class: "basvuru-kart hatirlatma" },
    el("div", { class: "ic" },
      el("section", {}, el("h2", {}, `${o.company_name}: hatırlatma maili`), el("p", {}, `İlk mailin ${gun(o)} gitti, yanıt gelmedi.`),
        el("h3", {}, "Alıcı"), el("p", {}, o.selected_email), el("h3", {}, "Konu"), el("p", {}, o.draft_subject), el("h3", {}, "İlk mailin"), el("p", { class: "giden" }, o.draft_body)),
      yazma(o, d))));
}
function hatirlatmaBitti(o, mesaj) {
  $("hatirlatma").replaceChildren(el("p", { class: "tasindi", role: "status" }, `${o.company_name}: ${mesaj}`));
  history.replaceState(null, "", "/basvuru");
  const k = kayitlar.find((x) => x.id === o.id);
  if (k) { Object.assign(k, o); $("k" + k.id)?.replaceWith(kart(k)); }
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
  const k = el("article", { id: "k" + o.id, class: "basvuru-kart" });
  const bas = el("button", { class: "bas", type: "button", "aria-expanded": "false" },
    el("span", { class: "puan" }, String(puan(o)), el("small", {}, "/ 100")),
    el("span", {}, el("span", { class: "ad" }, o.company_name), el("br"), el("span", { class: "isi" }, `${b.tur === "ilan" ? "Açık ilan: " : "Doğrudan başvuru: "}${o.title}`)),
    el("span", { class: "sag" }, el("span", { class: "yer" }, b.km == null ? b.ilce : `${b.ilce}, ${km(o)}`), el("br"), el("span", { class: "etiketyer" }, durumYazi(o))));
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
  if (!kayitlar.length) return void ($("ozet").textContent = "Mail yalnız bu sayfadan gider ve gitmeden önce sorulur. Henüz yer eklenmedi.");
  $("ozet").textContent = `${kayitlar.length} yer, kalanlardan ${m} tanesine doğrudan mail atılabilir, ${g} tanesine başvurdun.` + (gonderebilir ? "" : " Mail adresin bağlı değil.");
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
    return kutu.append(el("div", { class: "bos" }, el("p", {}, "Bu sayfa, İlanlar'da bulduğun yerleri CV'si ve mail metni hazır halde sıralar. Doldurmak için:"),
      el("ol", {}, el("li", {}, el("a", { href: "/profil#alanlar" }, "Alanlarına göre CV'lerini hazırla")), el("li", {}, el("a", { href: "/ilanlar" }, "İlanları ve şirketleri tara")),
        el("li", {}, "Tek bir yer için ilanın üstündeki \"Başvur\" düğmesine, hepsi için yukarıdaki \"İlanlardaki yeni yerleri ekle\" düğmesine bas"))));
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
    kayitlar = d.items; cvler = d.cvs; genelCv = d.genel_cv; gonderebilir = d.can_send; yapayZeka = d.ai;
  } catch { $("ozet").textContent = "Liste yüklenemedi. Staj Radarı açık mı?"; return; }
  [...new Set(kayitlar.map((o) => o.basvuru.alan))].sort().forEach((a) => $("alan").append(el("option", { value: a }, a)));
  document.querySelector(".suzgec").addEventListener("input", ciz);
  ozetYaz(); ciz();
  const hatirlat = Number(new URLSearchParams(location.search).get("hatirlat"));
  if (hatirlat) await hatirlatmaAc(hatirlat);
  const hedef = /^#k\d+$/.test(location.hash) && $(location.hash.slice(1));
  if (hedef) {
    const bas = hedef.querySelector(".bas");
    bas.click(); hedef.scrollIntoView(); bas.focus({ preventScroll: true });
  }
  if (!gonderebilir || !kayitlar.length) return;
  // Gmail taslağından gönderilenler uygulamaya haber vermez; açılışta Gönderilenler'e bakılır
  const e = await istek("/api/basvuru/esitle");
  for (const yeni of e.items || []) {
    const o = kayitlar.find((x) => x.id === yeni.id);
    if (!o) continue;
    Object.assign(o, yeni);
    if ($("k" + o.id)) tasi(o, "Mail kutundan gönderdiğin mail bulundu.");
  }
  ozetYaz();
  if (!e.ok) $("ozet").textContent += " Mail kutunun Gönderilenler'i okunamadı, taslaktan gönderdiklerin eksik olabilir.";
})();
