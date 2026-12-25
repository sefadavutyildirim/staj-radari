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
  activeStatusFilter: "basvurulmamis",
  activeSourceFilter: "tumu",
  modalOpp: null,
  modalIsFollowup: false,
  modalEmlFilename: "",
  selectedFile: null,
};

const STATUS_LABELS = {
  yeni: "Yeni",
  taslak: "Taslak Hazır",
  gonderildi: "Gönderildi",
  takip_gerekli: "Takip Gerekli (3+ gün)",
  takip_gonderildi: "Takip Gönderildi",
  yanit_geldi: "Yanıt Geldi",
  mulakat: "Mülakat",
  teklif: "Teklif Alındı",
  red: "Olumsuz",
};

function showToast(msg, type = "info") {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = `toast ${type}`;
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), Math.max(4500, String(msg).length * 60));
}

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

function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  if (tabName === "radar") loadOpportunities();
  if (tabName === "applications") openApplications();
}

document.querySelectorAll(".nav-btn[data-tab]").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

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
  fillSettingsForm();
  await loadAlanCvs();
  await loadOpportunities();
}

function renderDashboard() {
  const s = state.stats || {};
  const p = state.profile || {};
  const cfg = state.settings || {};

  document.getElementById("stTotal").textContent = s.total || 0;
  document.getElementById("stWithEmail").textContent = s.with_email || 0;
  document.getElementById("stDrafts").textContent = s.drafts || 0;
  document.getElementById("stSent").textContent = s.sent_total || 0;
  document.getElementById("stFollowup").textContent = s.followup_due || 0;
  document.getElementById("stReplies").textContent = s.replies || 0;

  const target = 50;
  const pct = Math.min(100, Math.round(((s.sent_total || 0) / target) * 100));
  document.getElementById("sprintProgressFill").style.width = `${pct}%`;
  document.getElementById("sprintProgressText").textContent = `${s.sent_total || 0} / ${target} başvuru hedefi (%${pct})`;

  document.getElementById("sidebarProfileBadge").textContent = p.completed
    ? `${p.full_name} (${p.department || p.grade})`
    : "CV yüklemesi bekleniyor";

  const aiOn = cfg.ai_provider && cfg.ai_provider !== "none" && (cfg.ai_provider === "ollama" || cfg.has_ai_api_key);
  document.getElementById("sidebarAiBadge").textContent = aiOn
    ? `Yapay Zeka: ${cfg.ai_provider.toUpperCase()} Aktif`
    : "Motor: Dahili (Ücretsiz)";
  document.getElementById("sidebarLimitInfo").textContent = `Bugün gönderilen: ${s.sent_today || 0} / ${cfg.daily_email_limit || 25}`;
}

// ----------------- 1. CV YÜKLEME & HIZLI AI -----------------

const dropzone = document.getElementById("cvDropzone");
const fileInput = document.getElementById("cvFileInput");

function setChosenFile(file) {
  state.selectedFile = file || null;
  document.getElementById("dropzoneTitle").textContent = file
    ? `Seçilen dosya: ${file.name}`
    : "CV dosyanı buraya sürükle bırak veya seçmek için tıkla";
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
    renderDashboard();
    showToast(res.message || "CV yüklendi ve tüm bilgiler 2. sekmeye aktarıldı.", "success");
    // Otomatik olarak 2. sekmeye geç!
    switchTab("profile");
    if (!res.profile.ad_onayli) document.querySelector('#profileForm [name="full_name"]').focus();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    prog.textContent = "";
  }
});

async function loadModelsIntoSelect(selectId, hintId, provider, apiKey, currentModel = "") {
  const sel = document.getElementById(selectId);
  const hint = document.getElementById(hintId);
  if (!sel) return;
  if (!provider || provider === "none") {
    sel.innerHTML = `<option value="">Dahili ücretsiz motor (model gerekmez)</option>`;
    if (hint) hint.textContent = "";
    return;
  }
  sel.innerHTML = `<option value="">Modeller yükleniyor...</option>`;
  try {
    const res = await api("/api/ai/models", {
      method: "POST",
      body: {
        ai_provider: provider,
        ai_api_key: apiKey || "",
        ollama_url: (document.querySelector('#settingsForm [name="ollama_url"]')?.value || "http://127.0.0.1:11434").trim(),
      },
    });
    const models = res.models || [];
    if (!models.length) {
      sel.innerHTML = `<option value="">Uygun model bulunamadı</option>`;
      if (hint) hint.textContent = "";
      return;
    }
    sel.innerHTML = models
      .map((m) => `<option value="${esc(m.id)}">${esc(m.label || m.id)}</option>`)
      .join("");
    if (currentModel && models.some((m) => m.id === currentModel)) {
      sel.value = currentModel;
    } else {
      const rec = models.find((m) => m.recommended) || models[0];
      if (rec) sel.value = rec.id;
    }
    if (hint) {
      hint.textContent = res.live ? "(Hesabından canlı doğrulandı)" : "(Bu iş için önerilen modeller)";
    }
  } catch (err) {
    sel.innerHTML = `<option value="">Model listesi alınamadı</option>`;
    if (hint) hint.textContent = "";
  }
}

document.getElementById("quickAiProvider").addEventListener("change", () => {
  loadModelsIntoSelect(
    "quickAiModelSelect",
    "quickModelHint",
    document.getElementById("quickAiProvider").value,
    document.getElementById("quickAiKey").value.trim()
  );
});
document.getElementById("quickAiKey").addEventListener("change", () => {
  const prov = document.getElementById("quickAiProvider").value;
  if (prov && prov !== "none") {
    loadModelsIntoSelect("quickAiModelSelect", "quickModelHint", prov, document.getElementById("quickAiKey").value.trim());
  }
});
document.getElementById("btnQuickFetchModels").addEventListener("click", () => {
  loadModelsIntoSelect(
    "quickAiModelSelect",
    "quickModelHint",
    document.getElementById("quickAiProvider").value,
    document.getElementById("quickAiKey").value.trim()
  );
});

document.getElementById("btnQuickSaveAi").addEventListener("click", async () => {
  const payload = {
    ai_provider: document.getElementById("quickAiProvider").value,
    ai_api_key: document.getElementById("quickAiKey").value.trim(),
    ai_model: document.getElementById("quickAiModelSelect").value.trim(),
  };
  const res = await api("/api/settings", { method: "POST", body: payload });
  state.settings = res.settings;
  document.getElementById("quickAiKey").value = "";
  fillSettingsForm();
  renderDashboard();
  showToast("Yapay zeka ve model ayarı kaydedildi.", "success");
});

// ----------------- 2. PROFİL & AI ÖNERİLERİ -----------------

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
  renderDashboard();
  renderCvCenter();
  showToast("Profil kaydedildi ve ilanlar yeniden puanlandı.", "success");
}

document.getElementById("profileForm").addEventListener("submit", saveProfileFromForm);
document.getElementById("btnSaveProfileTop").addEventListener("click", saveProfileFromForm);
document.getElementById("btnAddProject").addEventListener("click", () => addRepeatRow("projectsList", {}, PROJECT_FIELDS));
document.getElementById("btnAddExp").addEventListener("click", () => addRepeatRow("expList", {}, EXP_FIELDS));

function renderCvCenter() {
  const p = state.profile || {};
  const audit = state.cvAudit || {};

  const infoEl = document.getElementById("uploadedCvInfo");
  if (p.has_existing_cv) {
    infoEl.classList.remove("hidden");
    infoEl.innerHTML = `<strong>Yüklü CV:</strong> ${esc(p.existing_cv_filename)} (${audit.word_count || 0} kelime) · <a href="#" onclick="switchTab('profile');return false;">2. Sekmede İncele</a>`;
  } else {
    infoEl.classList.add("hidden");
  }

  const modeBadge = document.getElementById("cvEngineModeBadge");
  if (audit.ai_powered) {
    modeBadge.textContent = "Yapay Zeka Önerileri Aktif";
    modeBadge.className = "badge mx-ok";
  } else if (audit.ai_configured) {
    modeBadge.textContent = "Yapay Zeka Hazır (Yenileyebilirsin)";
    modeBadge.className = "badge source";
  } else {
    modeBadge.textContent = "Dahili Ücretsiz Denetçi";
    modeBadge.className = "badge";
  }

  const masterBox = document.getElementById("masterCvBox");
  if (p.master_cv_pdf) {
    masterBox.innerHTML = `
      <a class="btn btn-secondary btn-sm" href="/files/cv/${esc(p.master_cv_pdf)}?download=1">PDF İndir</a>
      ${p.master_cv_docx ? `<a class="btn btn-outline btn-sm" href="/files/cv/${esc(p.master_cv_docx)}?download=1">Word (.docx) İndir</a>` : ""}
      ${p.master_cv_html ? `<a class="btn btn-outline btn-sm" href="/files/cv/${esc(p.master_cv_html)}" target="_blank">Önizle</a>` : ""}
    `;
  } else {
    masterBox.innerHTML = `<span class="small muted">Henüz güncel PDF / Word CV üretilmedi.</span>`;
  }

  document.getElementById("cvScoreBadge").textContent = audit.has_cv ? `${audit.score} / 100` : "CV Bekleniyor";

  const strengthsEl = document.getElementById("cvStrengths");
  strengthsEl.innerHTML = (audit.strengths || [])
    .map((s) => `<div class="strength-item">✓ ${esc(s)}</div>`)
    .join("");

  const sugEl = document.getElementById("cvSuggestions");
  const sugs = audit.suggestions || [];
  if (!sugs.length) {
    sugEl.innerHTML = `<div class="empty-note">Harika! Kritik bir eksik bulunmadı.</div>`;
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
  renderCvCenter();
  showToast(res.message, "success");
});

document.getElementById("btnRefreshAiSug").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  btn.textContent = "Yapay Zeka İnceliyor...";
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
    btn.textContent = "Yapay Zeka ile Önerileri Yenile";
  }
});

document.getElementById("btnGenMasterCv").addEventListener("click", async () => {
  await saveProfileFromForm();
  const res = await api("/api/cv/generate-master", { method: "POST" });
  if (!res.ok) return showToast(res.message, "error");
  state.profile = res.profile;
  renderCvCenter();
  showToast(res.message, "success");
});

// ----------------- ALANA GÖRE AYRI CV'LER -----------------

function renderAlanCvs(items) {
  document.getElementById("alanCvList").innerHTML = items
    .map(
      (k, i) => `
      <div class="repeat-row alan-cv" data-i="${i}">
        <div class="row-between wrap">
          <strong>${esc(k.alan)}</strong>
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

document.getElementById("btnBasvuruHazirla").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  try {
    const res = await api("/api/basvuru/hazirla", { method: "POST" });
    if (res.ok) location.href = "/basvuru";
    else showToast(res.message, "error");
  } finally {
    btn.disabled = false;
  }
});

// ----------------- 3. İLAN & ŞİRKET RADARI -----------------

const SOURCE_LABELS = {
  linkedin: "LinkedIn",
  teknopark: "Teknopark (Doğrudan İK)",
  youthall: "Youthall",
  techcareer: "Techcareer",
  "eleman.net": "Eleman.net",
  yenibiris: "Yenibiriş",
  "remotive/global": "Global / Uzaktan",
  indeed: "Indeed",
  glassdoor: "Glassdoor",
  google: "Google Jobs",
  manuel: "Manuel",
};

async function loadOpportunities() {
  const q = encodeURIComponent(document.getElementById("radarSearch").value.trim());
  const st = encodeURIComponent(state.activeStatusFilter);
  const src = encodeURIComponent(state.activeSourceFilter);
  const res = await api(`/api/opportunities?status=${st}&source=${src}&search=${q}`);
  state.opportunities = res.items || [];
  state.stats = res.stats || state.stats;
  state.sourceCounts = res.source_counts || {};
  renderDashboard();
  renderSourceFilterCounts();
  renderOpportunities();
}

function renderSourceFilterCounts() {
  const sc = state.sourceCounts || {};
  const totalAll = Object.values(sc).reduce((a, b) => a + b, 0);
  const baseLabels = {
    tumu: "Tüm Kaynaklar",
    linkedin: "LinkedIn",
    teknopark: "Teknopark (Doğrudan İK)",
    youthall: "Youthall",
    techcareer: "Techcareer",
    "eleman.net": "Eleman.net",
    yenibiris: "Yenibiriş",
    global: "Indeed / Global",
    manuel: "Manuel",
  };
  document.querySelectorAll("#sourceFilterTabs .chip-btn").forEach((b) => {
    const key = b.dataset.source;
    const cnt = key === "tumu" ? totalAll : (sc[key] || 0);
    b.textContent = cnt > 0 ? `${baseLabels[key] || key} (${cnt})` : (baseLabels[key] || key);
  });
}

function renderOpportunities() {
  const list = document.getElementById("opportunitiesList");
  const items = state.opportunities;
  if (!items.length) {
    list.innerHTML = `<div class="card empty-note">Bu filtrede henüz kayıt yok. Yukarıdan ücretsiz canlı tarama başlat veya beğendiğin bir şirket/ilanı ekle.</div>`;
    return;
  }

  list.innerHTML = items
    .map((o) => {
      const scoreCls = o.score >= 3.8 ? "score-high" : o.score >= 2.8 ? "score-mid" : "score-low";
      const cardCls =
        o.status === "takip_gerekli"
          ? "followup-due"
          : ["yanit_geldi", "mulakat", "teklif"].includes(o.status)
          ? "replied"
          : "";
      const reasons = (o.score_reasons || []).map((r) => `<span class="badge">${esc(r)}</span>`).join("");
      const foundEmails = o.found_emails || [];
      const emailSummary = o.selected_email
        ? `<strong>${esc(o.selected_email)}</strong>` +
          (foundEmails.length > 1 ? ` <span class="muted">(+${foundEmails.length - 1} alternatif)</span>` : "")
        : `<span class="muted">Henüz e-posta bulunmadı</span>`;

      const applied = isApplied(o);
      const statusOptions = [["yeni", "Yeni"], ["taslak", "Taslak Hazır"], ["red", "İlgilenmiyorum"]]
        .map(([k, lbl]) => `<option value="${k}" ${o.status === k ? "selected" : ""}>${lbl}</option>`)
        .join("");

      const sourceLabel = SOURCE_LABELS[o.source] || o.source || "Kaynak";
      const isDirectCompany = o.source === "teknopark" || (!o.url && o.website);
      const listingLinkHtml = isDirectCompany
        ? `<span class="badge guess">Doğrudan İK Başvurusu (Açık ilan değil)</span>`
        : (o.url && /^https?:\/\//i.test(o.url)
            ? ` · <a href="${safeUrl(o.url)}" target="_blank" rel="noopener"><strong>${esc(sourceLabel)} İlanını Aç</strong></a>`
            : "");

      return `
      <article class="opp-card ${cardCls}">
        <div class="opp-top">
          <div>
            <div class="opp-title">${esc(o.title)}</div>
            <div class="opp-company">${esc(o.company_name)} ${o.location ? `<span class="muted">· ${esc(o.location)}</span>` : ""}</div>
          </div>
          <div class="badge-row">
            <span class="badge ${scoreCls}">Puan: ${Number(o.score || 0).toFixed(1)} / 5</span>
            <span class="badge source">${esc(sourceLabel)}</span>
            ${o.company_type ? `<span class="badge">${esc(o.company_type)}</span>` : ""}
            ${o.custom_cv_path ? `<a class="badge mx-ok" href="/files/cv/${esc(o.custom_cv_path)}?download=1">Özel CV Hazır</a>` : ""}
          </div>
        </div>

        <div class="badge-row">${reasons}</div>

        <div class="opp-email-bar">
          <div>
            <span>E-Posta: ${emailSummary}</span>
            ${o.website && /^https?:\/\//i.test(o.website) ? ` · <a href="${safeUrl(o.website)}" target="_blank" rel="noopener">Şirket Sitesi</a>` : ""}
            ${listingLinkHtml}
          </div>
          ${o.reply_snippet ? `<div class="badge mx-ok">Yanıt: ${esc(o.reply_snippet)}</div>` : ""}
        </div>

        ${applied ? `<div class="opp-actions"><span class="badge mx-ok">${STATUS_LABELS[o.status] || o.status}</span>
          <button class="btn btn-sm btn-outline" onclick="switchTab('applications')">Başvurularım'da gör</button></div>` : `
        <div class="opp-actions">
          <button class="btn btn-sm btn-outline" onclick="findEmailForOpp(${o.id}, this)">E-Posta Bul</button>
          <button class="btn btn-sm btn-outline" onclick="tailorCvForOpp(${o.id}, this)">Pozisyona Özel CV Üret</button>
          <button class="btn btn-sm btn-primary" onclick="openMailModal(${o.id}, false)">Başvuru Hazırla / Gönder</button>
          <button class="btn btn-sm btn-outline" onclick="openInterviewPrep(${o.id}, this)">Mülakat Hazırlığı</button>
          <button class="btn btn-sm btn-success-outline" onclick="openApplyModal(${o.id})">Başvurdum</button>
          <select class="status-select" onchange="changeOppStatus(${o.id}, this.value)">${statusOptions}</select>
          <button class="btn btn-sm btn-danger-outline" onclick="removeOpp(${o.id})">Sil</button>
        </div>`}
      </article>`;
    })
    .join("");
}

document.getElementById("btnRunScan").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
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

document.getElementById("btnAddManual").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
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

document.querySelectorAll("#statusFilterTabs .chip-btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#statusFilterTabs .chip-btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.activeStatusFilter = b.dataset.status;
    loadOpportunities();
  });
});

document.querySelectorAll("#sourceFilterTabs .chip-btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#sourceFilterTabs .chip-btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.activeSourceFilter = b.dataset.source;
    loadOpportunities();
  });
});

document.getElementById("radarSearch").addEventListener("input", () => {
  clearTimeout(window._searchT);
  window._searchT = setTimeout(loadOpportunities, 260);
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
    btn.textContent = "E-Posta Bul";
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
    btn.textContent = "Pozisyona Özel CV Üret";
  }
};

window.changeOppStatus = async function (id, status) {
  await api(`/api/opportunities/${id}`, { method: "PATCH", body: { status } });
  showToast(`Durum güncellendi: ${STATUS_LABELS[status] || status}`, "success");
  await loadOpportunities();
};

window.removeOpp = async function (id) {
  if (!confirm("Bu kaydı listeden silmek istiyor musun?")) return;
  await api(`/api/opportunities/${id}`, { method: "DELETE" });
  await loadOpportunities();
};

// ----------------- BAŞVURU & GÖNDERİM MODALI -----------------

window.openMailModal = async function (oppId, isFollowup = false, forcedLang = "auto") {
  const opp = [...state.opportunities, ...state.applications].find((x) => x.id === oppId);
  if (!opp) return;
  state.modalOpp = opp;
  state.modalIsFollowup = isFollowup;

  const res = await api(`/api/opportunities/${oppId}/prepare-draft`, {
    method: "POST",
    body: { is_followup: isFollowup, cv_choice: "auto", lang: forcedLang },
  });

  if (!res.ok) return showToast(res.message, "error");

  state.modalEmlFilename = res.eml_filename || "";
  state.modalLinkedinNote = res.linkedin_note || "";
  document.getElementById("modalTitle").textContent = isFollowup
    ? `Takip E-Postası - ${opp.company_name}`
    : `Başvuru Hazırla - ${opp.company_name}`;
  document.getElementById("modalSubtitle").textContent = opp.title;
  document.getElementById("modalToEmail").value = res.to_email || "";
  document.getElementById("modalLang").value = res.lang || "tr";
  document.getElementById("modalSubject").value = res.subject || "";
  document.getElementById("modalBody").value = res.body || "";
  document.getElementById("modalAttachmentInfo").textContent = res.attachment_filename
    ? `Eklenecek PDF CV: ${res.attachment_filename}`
    : "Not: Henüz PDF CV yok; 2. sekmeden Ana CV üretince otomatik eklenir.";

  const pillsEl = document.getElementById("modalEmailPills");
  const emails = opp.found_emails || [];
  pillsEl.innerHTML = emails
    .map(
      (e) =>
        `<button type="button" class="email-pill ${e.is_guess ? "guess" : ""}" data-email="${esc(e.email)}" onclick="selectModalEmail(this.dataset.email)">
          ${esc(e.email)} (${esc(e.label || "")}${e.mx_valid ? " · MX✓" : ""})
        </button>`
    )
    .join("");

  updateModalLinks();

  const smtpReady = Boolean(state.settings.smtp_user && state.settings.has_smtp_password);
  const smtpBtn = document.getElementById("btnModalSendSmtp");
  smtpBtn.disabled = !smtpReady;
  document.getElementById("modalSendHint").textContent = smtpReady
    ? "Doğrudan Gönder hazır! İstersen doğrudan gönder, istersen ekli CV'li .eml indir veya Gmail/Outlook Web'de aç."
    : "Doğrudan göndermek için 6. Gönderim & Paylaşım sekmesinden e-posta ayarını ekleyebilir veya şifre vermeden .eml / Gmail Web taslağını kullanabilirsin.";

  document.getElementById("mailModal").classList.remove("hidden");
  await loadOpportunities();
};

window.selectModalEmail = function (addr) {
  document.getElementById("modalToEmail").value = addr;
  updateModalLinks();
};

function updateModalLinks() {
  const to = encodeURIComponent(document.getElementById("modalToEmail").value.trim());
  const su = encodeURIComponent(document.getElementById("modalSubject").value.trim());
  const body = encodeURIComponent(document.getElementById("modalBody").value.trim());
  document.getElementById("btnModalGmail").href = `https://mail.google.com/mail/?view=cm&fs=1&to=${to}&su=${su}&body=${body}`;
  document.getElementById("btnModalOutlook").href = `https://outlook.live.com/mail/0/deeplink/compose?to=${to}&subject=${su}&body=${body}`;
}

["modalToEmail", "modalSubject", "modalBody"].forEach((id) => {
  document.getElementById(id).addEventListener("input", updateModalLinks);
});

window.closeMailModal = function () {
  document.getElementById("mailModal").classList.add("hidden");
};

document.getElementById("btnModalDownloadEml").addEventListener("click", async () => {
  if (!state.modalOpp) return;
  const res = await api(`/api/opportunities/${state.modalOpp.id}/prepare-draft`, {
    method: "POST",
    body: {
      is_followup: state.modalIsFollowup,
      to_email: document.getElementById("modalToEmail").value.trim(),
      subject: document.getElementById("modalSubject").value.trim(),
      body: document.getElementById("modalBody").value.trim(),
      cv_choice: document.getElementById("modalCvChoice").value,
    },
  });
  if (!res.ok) return showToast(res.message, "error");
  window.location.href = `/files/drafts/${encodeURIComponent(res.eml_filename)}`;
  showToast("Ekli CV içeren .eml taslağı indirildi. Çift tıklayıp gönderebilirsin.", "success");
});

document.getElementById("btnModalCopy").addEventListener("click", async () => {
  const txt = `Alıcı: ${document.getElementById("modalToEmail").value}\nKonu: ${document.getElementById("modalSubject").value}\n\n${document.getElementById("modalBody").value}`;
  await navigator.clipboard.writeText(txt);
  showToast("E-posta bilgileri panoya kopyalandı.", "success");
});

document.getElementById("btnModalCopyLinkedin").addEventListener("click", async () => {
  if (!state.modalLinkedinNote) return;
  await navigator.clipboard.writeText(state.modalLinkedinNote);
  showToast("250 karakterlik LinkedIn kısa mesajı kopyalandı.", "success");
});

document.getElementById("modalLang").addEventListener("change", (ev) => {
  if (!state.modalOpp) return;
  openMailModal(state.modalOpp.id, state.modalIsFollowup, ev.target.value);
});

window.openInterviewPrep = async function (oppId, btn) {
  btn.disabled = true;
  btn.textContent = "Hazırlanıyor...";
  try {
    const res = await api(`/api/opportunities/${oppId}/interview-prep`, { method: "POST" });
    const prep = res.prep;
    document.getElementById("ivModalTitle").textContent = `Mülakat Hazırlığı - ${prep.company}`;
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
    btn.textContent = "Mülakat Hazırlığı";
  }
};

window.closeInterviewModal = function () {
  document.getElementById("interviewModal").classList.add("hidden");
};

document.getElementById("btnModalMarkSent").addEventListener("click", async () => {
  if (!state.modalOpp) return;
  const status = state.modalIsFollowup ? "takip_gonderildi" : "gonderildi";
  await api(`/api/opportunities/${state.modalOpp.id}`, {
    method: "PATCH",
    body: {
      status,
      selected_email: document.getElementById("modalToEmail").value.trim(),
      draft_subject: document.getElementById("modalSubject").value.trim(),
      draft_body: document.getElementById("modalBody").value.trim(),
    },
  });
  closeMailModal();
  showToast("Başvuru gönderildi olarak işaretlendi ve takibe alındı.", "success");
  await loadOpportunities();
  await loadApplications();
});

document.getElementById("btnModalSendSmtp").addEventListener("click", async (ev) => {
  if (!state.modalOpp) return;
  const btn = ev.currentTarget;
  btn.disabled = true;
  btn.textContent = "Gönderiliyor...";
  try {
    const res = await api(`/api/opportunities/${state.modalOpp.id}/send`, {
      method: "POST",
      body: {
        to_email: document.getElementById("modalToEmail").value.trim(),
        subject: document.getElementById("modalSubject").value.trim(),
        body: document.getElementById("modalBody").value.trim(),
        cv_choice: document.getElementById("modalCvChoice").value,
        is_followup: state.modalIsFollowup,
      },
    });
    if (res.ok) {
      showToast(res.message, "success");
      closeMailModal();
      await loadOpportunities();
      await loadApplications();
    } else {
      showToast(res.message, "error");
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Doğrudan Gönder (SMTP)";
  }
});

// ----------------- 4. BAŞVURULARIM -----------------

const YOL_LABELS = { mail: "Mail", form: "Form", ilan: "İlan sitesi", diger: "Diğer" };
const WAITING = ["gonderildi", "takip_gerekli", "takip_gonderildi"];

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
  document.getElementById("appListLink").classList.toggle("hidden", !res.has_list);
  if (!res.can_sync) {
    document.getElementById("appSyncText").textContent =
      "Mail ayarın yok, bu yüzden Gmail'den gönderdiklerin kendiliğinden eklenmez. Elle işaretleyebilir ya da 6. sekmeden mail ayarını girebilirsin.";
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
  text.textContent = "Gmail'e bakılıyor...";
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
    ["3 günü geçen", count(["takip_gerekli"]), "warn"],
    ["Yanıt gelen", count(["yanit_geldi", "mulakat", "teklif", "red"]), "success"],
    ["Mülakat", count(["mulakat"]), "success"],
  ]
    .map(([label, n, cls]) => `<div class="stat-card ${cls}"><span class="stat-label">${label}</span><strong>${n}</strong></div>`)
    .join("");

  const st = document.getElementById("appStatus").value;
  const yol = document.getElementById("appYol").value;
  const q = document.getElementById("appSearch").value.trim().toLocaleLowerCase("tr");
  const items = all.filter(
    (o) =>
      (!st || (st === "bekleyen" ? WAITING.includes(o.status) : o.status === st)) &&
      (!yol || o.basvuru_yolu === yol) &&
      (!q || `${o.company_name} ${o.title}`.toLocaleLowerCase("tr").includes(q))
  );
  const list = document.getElementById("applicationsList");
  if (!items.length) {
    list.innerHTML = `<div class="card empty-note">${
      all.length ? "Bu süzgece uyan başvuru yok." : "Henüz başvuru yok. Radardan gönderdiklerin ve Başvurdum dediklerin burada toplanır."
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
    ${o.reply_snippet ? `<div class="small"><span class="badge ${o.reply_snippet.startsWith("Otomatik onay") ? "source" : "mx-ok"}">${esc(o.reply_snippet)}</span></div>` : ""}
    <details class="app-details" ${state.openApps.has(o.id) ? "open" : ""} ontoggle="state.openApps[this.open ? 'add' : 'delete'](${o.id})">
      <summary>Ayrıntı ve not</summary>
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
        <button class="btn btn-sm btn-outline" onclick="openInterviewPrep(${o.id}, this)">Mülakat Hazırlığı</button>
        ${byMail && ["gonderildi", "takip_gerekli"].includes(o.status) ? `<button class="btn btn-sm btn-outline" onclick="openMailModal(${o.id}, true)">Hatırlatma maili hazırla</button>` : ""}
        ${o.geri_alinabilir ? `<button class="btn btn-sm btn-danger-outline" onclick="undoApplied(${o.id})">Geri al</button>` : ""}
      </div>
    </details>
  </article>`;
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
  if (ev.key === "Escape") closeApplyModal();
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

// ----------------- 6. AYARLAR, IMAP TAKİP VE SIFIRLAMA -----------------

function fillSettingsForm() {
  const form = document.getElementById("settingsForm");
  const cfg = state.settings || {};
  [
    "send_mode", "smtp_user", "smtp_host", "smtp_port",
    "imap_host", "imap_port", "daily_email_limit", "followup_days",
    "ai_provider", "ollama_url",
  ].forEach((k) => {
    if (form.elements[k]) form.elements[k].value = cfg[k] ?? "";
  });
  document.getElementById("smtpPassBadge").textContent = cfg.has_smtp_password ? "(Kayıtlı)" : "(Girilmedi)";
  document.getElementById("aiKeyBadge").textContent = cfg.has_ai_api_key ? "(Kayıtlı)" : "(Girilmedi)";

  // 1. sekmedeki Hızlı Yapay Zeka kartını da eşitle
  const prov = cfg.ai_provider || "none";
  document.getElementById("quickAiProvider").value = prov;
  document.getElementById("quickAiKeyBadge").textContent = cfg.has_ai_api_key ? "(Kayıtlı)" : "(Girilmedi)";

  loadModelsIntoSelect("quickAiModelSelect", "quickModelHint", prov, "", cfg.ai_model || "");
  loadModelsIntoSelect("settingsAiModelSelect", "settingsModelHint", prov, "", cfg.ai_model || "");

  const aiOn = prov !== "none" && (prov === "ollama" || cfg.has_ai_api_key);
  const stBanner = document.getElementById("quickAiStatus");
  stBanner.textContent = aiOn
    ? `Durum: Yapay Zeka (${prov.toUpperCase()} · ${cfg.ai_model || "Önerilen"}) aktif - CV, özel kurallar ve öneriler AI ile çalışır.`
    : "Durum: Dahili ücretsiz motor aktif (isteğe bağlı AI anahtarı ekleyebilirsin).";
  stBanner.className = `status-banner ${aiOn ? "ai-on" : ""}`;
}

document.querySelector('#settingsForm [name="ai_provider"]').addEventListener("change", (ev) => {
  loadModelsIntoSelect(
    "settingsAiModelSelect",
    "settingsModelHint",
    ev.target.value,
    document.getElementById("settingsAiKey").value.trim()
  );
});
document.getElementById("settingsAiKey").addEventListener("change", () => {
  const prov = document.querySelector('#settingsForm [name="ai_provider"]').value;
  if (prov && prov !== "none") {
    loadModelsIntoSelect("settingsAiModelSelect", "settingsModelHint", prov, document.getElementById("settingsAiKey").value.trim());
  }
});
document.getElementById("btnSettingsFetchModels").addEventListener("click", () => {
  const prov = document.querySelector('#settingsForm [name="ai_provider"]').value;
  loadModelsIntoSelect("settingsAiModelSelect", "settingsModelHint", prov, document.getElementById("settingsAiKey").value.trim());
});

document.getElementById("settingsForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.currentTarget);
  const payload = Object.fromEntries(fd.entries());
  const res = await api("/api/settings", { method: "POST", body: payload });
  state.settings = res.settings;
  fillSettingsForm();
  renderDashboard();
  showToast(res.message, "success");
});

document.getElementById("btnTestEmail").addEventListener("click", async () => {
  const res = await api("/api/settings/test-email", { method: "POST", body: {} });
  showToast(res.message, res.ok ? "success" : "error");
});

document.getElementById("btnCheckReplies").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  try {
    const res = await api("/api/tracker/check-replies", { method: "POST" });
    showToast(res.message, res.ok ? "success" : "error");
    await loadOpportunities();
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btnResetAll").addEventListener("click", async () => {
  if (!confirm("Tüm profilin, CV dosyaların, kayıtlı şirketler ve ayarların bu bilgisayardan silinecek. Emin misin?")) return;
  const res = await api("/api/reset-data", { method: "POST" });
  showToast(res.message, "success");
  await bootstrap();
  switchTab("cv-upload");
});

const HASH_TABS = { "#cv": "cv-upload", "#profil": "profile", "#alanlar": "profile", "#radar": "radar", "#basvurularim": "applications", "#ayarlar": "settings" };
bootstrap().then(() => {
  if (HASH_TABS[location.hash]) switchTab(HASH_TABS[location.hash]);
  if (location.hash === "#alanlar") document.getElementById("alanCvCard").scrollIntoView();
});
