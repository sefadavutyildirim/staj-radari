const state = {
  profile: {},
  settings: {},
  stats: {},
  cvAudit: {},
  allCities: [],
  selectedCities: [],
  opportunities: [],
  sourceCounts: {},
  applications: [],
  appSynced: false,
  openApps: new Set(),
  applyOpp: null,
  openIlan: new Set(),
  gosterilen: 30,
  selectedFile: null,
};

const STATUS_LABELS = {
  yeni: "Yeni",
  taslak: "Mail hazır",
  gonderildi: "Gönderildi",
  takip_gerekli: "Hatırlatma zamanı",
  takip_gonderildi: "Hatırlatma gitti",
  yanit_geldi: "Yanıt geldi",
  mulakat: "Mülakat",
  teklif: "Kabul",
  red: "Olumsuz",
};

async function api(url, options = {}) {
  const opts = { headers: { "Content-Type": "application/json" }, ...options };
  if (opts.body && typeof opts.body !== "string" && !(opts.body instanceof FormData)) {
    opts.body = JSON.stringify(opts.body);
  }
  if (opts.body instanceof FormData) {
    delete opts.headers["Content-Type"];
  }
  const resp = await fetch(url, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok && data.ok !== false) {
    throw new Error(data.message || "İstek başarısız oldu.");
  }
  return data;
}

// Bu belgedeki bölümlerin her birinin kendi adresi var; menü bağlantısı sayfayı yeniden yüklemeden bölümü açar
const BOLUMLER = ["ozet", "cv", "profil", "ilanlar", "basvurularim"];

function switchTab(kod, adres = document.querySelector(`.nav [data-tab="${kod}"]`).getAttribute("href"), ekle = true) {
  document.querySelectorAll(".nav-btn").forEach((b) => {
    const acik = b.dataset.tab === kod;
    b.classList.toggle("active", acik);
    if (acik) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
    if (acik) document.title = `${b.textContent.trim()} - Staj Radarı`;
  });
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${kod}`));
  if (ekle) {
    if (adres !== location.pathname + location.search) history.pushState(null, "", adres);
    window.scrollTo(0, 0);
  }
  menuKapat();
  if (kod === "ozet") ozetYenile();
  if (kod === "ilanlar") loadOpportunities();
  if (kod === "basvurularim") {
    const durum = new URLSearchParams(location.search).get("durum");
    if (durum) document.getElementById("appStatus").value = durum;
    openApplications();
  }
}

const adrestekiBolum = () => [...document.querySelectorAll(".nav a")].find((a) => a.getAttribute("href") === location.pathname)?.dataset.tab || "ozet";

document.addEventListener("click", (ev) => {
  const a = ev.target.closest("a[data-tab]");
  if (!a || ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey || !BOLUMLER.includes(a.dataset.tab)) return;
  ev.preventDefault();
  switchTab(a.dataset.tab, a.getAttribute("href"));
});
window.addEventListener("popstate", () => switchTab(adrestekiBolum(), "", false));

function esc(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  const s = String(url || "").trim();
  return /^https?:\/\//i.test(s) ? esc(s) : "#";
}

// ----------------- BOOTSTRAP -----------------

async function bootstrap() {
  const data = await api("/api/bootstrap");
  state.profile = data.profile;
  state.settings = data.settings;
  state.stats = data.stats;
  state.cvAudit = data.cv_audit;
  state.allCities = data.all_cities || [];

  initCityPicker();
  renderDashboard();
  fillProfileForm();
  renderCvCenter();
  await loadAlanCvs();
}

// ----------------- ÖZET -----------------

const HEDEF = 50;

function renderDashboard() {
  const s = state.stats || {};
  document.getElementById("stTotal").textContent = s.total || 0;
  document.getElementById("stSent").textContent = s.sent_total || 0;
  document.getElementById("stFollowup").textContent = s.followup_due || 0;
  document.getElementById("stReplies").textContent = s.replies || 0;
  document.getElementById("sprintProgressFill").style.width = `${Math.min(100, Math.round(((s.sent_total || 0) / HEDEF) * 100))}%`;
  document.getElementById("sprintProgressText").textContent = `${s.sent_total || 0} / ${HEDEF} başvuru`;
}

// Kurulumdan görüşmeye kadar ilk eksik iş; sırası Tanıtım sayfasındaki adımlarla aynı
function siradakiIs(d, s) {
  if (!d.cv && d.cv_yuklendi) return ["Adını yazıp kaydet", "CV'n okundu. Adın mailin ve CV'nin üstünde duracağı için onu kendin yazıyorsun.", "Formu aç", "/profil"];
  if (!d.cv) return ["CV'ni yükle", "Program bilgilerini okuyup forma yazar. Hazır CV'n yoksa formu elle doldurabilirsin.", "CV yükle", "/cv"];
  if (!d.alan_cv && !d.genel_cv && !d.liste) return ["CV'lerini çıkar", "Başvuracağın alanları yaz, her biri için ayrı CV hazırlansın.", "Alanlarımı yaz", "/profil#alanlar"];
  if (!s.total) return ["İlanları tara", "İlan siteleri ve teknopark şirketleri taranır, sana uygunluğuna göre sıralanır.", "İlanlara git", "/ilanlar"];
  if (s.followup_due) return [`${s.followup_due} yere hatırlatma yaz`, "Yanıt gelmedi. Kısa bir hatırlatma maili yazmanın zamanı geldi.", "Listeyi aç", "/basvurularim?durum=takip_gerekli"];
  if (d.bekleyen) return [`${d.bekleyen} yer başvurunu bekliyor`, "Mailleri ve CV'leri hazır. Oku, düzelt, gönder.", "Başvur sayfasını aç", "/basvuru"];
  if (!d.liste) return ["Başvuru listeni hazırla", "Bulduğun yerlere uygun CV seçilir, mail metni yazılır.", "İlanlara git", "/ilanlar"];
  return ["Yeni ilan ara", "Listendeki her yere başvurdun. Yeni ilanlar için yeniden tara.", "İlanlara git", "/ilanlar"];
}

function ozetSatiri(o, ek) {
  return `<div class="ozet-satir"><div><strong>${esc(o.company_name)}</strong><span class="small muted">${esc(ek)}</span></div>`;
}

async function ozetYenile() {
  const [d, veri, basvurular] = await Promise.all([durumAl(), api("/api/bootstrap"), api("/api/applications")]);
  if (!d) return;
  state.stats = veri.stats;
  state.applications = basvurular.items || [];
  renderDashboard();
  document.getElementById("stBekleyen").textContent = d.bekleyen;
  const s = state.stats;
  document.getElementById("ozetSatiri").textContent = !s.total ? "Henüz yer bulunmadı. Aşağıdaki işten başla." : `${s.total} yer bulundu, ${s.sent_total} tanesine başvurdun, ${s.replies} yanıt geldi.`;
  const [baslik, metin, dugme, adres] = siradakiIs(d, s);
  document.getElementById("siradakiBaslik").textContent = baslik;
  document.getElementById("siradakiMetin").textContent = metin;
  const a = document.getElementById("siradakiDugme");
  a.textContent = dugme;
  a.href = adres;

  const yanit = state.applications.filter((o) => YANITLI.includes(o.status));
  const takip = state.applications.filter((o) => o.status === "takip_gerekli");
  const cok = (l, durum) => (l.length > 5 ? `<a class="small" href="/basvurularim?durum=${durum}" data-tab="basvurularim">Hepsini gör (${l.length})</a>` : "");
  document.getElementById("ozetYanit").innerHTML = yanit.length
    ? yanit.slice(0, 5).map((o) => `${ozetSatiri(o, o.title)}<span class="badge ${o.status === "red" ? "" : "mx-ok"}">${STATUS_LABELS[o.status]}</span></div>`).join("") + cok(yanit, "yanit")
    : `<p class="small muted">${d.mail ? "Henüz yanıt yok." : "Henüz yanıt yok. Mail adresini bağlarsan gelen yanıtlar buraya kendiliğinden düşer."}</p>`;
  document.getElementById("ozetTakip").innerHTML = takip.length
    ? takip.slice(0, 5).map((o) => `${ozetSatiri(o, appliedDate(o))}${hatirlatilir(o) ? `<a class="btn btn-sm btn-outline" href="/basvuru?hatirlat=${o.id}">Hatırlat</a>` : ""}</div>`).join("") + cok(takip, "takip_gerekli")
    : `<p class="small muted">Şu an hatırlatma yazılacak yer yok.</p>`;
}

// ----------------- CV YÜKLE -----------------

const dropzone = document.getElementById("cvDropzone");
const fileInput = document.getElementById("cvFileInput");

function setChosenFile(file) {
  state.selectedFile = file || null;
  document.getElementById("dropzoneTitle").textContent = file
    ? `Seçilen dosya: ${file.name}`
    : "CV dosyanı buraya sürükle ya da seçmek için tıkla";
}

fileInput.addEventListener("change", () => {
  if (fileInput.files.length) setChosenFile(fileInput.files[0]);
});

dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("dragover");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  if (e.dataTransfer.files.length) setChosenFile(e.dataTransfer.files[0]);
});

document.getElementById("btnUploadCv").addEventListener("click", async (ev) => {
  const file = state.selectedFile || (fileInput.files.length ? fileInput.files[0] : null);
  if (!file) return showToast("Önce bir CV dosyası (PDF, DOCX veya TXT) seç.", "error");

  const btn = ev.currentTarget;
  const prog = document.getElementById("uploadProgressText");
  btn.disabled = true;
  prog.textContent = "CV okunuyor, bilgiler çıkarılıyor ve öneriler hazırlanıyor...";

  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await api("/api/cv/upload", { method: "POST", body: fd });
    state.profile = res.profile;
    state.cvAudit = res.cv_audit;
    fillProfileForm();
    renderCvCenter();
    durumAl();
    showToast(res.message || "CV yüklendi, bilgilerin forma yazıldı.", "success");
    switchTab("profil");
    if (!res.profile.ad_onayli) document.querySelector('#profileForm [name="full_name"]').focus();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    prog.textContent = "";
  }
});

// ----------------- BİLGİLERİM VE CV'LERİM -----------------

function addRepeatRow(containerId, values = {}, fields = []) {
  const wrap = document.getElementById(containerId);
  const row = document.createElement("div");
  row.className = "repeat-row";
  row.innerHTML =
    fields
      .map(
        (f) =>
          `<input type="text" data-key="${f.key}" placeholder="${esc(f.placeholder)}" value="${esc(values[f.key] || "")}">`
      )
      .join("") + `<button type="button" class="btn btn-sm btn-danger-outline">Sil</button>`;
  row.querySelector("button").addEventListener("click", () => row.remove());
  wrap.appendChild(row);
}

const PROJECT_FIELDS = [
  { key: "name", placeholder: "Proje adı" },
  { key: "tech", placeholder: "Araçlar (Python, SQL, PHP vb.)" },
  { key: "desc", placeholder: "Ne yaptı, ölçülebilir sonuç nedir?" },
];
const EXP_FIELDS = [
  { key: "role", placeholder: "Görev / Rol" },
  { key: "org", placeholder: "Kurum / Kulüp" },
  { key: "desc", placeholder: "Katkı ve dönem (Örn: 2025-2026)" },
];

function initCityPicker() {
  const sel = document.getElementById("cityPickerSelect");
  if (!sel || !state.allCities.length) return;
  sel.innerHTML = state.allCities.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
}

function renderSelectedCities() {
  const wrap = document.getElementById("selectedCitiesPills");
  const badge = document.getElementById("cityCountBadge");
  const list = state.selectedCities || [];
  badge.textContent = `${list.length} / 5 seçili`;
  if (!list.length) {
    wrap.innerHTML = `<span class="small muted">Henüz il seçilmedi (en fazla 5 il seçebilirsin).</span>`;
    return;
  }
  wrap.innerHTML = list
    .map(
      (city) =>
        `<span class="city-chip">${esc(city)} <button type="button" data-city="${esc(city)}" onclick="removeSelectedCity(this.dataset.city)" title="Kaldır">×</button></span>`
    )
    .join("");
}

window.removeSelectedCity = function (city) {
  state.selectedCities = state.selectedCities.filter((c) => c !== city);
  renderSelectedCities();
};

document.getElementById("btnAddCity").addEventListener("click", () => {
  const sel = document.getElementById("cityPickerSelect");
  const chosen = sel.value;
  if (!chosen) return;
  if (state.selectedCities.includes(chosen)) {
    return showToast(`${chosen} zaten seçili.`, "info");
  }
  if (state.selectedCities.length >= 5) {
    return showToast("En fazla 5 il seçebilirsin. Yeni eklemek için birini kaldır.", "error");
  }
  state.selectedCities.push(chosen);
  renderSelectedCities();
});

document.getElementById("btnApplyAiInstructions").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  const statusEl = document.getElementById("aiInstructionsStatus");
  const replyBox = document.getElementById("aiCustomReplyBox");
  const instructions = document.getElementById("aiInstructionsInput").value.trim();

  btn.disabled = true;
  statusEl.textContent = "Kaydediliyor ve yapay zekaya uygulanıyor...";
  try {
    const res = await api("/api/ai/apply-instructions", {
      method: "POST",
      body: { ai_instructions: instructions },
    });
    if (res.profile) state.profile = res.profile;
    if (res.cv_audit) state.cvAudit = res.cv_audit;
    renderCvCenter();
    await loadOpportunities();
    statusEl.textContent = "";
    showToast(res.message, "success");
    if (res.ai_reply) {
      replyBox.textContent = `Yapay Zeka Değerlendirmesi:\n${res.ai_reply}`;
      replyBox.classList.remove("hidden");
    } else {
      replyBox.classList.add("hidden");
    }
  } catch (err) {
    statusEl.textContent = "";
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

function fillProfileForm() {
  const form = document.getElementById("profileForm");
  const p = state.profile || {};
  const simpleFields = [
    "full_name", "email", "phone", "linkedin", "github", "portfolio",
    "university", "department", "grade", "gpa", "internship_type", "term",
    "work_days", "start_date", "end_date", "district_details", "summary",
  ];
  simpleFields.forEach((f) => {
    const el = form.elements[f];
    if (el) el.value = p[f] ?? "";
  });
  form.elements["school_insurance"].checked = Boolean(p.school_insurance);

  document.getElementById("aiInstructionsInput").value = p.ai_instructions || "";
  state.selectedCities = Array.isArray(p.target_cities) ? [...p.target_cities].slice(0, 5) : [];
  renderSelectedCities();

  ["target_roles", "skills", "languages", "certificates"].forEach((lf) => {
    const el = form.elements[lf];
    if (el) el.value = Array.isArray(p[lf]) ? p[lf].join(", ") : (p[lf] || "");
  });

  const setChecks = (groupId, list) => {
    const set = new Set(list || []);
    document.querySelectorAll(`#${groupId} input[type="checkbox"]`).forEach((cb) => {
      cb.checked = set.size ? set.has(cb.value) : true;
    });
  };
  setChecks("workModesGroup", p.work_modes);
  setChecks("companyPrioritiesGroup", p.company_priorities);

  document.getElementById("projectsList").innerHTML = "";
  (p.projects || []).forEach((pr) => addRepeatRow("projectsList", pr, PROJECT_FIELDS));
  if (!(p.projects || []).length) addRepeatRow("projectsList", {}, PROJECT_FIELDS);

  document.getElementById("expList").innerHTML = "";
  (p.experience || []).forEach((ex) => addRepeatRow("expList", ex, EXP_FIELDS));
}

function collectRepeatRows(containerId) {
  const out = [];
  document.querySelectorAll(`#${containerId} .repeat-row`).forEach((row) => {
    const obj = {};
    let hasAny = false;
    row.querySelectorAll("input").forEach((inp) => {
      const val = inp.value.trim();
      obj[inp.dataset.key] = val;
      if (val) hasAny = true;
    });
    if (hasAny) out.push(obj);
  });
  return out;
}

async function saveProfileFromForm(ev) {
  if (ev) ev.preventDefault();
  const form = document.getElementById("profileForm");
  const fd = new FormData(form);
  const payload = Object.fromEntries(fd.entries());
  payload.school_insurance = form.elements["school_insurance"].checked;
  payload.target_cities = [...state.selectedCities].slice(0, 5);
  payload.ai_instructions = document.getElementById("aiInstructionsInput").value.trim();
  payload.work_modes = [...document.querySelectorAll("#workModesGroup input:checked")].map((c) => c.value);
  payload.company_priorities = [...document.querySelectorAll("#companyPrioritiesGroup input:checked")].map((c) => c.value);
  payload.projects = collectRepeatRows("projectsList");
  payload.experience = collectRepeatRows("expList");

  const res = await api("/api/profile", { method: "POST", body: payload });
  state.profile = res.profile;
  state.cvAudit = res.cv_audit;
  kirli.delete("profil");
  durumAl();
  renderCvCenter();
  showToast("Bilgilerin kaydedildi, ilanlar yeniden puanlandı.", "success");
}

document.getElementById("profileForm").addEventListener("submit", saveProfileFromForm);
document.getElementById("profileForm").addEventListener("input", () => kirli.add("profil"));
document.getElementById("btnSaveProfileTop").addEventListener("click", saveProfileFromForm);
document.getElementById("btnAddProject").addEventListener("click", () => addRepeatRow("projectsList", {}, PROJECT_FIELDS));
document.getElementById("btnAddExp").addEventListener("click", () => addRepeatRow("expList", {}, EXP_FIELDS));

function renderCvCenter() {
  const p = state.profile || {};
  const audit = state.cvAudit || {};

  const infoEl = document.getElementById("uploadedCvInfo");
  if (p.has_existing_cv) {
    infoEl.classList.remove("hidden");
    infoEl.innerHTML = `<strong>Yüklü CV:</strong> ${esc(p.existing_cv_filename)} (${audit.word_count || 0} kelime) · <a href="/profil" data-tab="profil">Bilgilerini gör</a>`;
  } else {
    infoEl.classList.add("hidden");
  }

  const modeBadge = document.getElementById("cvEngineModeBadge");
  if (audit.ai_powered) {
    modeBadge.textContent = "Yapay zeka yazdı";
    modeBadge.className = "badge mx-ok";
  } else if (audit.ai_configured) {
    modeBadge.textContent = "Yapay zeka bağlı, yenileyebilirsin";
    modeBadge.className = "badge source";
  } else {
    modeBadge.textContent = "Hazır kurallarla";
    modeBadge.className = "badge";
  }

  const masterBox = document.getElementById("masterCvBox");
  if (p.master_cv_pdf) {
    masterBox.innerHTML = `
      <button type="button" class="btn btn-secondary btn-sm" id="btnCvOnizle" aria-controls="cvOnizleme" aria-expanded="false">CV'yi önizle</button>
      <a class="btn btn-outline btn-sm" href="/files/cv/${encodeURIComponent(p.master_cv_pdf)}?download=1">PDF indir</a>
      ${p.master_cv_docx ? `<a class="btn btn-outline btn-sm" href="/files/cv/${encodeURIComponent(p.master_cv_docx)}?download=1">Word indir</a>` : ""}
    `;
    document.getElementById("btnCvOnizle").addEventListener("click", () => cvOnizle(document.getElementById("cvOnizleme").hidden));
    cvOnizle(!document.getElementById("cvOnizleme").hidden); // açıksa yeni CV'yi göstersin
  } else {
    masterBox.innerHTML = `<span class="small muted">Genel CV henüz çıkarılmadı.</span>`;
    document.getElementById("cvOnizleme").hidden = true;
  }

  document.getElementById("cvScoreBadge").textContent = audit.has_cv ? `${audit.score} / 100` : "CV bekleniyor";

  const strengthsEl = document.getElementById("cvStrengths");
  strengthsEl.innerHTML = (audit.strengths || [])
    .map((s) => `<div class="strength-item">✓ ${esc(s)}</div>`)
    .join("");

  const sugEl = document.getElementById("cvSuggestions");
  const sugs = audit.suggestions || [];
  if (!sugs.length) {
    sugEl.innerHTML = `<div class="empty-note">Önemli bir eksik bulunmadı.</div>`;
  } else {
    sugEl.innerHTML = sugs
      .map(
        (item) => `
        <label class="suggestion-item ${esc(item.severity || "orta")} ${item.source === "ai" ? "ai-sug" : ""}">
          <input type="checkbox" class="cv-sug-check" value="${esc(item.id)}" ${item.auto_applicable ? "checked" : ""}>
          <div>
            <strong>[${esc(item.category)}] ${esc(item.title)}</strong>
            <p>${esc(item.detail)}</p>
          </div>
        </label>
      `
      )
      .join("");
  }
}

document.getElementById("btnApplySuggestions").addEventListener("click", async () => {
  // Önce formdaki güncel düzenlemeleri kaydet, sonra onaylı önerileri uygula
  await saveProfileFromForm();
  const approved = [...document.querySelectorAll(".cv-sug-check:checked")].map((c) => c.value);
  const res = await api("/api/cv/apply-suggestions", { method: "POST", body: { approved_ids: approved } });
  if (!res.ok) return showToast(res.message, "error");
  state.profile = res.profile;
  state.cvAudit = res.cv_audit;
  fillProfileForm();
  document.getElementById("cvOnizleme").hidden = false;
  renderCvCenter();
  showToast(res.message, "success");
});

document.getElementById("btnRefreshAiSug").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  btn.textContent = "Yapay zeka inceliyor...";
  try {
    const res = await api("/api/cv/refresh-ai-suggestions", { method: "POST" });
    if (res.ok) {
      state.profile = res.profile;
      state.cvAudit = res.cv_audit;
      renderCvCenter();
      showToast(res.message, "success");
    } else {
      showToast(res.message, "error");
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Yapay zeka önerileri yenilesin";
  }
});

// Genel CV'nin PDF'ini sayfanın içinde gösterir
function cvOnizle(ac) {
  const kutu = document.getElementById("cvOnizleme");
  const dugme = document.getElementById("btnCvOnizle");
  kutu.hidden = !ac;
  dugme.textContent = ac ? "Önizlemeyi kapat" : "CV'yi önizle";
  dugme.setAttribute("aria-expanded", String(ac));
  if (!ac) return kutu.replaceChildren();
  // Dosya adı hep aynı; saat eklenmezse tarayıcı eski CV'yi gösterebilir
  const adres = `/files/cv/${encodeURIComponent(state.profile.master_cv_pdf)}?t=${Date.now()}`;
  kutu.innerHTML = `
    <div class="row-between wrap">
      <span class="small muted">${navigator.pdfViewerEnabled === false ? "Tarayıcın PDF'i sayfa içinde gösteremiyor, yeni sekmede aç." : "İndirince eline geçecek dosyanın aynısı."}</span>
      <a class="small" href="${adres}" target="_blank" rel="noopener">Yeni sekmede aç</a>
    </div>
    ${navigator.pdfViewerEnabled === false ? "" : `<iframe src="${adres}#navpanes=0&view=FitH" title="Genel CV önizlemesi"></iframe>`}`;
}

document.getElementById("btnGenMasterCv").addEventListener("click", async () => {
  await saveProfileFromForm();
  const res = await api("/api/cv/generate-master", { method: "POST" });
  if (!res.ok) return showToast(res.message, "error");
  state.profile = res.profile;
  document.getElementById("cvOnizleme").hidden = false;
  renderCvCenter();
  showToast(res.message, "success");
});

// ----------------- ALANA GÖRE AYRI CV'LER -----------------

function renderAlanCvs(items) {
  document.getElementById("alanCvList").innerHTML = items
    .map(
      (k, i) => `
      <div class="repeat-row alan-cv" data-i="${i}">
        <div class="alan-cv-bas row-between wrap">
          <h3>${esc(k.alan)}</h3>
          <div class="row-gap wrap">
            <a class="btn btn-sm btn-secondary" href="/files/cv/${esc(k.pdf)}" target="_blank" rel="noopener">PDF'i aç</a>
            <a class="btn btn-sm btn-outline" href="/files/cv/${esc(k.docx)}?download=1">Word indir</a>
          </div>
        </div>
        <label>CV'nin üstündeki unvan<input type="text" class="alan-baslik" value="${esc(k.baslik)}"></label>
        <label>Özet<textarea class="alan-ozet" rows="4">${esc(k.ozet)}</textarea></label>
        <div><button type="button" class="btn btn-sm btn-outline alan-kaydet">Kaydet ve CV'yi yenile</button></div>
      </div>`
    )
    .join("");
  document.querySelectorAll(".alan-cv").forEach((satir) => {
    satir.querySelector(".alan-kaydet").addEventListener("click", async (ev) => {
      ev.currentTarget.disabled = true;
      const res = await api("/api/cv/alanlar", {
        method: "PATCH",
        body: {
          alan: items[Number(satir.dataset.i)].alan,
          baslik: satir.querySelector(".alan-baslik").value,
          ozet: satir.querySelector(".alan-ozet").value,
        },
      });
      satir.querySelector(".alan-kaydet").disabled = false;
      showToast(res.message, res.ok ? "success" : "error");
    });
  });
}

async function loadAlanCvs() {
  const res = await api("/api/cv/alanlar");
  const items = res.items || [];
  document.getElementById("alanInput").value = (items.length ? items.map((k) => k.alan) : res.oneri || []).join(", ");
  renderAlanCvs(items);
}

document.getElementById("btnAlanCv").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  const durum = document.getElementById("alanCvStatus");
  const alanlar = document.getElementById("alanInput").value.split(",").map((a) => a.trim()).filter(Boolean);
  if (document.querySelector(".alan-cv") && !confirm("CV'ler yeniden yazılacak, özetlerde yaptığın düzeltmeler silinecek. Devam edilsin mi?")) return;
  btn.disabled = true;
  durum.textContent = "Hazırlanıyor, yapay zeka bağlıysa bir dakikayı bulabilir...";
  try {
    if (document.querySelector('#profileForm [name="full_name"]').value.trim()) await saveProfileFromForm();
    const res = await api("/api/cv/alanlar", { method: "POST", body: { alanlar } });
    durum.textContent = res.message;
    if (res.ok) renderAlanCvs(res.items);
  } catch (err) {
    durum.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

// ----------------- İLANLAR -----------------

const SOURCE_LABELS = {
  linkedin: "LinkedIn",
  teknopark: "Teknopark",
  youthall: "Youthall",
  techcareer: "Techcareer",
  "eleman.net": "Eleman.net",
  yenibiris: "Yenibiriş",
  "remotive/global": "Global / Uzaktan",
  indeed: "Indeed",
  glassdoor: "Glassdoor",
  google: "Google Jobs",
  manuel: "Elle eklenen",
};

const ILAN_ADIM = 30;

async function loadOpportunities() {
  const q = encodeURIComponent(document.getElementById("radarSearch").value.trim());
  const st = encodeURIComponent(document.getElementById("ilanDurum").value);
  const src = encodeURIComponent(document.getElementById("ilanKaynak").value);
  const res = await api(`/api/opportunities?status=${st}&source=${src}&search=${q}`);
  state.opportunities = res.items || [];
  state.stats = res.stats || state.stats;
  renderKaynaklar(res.source_counts || {}, ["basvurulmamis", "tumu"].includes(document.getElementById("ilanDurum").value));
  renderOpportunities();
}

// Yalnız kaydı olan kaynaklar seçilebilir
function renderKaynaklar(sayilar, sayiGoster) {
  const sec = document.getElementById("ilanKaynak");
  const secili = sec.value;
  const adlar = { ...SOURCE_LABELS, global: "Indeed ve uzaktan" };
  const satirlar = Object.entries(sayilar).filter(([k, n]) => n || k === secili).sort((a, b) => b[1] - a[1]);
  sec.innerHTML = `<option value="tumu">Bütün kaynaklar</option>` + satirlar.map(([k, n]) => `<option value="${esc(k)}">${esc(adlar[k] || k)}${sayiGoster ? ` (${n})` : ""}</option>`).join("");
  sec.value = secili;
  if (sec.selectedIndex < 0) sec.value = "tumu";
}

function renderOpportunities() {
  const list = document.getElementById("opportunitiesList");
  const items = state.opportunities;
  const eksik = items.filter((o) => !o.selected_email && !isApplied(o)).length;
  document.getElementById("ilanSayisi").textContent = items.length ? `${items.length} yer, en uygunu üstte${eksik ? `. ${eksik} yerin mail adresi yok` : ""}.` : "";
  document.getElementById("btnBatchEmails").classList.toggle("hidden", !eksik);
  const kalan = items.length - state.gosterilen;
  const daha = document.getElementById("btnDahaFazla");
  daha.classList.toggle("hidden", kalan <= 0);
  daha.textContent = `${Math.min(ILAN_ADIM, kalan)} yer daha göster (${kalan} kaldı)`;
  list.innerHTML = items.length
    ? items.slice(0, state.gosterilen).map(ilanKarti).join("")
    : `<div class="card empty-note">Burada kayıt yok. Yukarıdan ilanları tara ya da süzgeci değiştir.</div>`;
}

function ilanKarti(o) {
  const acik = state.openIlan.has(o.id);
  const kaynak = SOURCE_LABELS[o.source] || o.source || "";
  const dugme = isApplied(o)
    ? `<a class="etiket" href="/basvurularim" data-tab="basvurularim">${STATUS_LABELS[o.status] || esc(o.status)}</a>`
    : o.status === "red"
    ? `<button class="btn btn-sm btn-outline" onclick="changeOppStatus(${o.id}, 'yeni')">Geri al</button>`
    : `<button class="btn btn-sm btn-primary" onclick="basvur(${o.id}, this)" aria-label="${esc(o.company_name)}: başvur">Başvur</button>`;
  return `
  <article class="basvuru-kart ilan" id="ilan-${o.id}">
    <div class="bas">
      <span class="puan">${Math.round((o.score || 0) * 20)}<small>/ 100</small></span>
      <button class="ilan-ad" aria-expanded="${acik}" aria-controls="ilan-ic-${o.id}" onclick="ilanAc(${o.id}, this)"><span class="ad">${esc(o.company_name)}</span><span class="isi">${esc(o.title)}</span></button>
      <span class="sag"><span class="yer">${esc(o.location)}</span><span class="isi">${esc(kaynak)}</span></span>
      ${dugme}
    </div>
    <div class="ilan-ic" id="ilan-ic-${o.id}" ${acik ? "" : "hidden"}>${acik ? ilanAyrinti(o) : ""}</div>
  </article>`;
}

function ilanAyrinti(o) {
  const dis = (url, ad) => (/^https?:\/\//i.test(url || "") ? `<a href="${safeUrl(url)}" target="_blank" rel="noopener">${ad}</a>` : "");
  const dogrudan = o.source === "teknopark" || (!o.url && o.website);
  const baglantilar = [dogrudan ? "" : dis(o.url, "İlanı aç"), dis(o.website, "Şirket sitesi")].filter(Boolean).join(" · ");
  const baska = (o.found_emails || []).length - 1;
  const neden = (o.score_reasons || []).map(esc).join(", ");
  return `
    <dl class="app-facts">
      ${neden ? `<dt>Neden bu puan</dt><dd>${neden}</dd>` : ""}
      <dt>Mail</dt><dd>${o.selected_email ? esc(o.selected_email) + (baska > 0 ? ` ve ${baska} adres daha` : "") : "Henüz bulunmadı"}</dd>
      ${dogrudan ? `<dt>İlan</dt><dd>Açık ilan yok, şirkete doğrudan yazarsın</dd>` : ""}
      ${baglantilar ? `<dt>Bağlantı</dt><dd>${baglantilar}</dd>` : ""}
      ${o.custom_cv_path ? `<dt>CV</dt><dd><a href="/files/cv/${encodeURIComponent(o.custom_cv_path)}?download=1">Hazır CV'yi indir</a></dd>` : ""}
    </dl>
    ${isApplied(o) ? "" : `<div class="opp-actions">
      ${o.status === "red" ? `<button class="btn btn-sm btn-danger-outline" onclick="removeOpp(${o.id})">Tamamen sil</button>` : `
      ${o.selected_email ? "" : `<button class="btn btn-sm btn-outline" onclick="findEmailForOpp(${o.id}, this)">Mail adresini bul</button>`}
      <button class="btn btn-sm btn-outline" onclick="tailorCvForOpp(${o.id}, this)">Bu ilana özel CV</button>
      <button class="btn btn-sm btn-outline" onclick="openInterviewPrep(${o.id}, this)">Mülakat hazırlığı</button>
      <button class="btn btn-sm btn-outline" onclick="openApplyModal(${o.id})">Zaten başvurdum</button>
      <button class="btn btn-sm btn-outline" onclick="changeOppStatus(${o.id}, 'red')">İlgilenmiyorum</button>`}
    </div>`}`;
}

window.ilanAc = function (id, btn) {
  const ic = document.getElementById(`ilan-ic-${id}`);
  const acik = ic.hidden;
  state.openIlan[acik ? "add" : "delete"](id);
  if (acik) ic.innerHTML = ilanAyrinti(state.opportunities.find((o) => o.id === id));
  ic.hidden = !acik;
  btn.setAttribute("aria-expanded", acik);
};

document.getElementById("taraForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const btn = document.getElementById("btnRunScan");
  const statusEl = document.getElementById("scanStatusText");
  const sources = [...document.querySelectorAll("#scanSources input:checked")].map((c) => c.value);
  if (!sources.length) return showToast("En az bir tarama kaynağı seç.", "error");

  btn.disabled = true;
  statusEl.textContent = "Taranıyor, 10-20 saniye sürebilir...";
  try {
    const res = await api("/api/opportunities/scan", {
      method: "POST",
      body: {
        sources,
        keyword: document.getElementById("scanKeyword").value.trim(),
        city: document.getElementById("scanCity").value.trim(),
      },
    });
    statusEl.textContent = res.message;
    showToast(res.message, "success");
    await loadOpportunities();
  } catch (err) {
    statusEl.textContent = "";
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("ekleForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const btn = document.getElementById("btnAddManual");
  btn.disabled = true;
  try {
    const res = await api("/api/opportunities/manual", {
      method: "POST",
      body: {
        company_name: document.getElementById("manCompany").value.trim(),
        title: document.getElementById("manTitle").value.trim(),
        url: document.getElementById("manUrl").value.trim(),
        selected_email: document.getElementById("manEmail").value.trim(),
        auto_find_email: document.getElementById("manAutoEmail").checked,
      },
    });
    if (!res.ok) return showToast(res.message || "Eklenemedi", "error");
    ["manCompany", "manTitle", "manUrl", "manEmail"].forEach((id) => (document.getElementById(id).value = ""));
    showToast(`${res.opportunity.company_name} eklendi.`, "success");
    await loadOpportunities();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btnBatchEmails").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  showToast("E-postası eksik şirketlerin web siteleri taranıyor...");
  try {
    const res = await api("/api/opportunities/batch-find-emails", { method: "POST", body: { max_count: 8 } });
    showToast(res.message, "success");
    await loadOpportunities();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
  }
});

function ilanSuz() {
  state.gosterilen = ILAN_ADIM;
  loadOpportunities();
}

["ilanDurum", "ilanKaynak"].forEach((id) => document.getElementById(id).addEventListener("change", ilanSuz));

document.getElementById("radarSearch").addEventListener("input", () => {
  clearTimeout(window._searchT);
  window._searchT = setTimeout(ilanSuz, 260);
});

document.getElementById("btnDahaFazla").addEventListener("click", () => {
  state.gosterilen += ILAN_ADIM;
  renderOpportunities();
});

window.findEmailForOpp = async function (id, btn) {
  btn.disabled = true;
  btn.textContent = "Aranıyor...";
  try {
    const res = await api(`/api/opportunities/${id}/find-email`, { method: "POST", body: {} });
    showToast(res.result.note || "E-posta taraması tamamlandı.", res.result.selected_email ? "success" : "info");
    await loadOpportunities();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Mail adresini bul";
  }
};

window.tailorCvForOpp = async function (id, btn) {
  btn.disabled = true;
  btn.textContent = "Üretiliyor...";
  try {
    const res = await api(`/api/opportunities/${id}/tailor-cv`, { method: "POST" });
    showToast(res.message, res.ok ? "success" : "error");
    await loadOpportunities();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Bu ilana özel CV";
  }
};

window.changeOppStatus = async function (id, status) {
  await api(`/api/opportunities/${id}`, { method: "PATCH", body: { status } });
  showToast(status === "red" ? "Listeden kaldırıldı. \"İlgilenmediklerim\" süzgecinde durur." : "Listeye geri alındı.", "success");
  await loadOpportunities();
};

window.removeOpp = async function (id) {
  if (!confirm("Bu kayıt tamamen silinsin mi? Geri alınamaz.")) return;
  await api(`/api/opportunities/${id}`, { method: "DELETE" });
  await loadOpportunities();
};

// Mail yalnız Başvur sayfasından gider; buradaki düğme yeri oraya ekleyip kartını açar
window.basvur = async function (id, btn) {
  btn.disabled = true;
  try {
    const res = await api("/api/basvuru/hazirla", { method: "POST", body: { id } });
    if (res.ok) location.href = `/basvuru#k${id}`;
    else showToast(res.message, "error");
  } finally {
    btn.disabled = false;
  }
};

window.openInterviewPrep = async function (oppId, btn) {
  btn.disabled = true;
  btn.textContent = "Hazırlanıyor...";
  try {
    const res = await api(`/api/opportunities/${oppId}/interview-prep`, { method: "POST" });
    const prep = res.prep;
    document.getElementById("ivModalTitle").textContent = `${prep.company}: mülakat hazırlığı`;
    document.getElementById("ivModalSubtitle").textContent = `${prep.title} (${prep.ai_powered ? "Yapay Zeka Destekli" : "STAR / XYZ Çerçevesi"})`;
    const qHtml = (prep.questions || [])
      .map(
        (item, i) => `
        <div class="suggestion-item orta">
          <div>
            <strong>${i + 1}. ${esc(item.q)}</strong>
            <p>${esc(item.tip)}</p>
          </div>
        </div>`
      )
      .join("");
    const askHtml = (prep.ask_them || []).map((a) => `<li>${esc(a)}</li>`).join("");
    document.getElementById("ivModalBody").innerHTML = `
      <div><strong>Olası 6 Mülakat Sorusu ve Cevap Stratejisi</strong></div>
      <div class="suggestion-list">${qHtml}</div>
      <div class="info-box small"><strong>Görüşme Sonunda Şirkete Sorabileceğin 3 Akıllı Soru:</strong><ul>${askHtml}</ul></div>
    `;
    document.getElementById("interviewModal").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Mülakat hazırlığı";
  }
};

window.closeInterviewModal = function () {
  document.getElementById("interviewModal").classList.add("hidden");
};

// ----------------- BAŞVURULARIM -----------------

const YOL_LABELS = { mail: "Mail", form: "Form", ilan: "İlan sitesi", diger: "Diğer" };
const WAITING = ["gonderildi", "takip_gerekli", "takip_gonderildi"];
const YANITLI = ["yanit_geldi", "mulakat", "teklif", "red"];
const hatirlatilir = (o) => o.basvuru_yolu === "mail" && o.draft_body && ["gonderildi", "takip_gerekli"].includes(o.status);

function isApplied(o) {
  return !["yeni", "taslak", "red"].includes(o.status) || (o.status === "red" && !!o.sent_at);
}

function localToday() {
  const t = new Date();
  return new Date(t - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function appliedDate(o) {
  if (!o.sent_at) return "Tarih kayıtlı değil";
  const [day, time] = o.sent_at.split("T");
  const days = Math.round((new Date(`${localToday()}T00:00`) - new Date(`${day}T00:00`)) / 86400000);
  const when = days <= 0 ? "bugün" : days === 1 ? "dün" : `${days} gün önce`;
  const date = new Date(`${day}T00:00`).toLocaleDateString("tr-TR", { day: "numeric", month: "long" });
  return `${date}${time && time !== "00:00:00" ? ` ${time.slice(0, 5)}` : ""}, ${when}`;
}

async function loadApplications() {
  const res = await api("/api/applications");
  state.applications = res.items || [];
  document.getElementById("btnAppSync").classList.toggle("hidden", !res.can_sync);
  if (!res.can_sync) {
    document.getElementById("appSyncText").textContent =
      "Mail ayarın yok, bu yüzden kendi mail programından gönderdiklerin kendiliğinden eklenmez. Elle işaretleyebilir ya da \"Bağlantılar ve ayarlar\" sayfasından mailini bağlayabilirsin.";
  }
  keepNotes(renderApplications);
  return res;
}

async function openApplications() {
  const res = await loadApplications();
  if (res.can_sync && !state.appSynced) await syncApplications();
}

async function syncApplications() {
  const btn = document.getElementById("btnAppSync");
  const text = document.getElementById("appSyncText");
  btn.disabled = true;
  text.textContent = "Gönderilenlere ve gelenlere bakılıyor...";
  try {
    const res = await api("/api/applications/sync", { method: "POST", body: {} });
    state.appSynced = res.ok;
    text.textContent = res.message;
    if (res.changed) await loadApplications();
  } catch (err) {
    text.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
}

function renderApplications() {
  const all = state.applications;
  const count = (list) => all.filter((o) => list.includes(o.status)).length;
  document.getElementById("appStats").innerHTML = [
    ["Toplam başvuru", all.length, ""],
    ["Yanıt bekleyen", count(WAITING), ""],
    ["Hatırlatma zamanı", count(["takip_gerekli"]), "warn"],
    ["Yanıt gelen", count(YANITLI), "success"],
    ["Mülakat ve kabul", count(["mulakat", "teklif"]), "success"],
    ["Olumsuz", count(["red"]), ""],
  ]
    .map(([label, n, cls]) => `<div class="stat-card ${cls}"><span class="stat-label">${label}</span><strong>${n}</strong></div>`)
    .join("");

  const st = document.getElementById("appStatus").value;
  const yol = document.getElementById("appYol").value;
  const q = document.getElementById("appSearch").value.trim().toLocaleLowerCase("tr");
  const items = all.filter(
    (o) =>
      (!st || (st === "bekleyen" ? WAITING.includes(o.status) : st === "yanit" ? YANITLI.includes(o.status) : o.status === st)) &&
      (!yol || o.basvuru_yolu === yol) &&
      (!q || `${o.company_name} ${o.title}`.toLocaleLowerCase("tr").includes(q))
  );
  const list = document.getElementById("applicationsList");
  if (!items.length) {
    list.innerHTML = `<div class="card empty-note">${
      all.length ? "Bu süzgece uyan başvuru yok." : "Henüz başvuru yok. Başvur sayfasından gönderdiklerin ve Başvurdum dediklerin burada toplanır."
    }</div>`;
    return;
  }
  list.innerHTML = items.map(applicationCard).join("");
}

function applicationCard(o) {
  const statuses = Object.entries(STATUS_LABELS).filter(([k]) => !["yeni", "taslak"].includes(k));
  const options = statuses.map(([k, lbl]) => `<option value="${k}" ${o.status === k ? "selected" : ""}>${lbl}</option>`).join("");
  const cls = o.status === "takip_gerekli" ? "followup-due" : ["yanit_geldi", "mulakat", "teklif"].includes(o.status) ? "replied" : "";
  const byMail = o.basvuru_yolu === "mail" && o.draft_body;
  return `
  <article class="opp-card ${cls}" id="app-${o.id}">
    <div class="opp-top">
      <div>
        <div class="opp-title">${esc(o.company_name)}</div>
        <div class="muted small">${esc(o.title)}</div>
        <div class="small">${esc(appliedDate(o))} · ${YOL_LABELS[o.basvuru_yolu] || "Yolu belirtilmemiş"}</div>
      </div>
      <select class="status-select" aria-label="${esc(o.company_name)} durumu" onchange="changeAppStatus(${o.id}, this.value)">${options}</select>
    </div>
    ${sonYanit(o)}
    <details class="app-details" ${state.openApps.has(o.id) ? "open" : ""} ontoggle="state.openApps[this.open ? 'add' : 'delete'](${o.id})">
      <summary>Ayrıntı ve not</summary>
      ${(o.yanitlar || []).length ? `<h3>Gelen cevaplar</h3>${[...o.yanitlar].reverse().map(yanitMetni).join("")}
        <p class="small muted">Cevabın ne dediğini program sabit kurallarla anlar, bazen yanılabilir. Yanlışsa durumu sağ üstten değiştir.</p>
        <h3>Senin başvurun</h3>` : ""}
      ${byMail
        ? `<dl class="app-facts">
            <dt>Alıcı</dt><dd>${esc(o.selected_email)}</dd>
            <dt>Konu</dt><dd>${esc(o.draft_subject)}</dd>
            ${o.custom_cv_path ? `<dt>CV</dt><dd><a href="/files/cv/${encodeURIComponent(o.custom_cv_path)}" target="_blank" rel="noopener">${esc(o.custom_cv_path)}</a></dd>` : ""}
            ${o.followup_sent_at ? `<dt>Hatırlatma</dt><dd>${esc(o.followup_sent_at.replace("T", " ").slice(0, 16))}</dd>` : ""}
          </dl><div class="app-mail">${esc(o.draft_body)}</div>`
        : `<p class="small muted">Bu başvuruda buradan mail gitmedi.</p>`}
      ${/^https?:/i.test(o.url || "") ? `<p class="small"><a href="${safeUrl(o.url)}" target="_blank" rel="noopener">İlanı ya da şirket sayfasını aç</a></p>` : ""}
      <label>Not<textarea rows="2" id="note-${o.id}" placeholder="Örn: Ayşe Hanım aradı, salı görüşme">${esc(o.notes)}</textarea></label>
      <div class="opp-actions mt-8">
        <button class="btn btn-sm btn-outline" onclick="saveAppNote(${o.id})">Notu kaydet</button>
        <button class="btn btn-sm btn-outline" onclick="openInterviewPrep(${o.id}, this)">Mülakat hazırlığı</button>
        ${hatirlatilir(o) ? `<a class="btn btn-sm btn-outline" href="/basvuru?hatirlat=${o.id}">Hatırlatma maili hazırla</a>` : ""}
        ${o.geri_alinabilir ? `<button class="btn btn-sm btn-danger-outline" onclick="undoApplied(${o.id})">Geri al</button>` : ""}
      </div>
    </details>
  </article>`;
}

const YANIT_RENK = { red: "olumsuz", ulasmadi: "olumsuz", mulakat: "iyi", teklif: "iyi", olumlu: "iyi", istek: "soru" };
const kisaGun = (z) => new Date(z).toLocaleDateString("tr-TR", { day: "numeric", month: "long" });

// Kartta en son gerçek cevap durur; otomatik "aldık" maili ancak başka cevap yoksa görünür
function sonYanit(o) {
  const l = o.yanitlar || [];
  const y = [...l].reverse().find((x) => x.sonuc !== "otomatik") || l[l.length - 1];
  if (!y) return o.reply_snippet ? `<p class="yanit"><span>${esc(o.reply_snippet)}</span></p>` : "";
  return `<p class="yanit ${YANIT_RENK[y.sonuc] || ""}"><strong>${esc(y.etiket)}</strong><span>${esc(y.cumle || y.konu)}</span><small>${kisaGun(y.zaman)}</small></p>`;
}

function yanitMetni(y) {
  return `<div class="app-mail"><strong>${esc(y.etiket)}</strong> <span class="muted">${esc(y.kim)}, ${kisaGun(y.zaman)}</span>\n${esc(y.konu)}${y.metin ? `\n\n${esc(y.metin)}` : ""}</div>`;
}

window.changeAppStatus = async function (id, status) {
  const res = await api(`/api/opportunities/${id}`, { method: "PATCH", body: { status } });
  showToast(res.ok ? `Durum güncellendi: ${STATUS_LABELS[status]}` : res.message, res.ok ? "success" : "error");
  const o = state.applications.find((x) => x.id === id);
  if (res.ok && o) o.status = status;
  keepNotes(renderApplications);
};

// Kaydedilmemiş not, liste yeniden çizilince kaybolmasın
function keepNotes(fn) {
  const typed = [...document.querySelectorAll('[id^="note-"]')].map((t) => [t.id, t.value]);
  fn();
  typed.forEach(([id, v]) => {
    const t = document.getElementById(id);
    if (t) t.value = v;
  });
}

window.saveAppNote = async function (id) {
  const notes = document.getElementById(`note-${id}`).value.trim();
  const res = await api(`/api/opportunities/${id}`, { method: "PATCH", body: { notes } });
  const o = state.applications.find((x) => x.id === id);
  if (res.ok && o) o.notes = notes;
  showToast(res.ok ? "Not kaydedildi." : res.message, res.ok ? "success" : "error");
};

window.undoApplied = async function (id) {
  const res = await api(`/api/opportunities/${id}/applied/undo`, { method: "POST", body: {} });
  showToast(res.message, res.ok ? "success" : "error");
  await loadApplications();
  await loadOpportunities();
};

window.openApplyModal = function (id = null) {
  const opp = id ? state.opportunities.find((x) => x.id === id) : null;
  state.applyOpp = opp;
  document.getElementById("applyForm").reset();
  document.getElementById("applyTitle").textContent = opp ? `${opp.company_name}: başvurdum` : "Başka yerden başvurdum";
  document.getElementById("applyNewFields").classList.toggle("hidden", !!opp);
  document.getElementById("applyCompany").required = !opp;
  const date = document.getElementById("applyDate");
  date.max = date.value = localToday();
  document.getElementById("applyModal").classList.remove("hidden");
  document.getElementById(opp ? "applyYol" : "applyCompany").focus();
};

window.closeApplyModal = function () {
  document.getElementById("applyModal").classList.add("hidden");
};

document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape") return;
  closeApplyModal();
  closeInterviewModal();
});

document.getElementById("applyForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const val = (id) => document.getElementById(id).value.trim();
  const body = { basvuru_yolu: val("applyYol"), tarih: val("applyDate") };
  const opp = state.applyOpp;
  if (!opp) Object.assign(body, { company_name: val("applyCompany"), title: val("applyRole"), url: val("applyUrl") });
  const res = await api(opp ? `/api/opportunities/${opp.id}/applied` : "/api/applications/manual", { method: "POST", body });
  showToast(res.message, res.ok ? "success" : "error");
  if (!res.ok) return;
  closeApplyModal();
  await loadApplications();
  await loadOpportunities();
});

document.getElementById("btnAppManual").addEventListener("click", () => openApplyModal());
document.getElementById("btnAppSync").addEventListener("click", syncApplications);
["appStatus", "appYol", "appSearch"].forEach((id) => document.getElementById(id).addEventListener("input", () => keepNotes(renderApplications)));

document.getElementById("btnCheckReplies").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  try {
    const res = await api("/api/applications/sync", { method: "POST", body: {} });
    showToast(res.message, res.ok ? "success" : "error");
    await ozetYenile();
  } finally {
    btn.disabled = false;
  }
});

bootstrap().then(() => {
  switchTab(adrestekiBolum(), "", false);
  if (location.hash === "#alanlar") document.getElementById("alanlar").scrollIntoView();
});
