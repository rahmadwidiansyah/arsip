const STATE = {
  settings: {},
  classifications: [],
  units: [],
  indexes2: [],
  outputState: null,
  tsvSeparator: 'semicolon',
  savedPage: 1,
  savedTotalPages: 1,
  savedTotal: 0,
  currentItems: [],
  currentTotalPages: 0,
  suggestedIndeks1: '',
  currentJobId: '',
  currentJob: null,
  jobPollTimer: null,
  jobs: [],
  aiAccounts: [],
  aiModels: [],
  aiRouting: null,
  aiStatus: null,
  currentItemIndex: 0,
  previewMode: false,
  stream: null,
  streamErrors: 0,
  pendingUpdate: false,
  refreshTimer: null,
  useFallbackPolling: false,
  newJobRows: [emptyNewJobRow()],
  telegram: {},
  jobFileIndex: {},
  settingsTab: 'accounts',
  settingsTabsLoaded: new Set(),
  skill: {},
};

const SETTINGS_TABS = ['accounts', 'routing', 'skill', 'archive', 'telegram'];
const SETTINGS_PANELS = {
  accounts: 'settingsPanelAccounts',
  routing: 'settingsPanelRouting',
  skill: 'settingsPanelSkill',
  archive: 'settingsPanelArchive',
  telegram: 'settingsPanelTelegram',
};

function emptyNewJobRow() {
  return { drive_url: '', no_berkas_override: '', force_redownload: false };
}

const MONTHS_ID = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
];

const DOC_TYPES = [
  { value: 'DISPOSISI', label: 'Disposisi' },
  { value: 'NOTA_DINAS', label: 'Nota Dinas' },
  { value: 'SURAT_TUGAS', label: 'Surat Tugas' },
  { value: 'SURAT_UNDANGAN', label: 'Surat Undangan' },
  { value: 'SURAT_PERMOHONAN', label: 'Surat Permohonan' },
  { value: 'SURAT_PEMBERITAHUAN', label: 'Surat Pemberitahuan' },
  { value: 'SURAT_EDARAN', label: 'Surat Edaran' },
  { value: 'SURAT_TAGIHAN', label: 'Surat Tagihan' },
  { value: 'INSTRUKSI', label: 'Instruksi' },
  { value: 'KEPUTUSAN', label: 'Keputusan' },
  { value: 'SURAT_PENGANTAR', label: 'Surat Pengantar' },
  { value: 'SURAT_KETERANGAN', label: 'Surat Keterangan' },
  { value: 'SURAT_EKSTERNAL', label: 'Surat Masuk / Eksternal' },
  { value: 'LAMPIRAN', label: 'Lampiran' },
];

const $ = (id) => document.getElementById(id);

window.addEventListener('DOMContentLoaded', () => {
  restoreShellState();
  loadInitialData();
  initLiveStream();
});

async function loadInitialData() {
  try {
    const res = await fetch('/api/init');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat inisialisasi.');

    STATE.settings = data.settings || {};
    STATE.classifications = data.classifications || [];
    STATE.units = data.units || [];
    STATE.indexes2 = data.indexes2 || [];
    STATE.outputState = data.state;

    populateDatalists();
    populateSettingsForm(STATE.settings);
    renderTelegramSettings(data.telegram || {});
    applyDefaultsToReviewForm(STATE.settings);
    renderOutputState(STATE.outputState);
    loadJobs();
    loadAiPool();
    STATE.settingsTabsLoaded.add('accounts');
    STATE.settingsTabsLoaded.add('routing');

    if (data.master_warning) {
      showAlert('masterWarning', data.master_warning, 'warn');
    }
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

const VIEWS = ['dashboardView', 'tasksView', 'detailView', 'reviewView', 'savedView', 'aiView'];
const VIEW_HASH = {
  dashboardView: 'dashboard',
  tasksView: 'tugas',
  detailView: 'detail',
  reviewView: 'review',
  savedView: 'tersimpan',
  aiView: 'ai',
};

function switchView(viewId, skipHash) {
  if (!VIEWS.includes(viewId)) return;
  document.querySelectorAll('.nav-item').forEach((btn) => {
    const active = btn.dataset.view === viewId;
    btn.classList.toggle('nav-active', active);
    if (active) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });
  VIEWS.forEach((id) => $(id).classList.toggle('hidden', id !== viewId));
  const reviewNav = $('reviewNavBtn');
  if (reviewNav) reviewNav.classList.toggle('hidden', viewId !== 'reviewView');
  if (viewId !== 'tasksView' && viewId !== 'detailView') stopJobPolling();
  if (viewId === 'savedView') loadSavedRows(1);
  if (!skipHash && window.location.hash !== `#${VIEW_HASH[viewId]}`) {
    window.location.hash = VIEW_HASH[viewId];
  }
  window.scrollTo(0, 0);
}

function switchSettingsTab(tab, skipHash) {
  if (!SETTINGS_TABS.includes(tab)) tab = 'accounts';
  STATE.settingsTab = tab;

  document.querySelectorAll('[data-settings-tab]').forEach((btn) => {
    const active = btn.dataset.settingsTab === tab;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', active ? 'true' : 'false');
  });
  Object.entries(SETTINGS_PANELS).forEach(([key, id]) => {
    const panel = $(id);
    if (panel) panel.hidden = key !== tab;
  });

  if (!skipHash && window.location.hash !== `#ai/${tab}`) {
    window.location.hash = `ai/${tab}`;
  }
  if (!STATE.settingsTabsLoaded.has(tab)) {
    STATE.settingsTabsLoaded.add(tab);
    reloadCurrentSettingsTab();
  }
}

function reloadCurrentSettingsTab() {
  const tab = STATE.settingsTab;
  if (tab === 'accounts' || tab === 'routing') return loadAiPool();
  if (tab === 'skill') return loadSkill();
  if (tab === 'archive') return loadSettingsOnly();
  if (tab === 'telegram') return loadTelegramSettings();
}

async function loadSettingsOnly() {
  try {
    const res = await fetch('/api/init');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat pengaturan.');
    STATE.settings = data.settings || {};
    populateSettingsForm(STATE.settings);
    applyDefaultsToReviewForm(STATE.settings);
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function loadTelegramSettings() {
  try {
    const res = await fetch('/api/notifications/telegram');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat notifikasi.');
    renderTelegramSettings(data.telegram || {});
  } catch (err) {
    showAlert('telegramAlert', err.message, 'error');
  }
}

function syncViewFromHash() {
  const key = (window.location.hash || '').replace('#', '');
  if (key.startsWith('ai/')) {
    switchView('aiView', true);
    switchSettingsTab(key.slice(3), true);
    return;
  }
  if (key.startsWith('tugas/')) {
    const jobId = key.slice(6);
    switchView('detailView', true);
    if (jobId && jobId !== STATE.currentJobId) openJob(jobId, true);
    return;
  }
  const entry = Object.entries(VIEW_HASH).find(([, value]) => value === key);
  switchView(entry ? entry[0] : 'dashboardView', true);
}

function applyTheme(theme) {
  const value = ['light', 'dark', 'system'].includes(theme) ? theme : 'system';
  const dark = value === 'dark' || (value === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  const button = $('themeBtn');
  if (button) button.title = `Tema: ${value}. Klik untuk ganti.`;
}

function cycleTheme() {
  const current = localStorage.getItem('ocr_arsip_theme') || 'system';
  const next = current === 'system' ? 'light' : current === 'light' ? 'dark' : 'system';
  localStorage.setItem('ocr_arsip_theme', next);
  applyTheme(next);
}

function toggleSidebar() {
  const app = $('appRoot');
  if (!app) return;
  const collapsed = app.classList.toggle('nav-collapsed');
  localStorage.setItem('ocr_arsip_nav_collapsed', collapsed ? '1' : '0');
  const button = $('collapseBtn');
  if (button) {
    button.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    button.title = collapsed ? 'Bentangkan sidebar' : 'Ciutkan sidebar';
  }
}

function restoreShellState() {
  applyTheme(localStorage.getItem('ocr_arsip_theme') || 'system');
  if (localStorage.getItem('ocr_arsip_nav_collapsed') === '1' && $('appRoot')) {
    $('appRoot').classList.add('nav-collapsed');
    const button = $('collapseBtn');
    if (button) button.setAttribute('aria-expanded', 'false');
  }
  window.addEventListener('hashchange', syncViewFromHash);
  syncViewFromHash();
}

// --- Modal: Buat Tugas Baru ---

function openNewJobModal() {
  const modal = $('newJobModal');
  if (!modal) return;
  if (!STATE.newJobRows.length) STATE.newJobRows = [emptyNewJobRow()];
  hideAlert('modalAlert');
  renderNewJobRows();
  loadJobFileIndex();
  modal.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
  setTimeout(() => $('newJobUrl0') && $('newJobUrl0').focus(), 60);
}

function closeNewJobModal() {
  const modal = $('newJobModal');
  if (!modal) return;
  modal.classList.add('hidden');
  document.body.style.overflow = '';
  hideAlert('globalAlert');
  hideAlert('modalAlert');
  STATE.newJobRows = [emptyNewJobRow()];
  renderNewJobRows();
}

// Tutup modal dengan Escape, R-32
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  const tsvModal = $('tsvModal');
  if (tsvModal && !tsvModal.classList.contains('hidden')) {
    closeTsvModal();
    return;
  }
  const modal = $('newJobModal');
  if (modal && !modal.classList.contains('hidden')) closeNewJobModal();
});

// Tutup modal klik di backdrop, R-26
document.addEventListener('click', (e) => {
  if (e.target === $('newJobModal')) closeNewJobModal();
  if (e.target === $('tsvModal')) closeTsvModal();
});

function populateDatalists() {
  $('clsDataList').innerHTML = STATE.classifications
    .map((c) => `<option value="${esc(c.code)}">${esc(c.code)} ${esc(c.fungsi || '')}</option>`)
    .join('');

  refreshIndex2Datalist();

  const units = STATE.units.length ? STATE.units : ['Kasubbag TU'];
  const unitOptions = units
    .map((u) => `<option value="${esc(u)}">${esc(u)}</option>`)
    .join('');
  $('f_unit').innerHTML = unitOptions;
  $('s_unit').innerHTML = unitOptions;
}

function refreshIndex2Datalist() {
  $('idx2DataList').innerHTML = STATE.indexes2
    .map((i) => {
      const meta = i.jra_code ? ` (${i.jra_code})` : '';
      return `<option value="${esc(i.index2)}">${esc(i.index2)}${esc(meta)}</option>`;
    })
    .join('');
}

function renderOutputState(st) {
  if (!st) return;
  $('savedCountBadge').textContent = st.total_saved_rows || 0;
  $('statusTitle').textContent = st.latest_berkas
    ? `Berkas terakhir: ${st.latest_berkas} · Saran berikutnya: ${st.next_berkas_suggestion}`
    : 'Belum ada data di hasil_input_dib.xlsx';
  $('statusMeta').textContent = `Baris berikutnya: ${st.next_row} · Total baris tersimpan: ${st.total_saved_rows}`;
  $('f_rowOverride').placeholder = `Otomatis (baris ${st.next_row})`;
  renderDashboard();
}

async function loadSavedRows(page) {
  page = Math.max(1, page || 1);
  try {
    const res = await fetch(`/api/saved-rows?page=${page}&per_page=50`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat baris tersimpan.');
    STATE.savedPage = data.page;
    STATE.savedTotalPages = data.total_pages;
    STATE.savedTotal = data.total;
    renderSavedRows(data);
    renderSavedPagination();
  } catch (err) {
    const tbody = $('savedTableBody');
    if (tbody) tbody.innerHTML = `<tr class="empty-row"><td colspan="8" class="muted">${esc(err.message)}</td></tr>`;
  }
}

function renderSavedRows(data) {
  const tbody = $('savedTableBody');
  if (!tbody) return;
  if (!data.rows || !data.rows.length) {
    tbody.innerHTML = '<tr class="empty-row"><td colspan="8" class="muted">Belum ada baris arsip yang disimpan.</td></tr>';
    return;
  }
  const perPage = data.per_page || 50;
  const startIndex = (data.page - 1) * perPage;
  tbody.innerHTML = data.rows
    .map((r, i) => {
      const groupClass = r.is_group_start ? 'saved-row-group-start' : 'saved-row-item';
      const itemTitle = r.role === 'item' ? ` title="Item dari berkas ${esc(r.parent_no_berkas)}"` : '';
      return `<tr class="${groupClass}"${itemTitle}>
        <td data-label="No.">${startIndex + i + 1}</td>
        <td data-label="No. Berkas"><strong>${esc(r.no_berkas)}</strong></td>
        <td data-label="Kode">${esc(r.kode)}</td>
        <td data-label="Indeks 2">${esc(r.indeks_2)}</td>
        <td data-label="Item">${r.no_item || ''}</td>
        <td data-label="Uraian Informasi">${esc(r.uraian)}</td>
        <td data-label="Tanggal">${esc(r.tanggal)}</td>
        <td data-label="Jml">${r.jumlah || 1}</td>
      </tr>`;
    })
    .join('');
}

function renderSavedPagination() {
  const total = STATE.savedTotal;
  const totalPages = STATE.savedTotalPages;
  const page = STATE.savedPage;
  const perPage = 50;
  const prevBtn = $('savedPrevBtn');
  const nextBtn = $('savedNextBtn');
  const pageButtons = $('savedPageButtons');
  const info = $('savedPaginationInfo');

  if (prevBtn) prevBtn.disabled = page <= 1;
  if (nextBtn) nextBtn.disabled = page >= totalPages;

  if (info) {
    const start = (page - 1) * perPage + 1;
    const end = Math.min(page * perPage, total);
    info.textContent = total > 0 ? `Baris ${start}–${end} dari ${total}` : '';
  }

  if (!pageButtons) return;
  if (totalPages <= 1) {
    pageButtons.innerHTML = '';
    return;
  }

  const pages = [];
  const delta = 2;
  const left = Math.max(2, page - delta);
  const right = Math.min(totalPages - 1, page + delta);

  pages.push(1);
  if (left > 2) pages.push('…');
  for (let p = left; p <= right; p++) pages.push(p);
  if (right < totalPages - 1) pages.push('…');
  if (totalPages > 1) pages.push(totalPages);

  pageButtons.innerHTML = pages
    .map((p) =>
      p === '…'
        ? `<span class="pagination-ellipsis">…</span>`
        : `<button type="button" class="btn btn-ghost btn-sm pagination-page${p === page ? ' active' : ''}" onclick="loadSavedRows(${p})">${p}</button>`
    )
    .join('');
}

function renderDashboard() {
  const jobs = STATE.jobs || [];
  if ($('dashTotal')) $('dashTotal').textContent = jobs.length;
  if ($('dashReview')) $('dashReview').textContent = jobs.filter((job) => job.status === 'review').length;
  if ($('dashFailed')) $('dashFailed').textContent = jobs.filter((job) => job.status === 'failed').length;
  if ($('dashSaved')) $('dashSaved').textContent = (STATE.outputState && STATE.outputState.total_saved_rows) || 0;

  const host = $('recentJobs');
  if (!host) return;
  const recent = [...jobs].sort((a, b) => (b.created_at || 0) - (a.created_at || 0)).slice(0, 5);
  if (!recent.length) {
    host.innerHTML = '<p class="muted">Belum ada tugas. Klik Buat Tugas Baru untuk memulai.</p>';
    return;
  }
  host.innerHTML = recent.map((job) => `
    <button type="button" class="job-row" onclick="openJob('${esc(job.id)}')">
      <span class="job-row-main">
        <span class="job-row-title">${esc(job.label || job.name || job.id)}</span>
        <span class="job-row-meta">${esc(job.stage_detail || job.stage || '')}</span>
      </span>
      <span class="status-chip ${esc(job.status)}">${esc(job.status)}</span>
      <span class="job-row-progress">
        <span class="progress"><div style="width:${Number(job.progress || 0)}%"></div></span>
        <span class="job-row-meta">${Number(job.progress || 0)}%</span>
      </span>
    </button>
  `).join('');
}

const MAX_NEW_JOB_ROWS = 10;

const DRIVE_ID_PATTERNS = [
  /\/file\/d\/([a-zA-Z0-9_-]{15,})/,
  /[?&]id=([a-zA-Z0-9_-]{15,})/,
  /\/d\/([a-zA-Z0-9_-]{15,})/,
  /^([a-zA-Z0-9_-]{20,})$/,
];

function extractDriveFileId(url) {
  const text = String(url || '').trim();
  if (!text) return '';
  for (const pattern of DRIVE_ID_PATTERNS) {
    const match = text.match(pattern);
    if (match) return match[1];
  }
  return '';
}

async function loadJobFileIndex() {
  try {
    const res = await fetch('/api/jobs/file-index');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat indeks tugas.');
    STATE.jobFileIndex = data.file_index || {};
  } catch (err) {
    STATE.jobFileIndex = {};
  }
  refreshNewJobDuplicates();
}

function getNewJobWarnings(index) {
  const fileId = extractDriveFileId(STATE.newJobRows[index]?.drive_url);
  if (!fileId) return [];

  const warnings = [];
  for (let before = 0; before < index; before += 1) {
    if (extractDriveFileId(STATE.newJobRows[before].drive_url) === fileId) {
      warnings.push(`Link sudah ada di Tautan ${before + 1}. Silakan ganti dengan link lain.`);
      break;
    }
  }

  const job = STATE.jobFileIndex[fileId];
  if (job) {
    warnings.push(`Link ini sudah dipakai tugas: ${job.name || '(tanpa nama)'} (${job.status || '-'}).`);
  }
  return warnings;
}

function refreshNewJobDuplicates() {
  STATE.newJobRows.forEach((row, index) => {
    const warnings = getNewJobWarnings(index);
    const banner = $(`newJobDup${index}`);
    if (banner) {
      banner.textContent = warnings.join(' ');
      banner.classList.toggle('hidden', warnings.length === 0);
    }
    const input = $(`newJobUrl${index}`);
    if (input) {
      if (warnings.length) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    }
  });
}

function renderNewJobRows() {
  const host = $('newJobRows');
  if (!host) return;
  const rows = STATE.newJobRows;

  host.innerHTML = rows.map((row, index) => `
    <div class="new-job-row">
      <div class="new-job-row-head">
        <strong>Tautan ${index + 1}</strong>
        ${rows.length > 1 ? `<button type="button" class="btn btn-ghost btn-sm" onclick="removeNewJobRow(${index})" aria-label="Hapus tautan ${index + 1}">Hapus</button>` : ''}
      </div>
      <div id="newJobDup${index}" class="banner banner-warn hidden" role="status" aria-live="polite"></div>
      <label class="field">
        <span>Link Google Drive PDF ${index === 0 ? '<b aria-hidden="true">*</b>' : ''}</span>
        <div class="link-input-row">
          <input id="newJobUrl${index}" type="url" placeholder="https://drive.google.com/file/d/1xxxx/view?usp=sharing" autocomplete="off" value="${esc(row.drive_url)}" oninput="updateNewJobRow(${index}, 'drive_url', this.value)">
          <button type="button" class="btn btn-tonal btn-sm" onclick="addNewJobRow()" aria-label="Tambah tautan" ${rows.length >= MAX_NEW_JOB_ROWS ? 'disabled' : ''}>+</button>
        </div>
      </label>
      <label class="field">
        <span>Override No. Berkas <em class="optional">Opsional</em></span>
        <input id="newJobOverride${index}" type="text" placeholder="Kosongkan untuk membaca dari Disposisi" value="${esc(row.no_berkas_override)}" oninput="updateNewJobRow(${index}, 'no_berkas_override', this.value)">
      </label>
      <label class="check">
        <input id="newJobForce${index}" type="checkbox" ${row.force_redownload ? 'checked' : ''} onchange="updateNewJobRow(${index}, 'force_redownload', this.checked)">
        <span>Unduh ulang PDF, abaikan cache</span>
      </label>
    </div>
  `).join('');

  refreshNewJobDuplicates();
}

function updateNewJobRow(index, field, value) {
  const row = STATE.newJobRows[index];
  if (!row) return;
  row[field] = value;
  if (field === 'drive_url') refreshNewJobDuplicates();
}

function addNewJobRow() {
  if (STATE.newJobRows.length >= MAX_NEW_JOB_ROWS) return;
  STATE.newJobRows.push(emptyNewJobRow());
  renderNewJobRows();
  const index = STATE.newJobRows.length - 1;
  const input = $(`newJobUrl${index}`);
  if (input) input.focus();
}

function removeNewJobRow(index) {
  if (STATE.newJobRows.length <= 1) return;
  STATE.newJobRows.splice(index, 1);
  renderNewJobRows();
}

function lastFilledNewJobIndex() {
  let last = -1;
  STATE.newJobRows.forEach((row, index) => {
    if (row.drive_url.trim() || row.no_berkas_override.trim() || row.force_redownload) last = index;
  });
  return last;
}

async function createJobFromRow(row) {
  const res = await fetch('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      drive_url: row.drive_url.trim(),
      no_berkas_override: row.no_berkas_override.trim(),
      force_redownload: Boolean(row.force_redownload),
    }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Gagal membuat tugas.');
  return data.job;
}

async function submitNewJobs() {
  hideAlert('modalAlert');
  const last = lastFilledNewJobIndex();
  if (last < 0) {
    showAlert('modalAlert', 'Isi minimal satu tautan Google Drive PDF.', 'error');
    return;
  }

  for (let i = 0; i <= last; i += 1) {
    if (!STATE.newJobRows[i].drive_url.trim()) {
      showAlert('modalAlert', `Baris ke-${i + 1}: link Google Drive wajib diisi.`, 'error');
      const input = $(`newJobUrl${i}`);
      if (input) input.focus();
      return;
    }
  }

  const button = $('processBtn');
  button.disabled = true;
  $('processBtnText').textContent = `Membuat ${last + 1} tugas...`;

  try {
    const results = await Promise.allSettled(
      STATE.newJobRows.slice(0, last + 1).map((row) => createJobFromRow(row))
    );
    const created = [];
    const failures = [];
    results.forEach((result, index) => {
      if (result.status === 'fulfilled') created.push(result.value);
      else failures.push(`baris ${index + 1}: ${result.reason.message}`);
    });

    await loadJobs();
    renderDashboard();

    if (failures.length) {
      showAlert(
        'modalAlert',
        `${created.length} tugas dibuat, ${failures.length} gagal (${failures.join('; ')}).`,
        'error'
      );
      return;
    }

    closeNewJobModal();
    switchView('tasksView');
    if (created.length === 1) await openJob(created[0].id);
  } finally {
    button.disabled = false;
    $('processBtnText').textContent = 'Buat tugas dan mulai ekstraksi';
  }
}

const JOB_STAGES = [
  { key: 'input', title: 'Input PDF' },
  { key: 'downloading', title: 'Unduh' },
  { key: 'extracting', title: 'OCR' },
  { key: 'analyzing', title: 'AI Agent' },
  { key: 'validating', title: 'Validasi' },
  { key: 'review', title: 'Review' },
  { key: 'saving', title: 'Simpan' },
  { key: 'completed', title: 'Selesai' },
];

const ACTIVE_JOB_STATUSES = ['queued', 'running'];

async function loadJobs() {
  const list = $('jobsList');
  if (list && !STATE.jobs.length) {
    list.innerHTML = '<p class="text-muted">Memuat daftar tugas...</p>';
  }
  try {
    const res = await fetch('/api/jobs?limit=100');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat daftar tugas.');
    STATE.jobs = data.jobs || [];
    $('jobCountBadge').textContent = STATE.jobs.length;
    renderJobsList();
    renderDashboard();
  } catch (err) {
    if (list) {
      list.innerHTML = `<p class="alert error">${esc(err.message)} Tidak dapat memuat tugas. <button type="button" class="btn-outline btn-sm" onclick="loadJobs()">Coba lagi</button></p>`;
    }
  }
}

function toggleCleanupForm() {
  const form = $('cleanupForm');
  if (!form) return;
  hideAlert('cleanupAlert');
  form.classList.toggle('hidden');
}

async function cleanupJobs() {
  hideAlert('cleanupAlert');
  const statuses = [];
  if ($('cleanupCompleted').checked) statuses.push('completed');
  if ($('cleanupOthers').checked) statuses.push('failed', 'cancelled');
  if (!statuses.length) {
    showAlert('cleanupAlert', 'Pilih minimal satu jenis tugas yang akan dihapus.', 'error');
    return;
  }

  const removeCache = $('cleanupCache').checked;
  const message = `Hapus ${statuses.join(', ')}${removeCache ? ' beserta file PDF cache yang tidak dipakai' : ''}?`;
  if (!confirm(message)) return;

  try {
    const res = await fetch('/api/jobs/cleanup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ statuses, remove_cache: removeCache }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal membersihkan tugas.');

    const result = data.cleanup || {};
    await loadJobs();
    if (STATE.currentJobId && !STATE.jobs.some((job) => job.id === STATE.currentJobId)) {
      closeJobDetail();
    }
    showAlert(
      'cleanupAlert',
      `${result.deleted_jobs || 0} tugas dihapus. ${(result.deleted_files || []).length} file unduhan dibersihkan.`,
      'success'
    );
  } catch (err) {
    showAlert('cleanupAlert', err.message, 'error');
  }
}

function renderJobsList() {
  const list = $('jobsList');
  if (!list) return;
  const query = ($('jobSearchInput').value || '').trim().toLowerCase();
  const statusFilter = $('jobStatusFilter') ? $('jobStatusFilter').value : 'all';
  const jobs = STATE.jobs.filter((job) => {
    const name = (job.label || job.name || '').toLowerCase();
    const matchQuery = !query || name.includes(query) || (job.file_id || '').toLowerCase().includes(query);
    const matchStatus = statusFilter === 'all' || job.status === statusFilter;
    return matchQuery && matchStatus;
  });

  if ($('tasksDesc')) {
    $('tasksDesc').textContent = `${STATE.jobs.length} tugas ditemukan. Klik Buka untuk detail.`;
  }

  if (!jobs.length) {
    list.innerHTML = STATE.jobs.length
      ? '<p class="muted">Tidak ada tugas yang cocok dengan pencarian atau filter ini.</p>'
      : '<p class="muted">Belum ada tugas. Klik Buat Tugas Baru untuk menambah tautan PDF.</p>';
    return;
  }

  list.innerHTML = jobs.map((job) => {
    const display = job.label || job.name || job.id;
    const summary = confidenceSummary(job);
    const actions = [`<button type="button" class="btn btn-tonal btn-sm" onclick="event.stopPropagation(); openJob('${esc(job.id)}')">Buka</button>`];
    if (job.status === 'review') {
      actions.push(`<button type="button" class="btn btn-filled btn-sm" onclick="event.stopPropagation(); saveJobResult('${esc(job.id)}')">Simpan</button>`);
    } else if (job.status === 'completed') {
      actions.push(`<button type="button" class="btn btn-tonal btn-sm" onclick="event.stopPropagation(); previewJobById('${esc(job.id)}')">Preview</button>`);
    } else if (['failed', 'cancelled'].includes(job.status)) {
      actions.push(`<button type="button" class="btn btn-tonal btn-sm" onclick="event.stopPropagation(); retryJobById('${esc(job.id)}')">Ulangi</button>`);
    }

    return `<div class="job-row" onclick="openJob('${esc(job.id)}')">
      <span class="job-row-main">
        <span class="job-row-title">${esc(display)}</span>
        <span class="job-row-meta ${job.status === 'failed' ? 'row-error' : ''}">${esc(summary)}</span>
      </span>
      <span class="status-chip ${esc(job.status)}">${esc(job.status)}</span>
      <span class="job-row-progress">
        <span class="job-progress-track"><span class="job-progress-fill" style="display:block;width:${Number(job.progress || 0)}%"></span></span>
        <span class="job-row-meta">${Number(job.progress || 0)}%</span>
      </span>
      <span class="job-row-actions">${actions.join('')}</span>
    </div>`;
  }).join('');
}

function confidenceSummary(job) {
  if (job.status === 'failed') {
    return `Gagal: ${job.error || job.stage_detail || job.stage || ''}`;
  }
  if (job.status === 'cancelled') {
    return `Dibatalkan: ${job.stage_detail || 'proses dihentikan'}`;
  }
  const result = job.result || {};
  const ocr = job.ocr_meta || {};
  if (!result.confidence_score) return job.stage_detail || job.stage || '';
  const percent = Math.round(Number(result.confidence_score) * 100);
  return `Skor Keyakinan: ${percent}% · ${Number(ocr.total_pages || 0)} halaman · ${Number(ocr.scan_pages || 0)} halaman scan`;
}

async function saveJobResult(jobId) {
  if (!confirm('Simpan hasil ekstraksi ini ke XLSX sekarang?')) return;
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/save-result`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan hasil ekstraksi.');
    showAlert('globalAlert', `Tersimpan di database. Berkas ${data.no_berkas} (${data.item_count} item) akan ditulis ke XLSX pada baris ${data.first_row}-${data.last_row}.`, 'success');
    await loadJobs();
    renderDashboard();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function previewJobById(jobId) {
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat tugas.');
    STATE.currentJobId = jobId;
    STATE.currentJob = data.job;
    previewCompletedJob();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function retryJobById(jobId) {
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/retry`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal mengulang tugas.');
    await loadJobs();
    renderDashboard();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

function stopJobPolling() {
  if (STATE.jobPollTimer) {
    clearInterval(STATE.jobPollTimer);
    STATE.jobPollTimer = null;
  }
}

function closeJobDetail() {
  STATE.currentJobId = '';
  STATE.currentJob = null;
  stopJobPolling();
  switchView('tasksView');
}

function startJobPolling() {
  if (!STATE.useFallbackPolling) return;
  stopJobPolling();
  STATE.jobPollTimer = setInterval(refreshAllLive, 5000);
}

function initLiveStream() {
  if (typeof EventSource === 'undefined') {
    enableFallbackPolling();
    return;
  }
  try {
    const stream = new EventSource('/api/stream');
    STATE.stream = stream;
    stream.addEventListener('job', (event) => {
      STATE.streamErrors = 0;
      let message;
      try {
        message = JSON.parse(event.data);
      } catch (err) {
        return;
      }
      handleStreamEvent(message);
    });
    stream.onopen = () => { STATE.streamErrors = 0; };
    stream.onerror = () => {
      STATE.streamErrors += 1;
      if (STATE.streamErrors >= 3) enableFallbackPolling();
    };
  } catch (err) {
    enableFallbackPolling();
  }
}

function enableFallbackPolling() {
  if (STATE.useFallbackPolling) return;
  STATE.useFallbackPolling = true;
  startJobPolling();
}

function handleStreamEvent(message) {
  const type = String(message.type || '');
  if (document.hidden) {
    STATE.pendingUpdate = true;
    return;
  }

  if (message.job_id && message.job_id === STATE.currentJobId) {
    refreshCurrentJob(true);
  }
  if (type === 'job.deleted' && message.job_id === STATE.currentJobId) {
    closeJobDetail();
  }

  scheduleLiveRefresh();
}

function scheduleLiveRefresh() {
  if (STATE.refreshTimer) clearTimeout(STATE.refreshTimer);
  STATE.refreshTimer = setTimeout(() => {
    STATE.refreshTimer = null;
    refreshAllLive();
  }, 200);
}

async function refreshAllLive() {
  await Promise.all([loadJobs(), loadOutputState(), refreshCurrentJob(true)]);
}

async function loadOutputState() {
  try {
    const res = await fetch('/api/init');
    const data = await res.json();
    if (!res.ok) return;
    STATE.outputState = data.state;
    renderOutputState(STATE.outputState);
  } catch (err) {
    // Biarkan data lama tampil bila gagal dimuat.
  }
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  if (STATE.pendingUpdate) {
    STATE.pendingUpdate = false;
    refreshAllLive();
  }
});

async function openJob(jobId, skipHash) {
  STATE.currentJobId = jobId;
  switchView('detailView', skipHash);
  if (!skipHash && window.location.hash !== `#tugas/${jobId}`) {
    window.location.hash = `tugas/${jobId}`;
  }
  await refreshCurrentJob(false);
}

async function refreshCurrentJob(silent) {
  const jobId = STATE.currentJobId;
  if (!jobId) return;
  if (!silent) {
    $('jobEvents').innerHTML = '<li class="text-muted">Memuat riwayat progres...</li>';
  }
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat tugas.');
    STATE.currentJob = data.job;
    renderJobDetail(data.job);
    if (!silent) window.scrollTo({ top: 0, behavior: 'smooth' });
  } catch (err) {
    if (!silent) showAlert('globalAlert', err.message, 'error');
  }
}

function renderJobDetail(job) {
  $('jobDetailTitle').textContent = job.label || job.name || job.id;
  $('jobLabelInput').value = job.label || '';
  $('jobStatusChip').className = `status-chip ${esc(job.status)}`;
  $('jobStatusChip').textContent = job.status;
  $('jobProgressFill').style.width = `${Number(job.progress || 0)}%`;
  $('jobProgressBar').setAttribute('aria-valuenow', String(Number(job.progress || 0)));
  $('jobProgressLabel').textContent = `${Number(job.progress || 0)}%`;
  $('jobStageLabel').textContent = job.stage_detail || job.stage;

  const errorBox = $('jobErrorBox');
  if (job.error) {
    errorBox.textContent = job.error;
    errorBox.classList.remove('hidden');
  } else {
    errorBox.classList.add('hidden');
  }

  $('jobCancelBtn').classList.toggle('hidden', !ACTIVE_JOB_STATUSES.includes(job.status));
  $('jobRetryBtn').classList.toggle('hidden', !['failed', 'cancelled', 'completed'].includes(job.status));
  $('jobReviewBtn').classList.toggle('hidden', job.status !== 'review');
  $('jobPreviewBtn').classList.toggle('hidden', job.status !== 'completed');

  renderWorkflowGraph(job);
  renderJobAiInfo(job);
  renderJobEvents(job.events || []);

  if (ACTIVE_JOB_STATUSES.includes(job.status)) {
    startJobPolling();
  } else {
    stopJobPolling();
  }
  renderJobsList();
}

function renderWorkflowGraph(job) {
  const host = $('workflowGraph');
  if (!host) return;
  const stageIndex = JOB_STAGES.findIndex((s) => s.key === job.stage);
  const isTerminal = ['completed', 'failed', 'cancelled'].includes(job.status);

  const nodeState = (stageKey) => {
    const idx = JOB_STAGES.findIndex((s) => s.key === stageKey);
    if (job.status === 'completed') return 'done';
    if (idx === stageIndex) {
      return ['failed', 'cancelled'].includes(job.status) ? 'failed' : 'active';
    }
    if (idx < stageIndex) return 'done';
    return 'pending';
  };

  const html = JOB_STAGES.map((stage, idx) => {
    const state = stage.key === 'input' ? 'done' : nodeState(stage.key);
    const detail = stage.key === job.stage && !isTerminal ? job.stage_detail : '';
    const node = `<div class="wf-node ${state}" title="${esc(detail || stage.title)}">
      <strong>${esc(stage.title)}</strong>
      <small>${esc(detail || (state === 'done' ? 'selesai' : state === 'active' ? 'berjalan' : state === 'failed' ? 'gagal' : 'menunggu'))}</small>
    </div>`;
    if (idx === JOB_STAGES.length - 1) return node;
    const nextState = nodeState(JOB_STAGES[idx + 1].key);
    return `${node}<div class="wf-link ${nextState}" aria-hidden="true">&#8594;</div>`;
  }).join('');

  host.innerHTML = html;
}

function renderJobEvents(events) {
  const host = $('jobEvents');
  if (!host) return;
  if (!events.length) {
    host.innerHTML = '<li class="text-muted">Belum ada catatan progres.</li>';
    return;
  }
  host.innerHTML = [...events].reverse().map((event) => {
    const time = new Date(event.created_at * 1000).toLocaleTimeString('id-ID');
    return `<li>
      <span class="event-time">${esc(time)}</span>
      <span class="event-stage">${esc(event.stage)}</span>
      <span>${esc(event.detail)}</span>
    </li>`;
  }).join('');
}

async function cancelCurrentJob() {
  if (!STATE.currentJobId) return;
  if (!confirm('Batalkan tugas ini?')) return;
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(STATE.currentJobId)}/cancel`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal membatalkan tugas.');
    await refreshCurrentJob(false);
    await loadJobs();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function retryCurrentJob() {
  if (!STATE.currentJobId) return;
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(STATE.currentJobId)}/retry`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal mengulang tugas.');
    await refreshCurrentJob(false);
    await loadJobs();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function deleteCurrentJob() {
  if (!STATE.currentJobId) return;
  if (!confirm('Hapus tugas ini dari daftar?')) return;
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(STATE.currentJobId)}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menghapus tugas.');
    closeJobDetail();
    await loadJobs();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

async function saveCurrentJobLabel() {
  if (!STATE.currentJobId) return;
  const label = $('jobLabelInput').value.trim();
  try {
    const res = await fetch(`/api/jobs/${encodeURIComponent(STATE.currentJobId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ label }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan label.');
    await loadJobs();
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

function prepareReviewView(preview) {
  const job = STATE.currentJob;
  if (!job || !job.result) {
    const mobileBar = $('reviewMobileBar');
    if (mobileBar) mobileBar.classList.add('hidden');
    showAlert('globalAlert', 'Hasil ekstraksi belum tersedia.', 'error');
    return false;
  }
  STATE.previewMode = preview;
  populateReviewFromAgent({
    result: job.result,
    ocr_meta: job.ocr_meta || {},
    drive_url: job.drive_url || '',
  });
  if ($('reviewJobLabel')) {
    $('reviewJobLabel').textContent = job.label || job.name || 'Review Dokumen';
  }
  hideAlert('saveAlert');
  $('tsvCopyBox').classList.add('hidden');
  $('ocrRawBox').classList.add('hidden');
  STATE.currentItemIndex = 0;
  $('previewNotice').classList.toggle('hidden', !preview);
  $('saveRecordBtn').classList.toggle('hidden', preview);
  const mobileBar = $('reviewMobileBar');
  if (mobileBar) mobileBar.classList.toggle('hidden', preview);
  $('reviewNavLabel').textContent = preview ? 'Preview' : 'Review';
  $('reviewBackBtn').textContent = 'Kembali ke Detail';
  $('reviewBackBtn').setAttribute('onclick', "backToJobDetail()");
  setReviewReadOnly(preview);
  switchView('reviewView');
  return true;
}

function openJobReview() {
  prepareReviewView(false);
}

function previewCompletedJob() {
  prepareReviewView(true);
}

function setReviewReadOnly(enabled) {
  document.querySelectorAll('#reviewView input, #reviewView select, #reviewView textarea').forEach((field) => {
    field.disabled = enabled;
  });
  const addItem = $('addItemBtn');
  if (addItem) addItem.classList.toggle('hidden', enabled);
  renderItemCards();
}

function backToJobDetail() {
  if (STATE.currentJobId) {
    switchView('detailView');
    window.location.hash = `tugas/${STATE.currentJobId}`;
  } else {
    switchView('tasksView');
  }
}

function backToJobs() {
  backToJobDetail();
}

function populateReviewFromAgent(data) {
  const r = data.result || {};
  const ocr = data.ocr_meta || {};
  const totalPages = Number(ocr.total_pages || r.total_pages || 0);

  const pct = Math.round((r.confidence_score || 0) * 100);
  const banner = $('confidenceBanner');
  const badge = $('confBadge');
  banner.classList.toggle('warn', Boolean(r.needs_review));
  badge.className = `status-pill ${r.needs_review ? 'warn' : 'ok'}`;
  badge.textContent = r.needs_review ? 'PERLU CEK USER' : 'KEYAKINAN TINGGI';
  $('confHeadline').textContent =
    `Skor Keyakinan: ${pct}% · ${totalPages} halaman · ${Number(ocr.scan_pages || 0)} halaman scan`;
  $('reasoningText').textContent = r.reasoning_singkat || '';

  const flagList = $('flagList');
  if (r.flag_details && r.flag_details.length) {
    flagList.innerHTML = r.flag_details.map((f) => `<li>${esc(f.message)}</li>`).join('');
  } else {
    flagList.innerHTML = '';
  }

  $('ocrRawBox').textContent = ocr.full_text || '';

  $('f_noBerkas').value = r.no_berkas || '';
  $('f_kodeKlasifikasi').value = r.kode_klasifikasi || '';
  $('f_indeks2').value = r.indeks_2 || '';
  $('f_driveUrl').value = data.drive_url || '';
  STATE.suggestedIndeks1 = r.suggested_indeks_1 || '';

  const chips = (r.suggested_codes || [])
    .map(
      (c) =>
        `<button type="button" class="chip" onclick="selectKode('${esc(c.code)}')">${esc(c.code)} · ${esc(c.fungsi || '')}</button>`
    )
    .join('');
  $('suggestedCodesRow').innerHTML = chips;

  onIndex2Input();

  STATE.currentTotalPages = totalPages;
  STATE.currentItems = (r.items || []).map((it, idx) => {
    const start = Math.max(1, Number(it.page_start || idx + 1));
    const end = Math.max(start, Number(it.page_end || start));
    return {
      ...it,
      page_start: start,
      page_end: end,
      jumlah: Math.max(1, Number(it.jumlah || end - start + 1)),
      nama_jenis_surat: it.nama_jenis_surat || labelForType(it.jenis_dokumen),
    };
  });
  if (!STATE.currentItems.length) {
    STATE.currentItems = [{
      no_item: 1,
      jenis_dokumen: 'DISPOSISI',
      nama_jenis_surat: 'Disposisi',
      page_start: 1,
      page_end: Math.max(1, totalPages),
      jumlah: Math.max(1, totalPages),
      nomor_dokumen: r.no_berkas || '',
      tanggal_iso: '',
      dari: '',
      kepada: '',
      perihal: '',
      uraian_informasi: '',
    }];
  }
  STATE.currentItems.forEach((item, idx) => {
    if (!item.uraian_informasi) item.uraian_informasi = buildItemUraian(idx);
  });
  renderItemCards();
}

function labelForType(type) {
  const found = DOC_TYPES.find((d) => d.value === String(type || '').toUpperCase());
  return found ? found.label : 'Surat';
}

function selectKode(code) {
  $('f_kodeKlasifikasi').value = code;
}

function onIndex2Input() {
  const raw = $('f_indeks2').value.trim();
  const val = raw.toLowerCase();
  const exists = STATE.indexes2.some((i) => i.index2.toLowerCase() === val);
  if (!val) {
    $('newIndex2Label').textContent = 'Pilih dari master atau tulis frasa Indeks 2 baru';
    $('f_saveNewIndex2').checked = false;
  } else if (exists) {
    $('newIndex2Label').textContent = 'Istilah sudah ada di Master Indeks 2';
    $('f_saveNewIndex2').checked = false;
  } else {
    $('newIndex2Label').textContent = `Simpan "${raw}" sebagai Indeks 2 baru ke Master`;
    $('f_saveNewIndex2').checked = true;
  }
}

function renderItemCards() {
  const container = $('itemsContainer');
  const total = STATE.currentItems.length;

  if ($('reviewItemIndex')) {
    $('reviewItemIndex').textContent = total ? `${STATE.currentItemIndex + 1} / ${total}` : '0 / 0';
  }
  if ($('prevItemBtn')) $('prevItemBtn').disabled = STATE.currentItemIndex <= 0;
  if ($('nextItemBtn')) $('nextItemBtn').disabled = STATE.currentItemIndex >= total - 1;

  if (!total) {
    container.innerHTML = '<p class="muted">Belum ada item. Klik Tambah Item.</p>';
    updatePageCountMeta();
    return;
  }

  const currentIndex = Math.max(0, Math.min(STATE.currentItemIndex, total - 1));
  STATE.currentItemIndex = currentIndex;

  container.innerHTML = STATE.currentItems
    .map((item, idx) => {
      const optionsHtml = DOC_TYPES.map(
        (dt) =>
          `<option value="${esc(dt.value)}" ${String(item.jenis_dokumen).toUpperCase() === dt.value ? 'selected' : ''}>${esc(dt.label)}</option>`
      ).join('');

      const start = Number(item.page_start || 1);
      const end = Number(item.page_end || start);
      const jumlah = Math.max(1, Number(item.jumlah || end - start + 1));

      return `
        <div class="item-card">
          <div class="item-head">
            <span class="item-badge" data-badge="${idx}">ITEM ${idx + 1} · HAL. ${start}-${end}</span>
            <div class="hstack gap-6">
              <button type="button" class="btn-outline btn-sm" onclick="regenerateSingleItemUraian(${idx})">Susun Ulang Uraian</button>
              ${STATE.currentItems.length > 1 ? `<button type="button" class="btn-outline btn-sm btn-danger" onclick="removeItem(${idx})">Hapus</button>` : ''}
            </div>
          </div>
          <div class="field-grid">
            <label class="field">
              <span>Jenis Dokumen</span>
              <select onchange="updateItemField(${idx}, 'jenis_dokumen', this.value, true)">${optionsHtml}</select>
            </label>
            <label class="field">
              <span>Nama Jenis Surat untuk Uraian</span>
              <input type="text" value="${esc(item.nama_jenis_surat || '')}" oninput="updateItemField(${idx}, 'nama_jenis_surat', this.value, true)">
            </label>
            <label class="field">
              <span>Nomor Agenda / Nomor Surat</span>
              <input type="text" value="${esc(item.nomor_dokumen || '')}" oninput="updateItemField(${idx}, 'nomor_dokumen', this.value, true)">
            </label>
            <label class="field">
              <span>Tanggal Dokumen</span>
              <input type="date" value="${esc(item.tanggal_iso || '')}" data-date="${idx}" oninput="updateItemField(${idx}, 'tanggal_iso', this.value, true)">
            </label>
            <label class="field">
              <span>Halaman Mulai</span>
              <input type="number" min="1" value="${start}" data-page-start="${idx}" oninput="updateItemPage(${idx}, 'page_start', this.value)">
            </label>
            <label class="field">
              <span>Halaman Selesai</span>
              <input type="number" min="1" value="${end}" data-page-end="${idx}" oninput="updateItemPage(${idx}, 'page_end', this.value)">
            </label>
            <label class="field">
              <span>Jumlah Halaman (Kolom J)</span>
              <input type="number" min="1" value="${jumlah}" data-jumlah="${idx}" oninput="updateItemJumlah(${idx}, this.value)">
            </label>
            <label class="field">
              <span>Dari</span>
              <input type="text" value="${esc(item.dari || '')}" oninput="updateItemField(${idx}, 'dari', this.value, true)">
            </label>
            <label class="field">
              <span>Kepada</span>
              <input type="text" value="${esc(item.kepada || '')}" oninput="updateItemField(${idx}, 'kepada', this.value, true)">
            </label>
            <label class="field full">
              <span>Perihal</span>
              <input type="text" value="${esc(item.perihal || '')}" oninput="updateItemField(${idx}, 'perihal', this.value, true)">
            </label>
            <label class="field full">
              <span>Uraian Informasi (Kolom G)</span>
              <textarea rows="2" data-uraian="${idx}" oninput="updateItemField(${idx}, 'uraian_informasi', this.value, false)">${esc(item.uraian_informasi || '')}</textarea>
            </label>
          </div>
        </div>
      `;
    })
    .filter((_, idx) => idx === currentIndex)
    .join('');

  if (STATE.previewMode) {
    container.querySelectorAll('input, select, textarea, button').forEach((field) => {
      field.disabled = true;
    });
  }

  updatePageCountMeta();
}

function nextReviewItem() {
  if (STATE.currentItemIndex >= STATE.currentItems.length - 1) return;
  STATE.currentItemIndex += 1;
  renderItemCards();
}

function prevReviewItem() {
  if (STATE.currentItemIndex <= 0) return;
  STATE.currentItemIndex -= 1;
  renderItemCards();
}

function formatIdDate(iso) {
  const p = String(iso || '').split('-').map(Number);
  if (p.length !== 3 || !p[0] || !p[1] || !p[2]) return '';
  return `${String(p[2]).padStart(2, '0')} ${MONTHS_ID[p[1] - 1]} ${p[0]}`;
}

function cleanSpaces(text) {
  return String(text || '').replace(/\s+/g, ' ').trim();
}

function buildItemUraian(idx) {
  const item = STATE.currentItems[idx];
  if (!item) return '';
  const jtype = String(item.jenis_dokumen || '').toUpperCase();
  const nomor = (item.nomor_dokumen || '').trim();
  const tgl = formatIdDate(item.tanggal_iso);
  const dari = (item.dari || '').trim();
  const kepada = (item.kepada || '').trim();
  const perihal = (item.perihal || '').trim();
  const datePart = tgl ? `Tanggal ${tgl} ` : '';

  if (jtype === 'DISPOSISI') {
    const agendaPart = nomor ? `Nomor Agenda ${nomor} ` : '';
    return cleanSpaces(`Disposisi ${agendaPart}${datePart}dari ${dari} Kepada ${kepada} Perihal ${perihal}`);
  }
  if (jtype === 'NOTA_DINAS') {
    const noPart = nomor ? `Nomor ${nomor} ` : '';
    return cleanSpaces(`Nota Dinas ${noPart}${datePart}dari ${dari} Kepada ${kepada} Perihal ${perihal}`);
  }
  if (jtype === 'SURAT_TUGAS') {
    const noPart = nomor ? `nomor ${nomor} ` : '';
    return cleanSpaces(`Surat Tugas ${noPart}tanggal ${tgl} dari ${dari} kepada Nama-nama terlampir perihal untuk melaksanakan tugas ${perihal}`);
  }
  if (jtype === 'LAMPIRAN') {
    for (let p = idx - 1; p >= 0; p--) {
      if (String(STATE.currentItems[p].jenis_dokumen).toUpperCase() !== 'LAMPIRAN') {
        const parent = STATE.currentItems[p];
        if (parent.uraian_informasi) return `Lampiran ${parent.uraian_informasi}`;
        break;
      }
    }
    return 'Lampiran';
  }

  const label = (item.nama_jenis_surat || '').trim() || labelForType(jtype);
  const noPart = nomor ? `Nomor ${nomor} ` : '';
  return cleanSpaces(`${label} ${noPart}${datePart}dari ${dari} Kepada ${kepada} Perihal ${perihal}`);
}

function updateItemField(idx, field, value, autoRebuildUraian) {
  const item = STATE.currentItems[idx];
  if (!item) return;
  item[field] = value;

  if (field === 'jenis_dokumen') {
    item.nama_jenis_surat = labelForType(value);
    item.uraian_informasi = buildItemUraian(idx);
    renderItemCards();
    return;
  }

  if (autoRebuildUraian) {
    item.uraian_informasi = buildItemUraian(idx);
    syncUraianField(idx);
    for (let next = idx + 1; next < STATE.currentItems.length; next++) {
      if (String(STATE.currentItems[next].jenis_dokumen).toUpperCase() === 'LAMPIRAN') {
        STATE.currentItems[next].tanggal_iso = item.tanggal_iso;
        STATE.currentItems[next].uraian_informasi = buildItemUraian(next);
        syncUraianField(next);
        syncDateField(next);
      } else {
        break;
      }
    }
  }
}

function syncUraianField(idx) {
  const el = document.querySelector(`[data-uraian="${idx}"]`);
  if (el) el.value = STATE.currentItems[idx].uraian_informasi || '';
}

function syncDateField(idx) {
  const el = document.querySelector(`[data-date="${idx}"]`);
  if (el) el.value = STATE.currentItems[idx].tanggal_iso || '';
}

function updateItemPage(idx, field, rawValue) {
  const item = STATE.currentItems[idx];
  if (!item) return;
  let value = Math.max(1, parseInt(rawValue, 10) || 1);
  item[field] = value;

  if (field === 'page_start' && item.page_start > item.page_end) {
    item.page_end = item.page_start;
  }
  if (field === 'page_end' && item.page_end < item.page_start) {
    item.page_start = item.page_end;
  }
  item.jumlah = Math.max(1, item.page_end - item.page_start + 1);

  syncPageInputs(idx);
  updateItemBadge(idx);
  updatePageCountMeta();
}

function updateItemJumlah(idx, rawValue) {
  const item = STATE.currentItems[idx];
  if (!item) return;
  const jumlah = Math.max(1, parseInt(rawValue, 10) || 1);
  item.jumlah = jumlah;
  item.page_end = item.page_start + jumlah - 1;
  syncPageInputs(idx);
  updateItemBadge(idx);
  updatePageCountMeta();
}

function syncPageInputs(idx) {
  const item = STATE.currentItems[idx];
  const startEl = document.querySelector(`[data-page-start="${idx}"]`);
  const endEl = document.querySelector(`[data-page-end="${idx}"]`);
  const jumlahEl = document.querySelector(`[data-jumlah="${idx}"]`);
  if (startEl) startEl.value = item.page_start;
  if (endEl) endEl.value = item.page_end;
  if (jumlahEl) jumlahEl.value = item.jumlah;
}

function updateItemBadge(idx) {
  const item = STATE.currentItems[idx];
  const el = document.querySelector(`[data-badge="${idx}"]`);
  if (!item || !el) return;
  el.textContent = `ITEM ${idx + 1} · HAL. ${item.page_start}-${item.page_end}`;
}

function updatePageCountMeta() {
  const el = $('pageCountMeta');
  if (!el) return;
  const sum = STATE.currentItems.reduce((total, item) => total + Math.max(1, Number(item.jumlah || 1)), 0);
  const total = Number(STATE.currentTotalPages || 0);
  let text = `Total halaman item: ${sum}`;
  if (total) text = `Total halaman PDF: ${total} · Total halaman item: ${sum}`;
  const mismatch = Boolean(total) && sum !== total;
  if (mismatch) text += ' · Perlu dicek';
  el.textContent = text;
  el.classList.toggle('warn', mismatch);
}

function regenerateSingleItemUraian(idx) {
  STATE.currentItems[idx].uraian_informasi = buildItemUraian(idx);
  renderItemCards();
}

function addEmptyItem() {
  const prev = STATE.currentItems[STATE.currentItems.length - 1] || {};
  const start = Math.max(1, Number(prev.page_end || 0) + 1);
  STATE.currentItems.push({
    no_item: STATE.currentItems.length + 1,
    jenis_dokumen: 'LAMPIRAN',
    nama_jenis_surat: 'Lampiran',
    page_start: start,
    page_end: start,
    jumlah: 1,
    nomor_dokumen: prev.nomor_dokumen || '',
    tanggal_iso: prev.tanggal_iso || '',
    dari: prev.dari || '',
    kepada: prev.kepada || '',
    perihal: prev.perihal || '',
    uraian_informasi: '',
  });
  const idx = STATE.currentItems.length - 1;
  STATE.currentItems[idx].uraian_informasi = buildItemUraian(idx);
  STATE.currentItemIndex = idx;
  renderItemCards();
}

function removeItem(idx) {
  STATE.currentItems.splice(idx, 1);
  STATE.currentItems.forEach((item, i) => { item.no_item = i + 1; });
  STATE.currentItemIndex = Math.max(0, Math.min(STATE.currentItemIndex, STATE.currentItems.length - 1));
  renderItemCards();
}

function showSaveError(message) {
  showAlert('saveAlert', message, 'error');
  const el = $('saveAlert');
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

async function saveRecordToXlsx() {
  if (STATE.previewMode) return;
  hideAlert('saveAlert');
  const noBerkas = $('f_noBerkas').value.trim().toUpperCase();
  const kode = $('f_kodeKlasifikasi').value.trim().toUpperCase();

  if (!noBerkas || !/^[0-9]+[A-Z]?$/.test(noBerkas)) {
    showSaveError('No. Berkas wajib angka atau angka dengan satu huruf, mis. 312 atau 312A.');
    return;
  }
  if (!kode) {
    showSaveError('Kode klasifikasi wajib diisi.');
    return;
  }
  if (!STATE.currentItems.length) {
    showSaveError('Minimal harus ada 1 item dokumen.');
    return;
  }
  for (let i = 0; i < STATE.currentItems.length; i++) {
    const item = STATE.currentItems[i];
    if (!item.tanggal_iso) {
      showSaveError(`Tanggal item ke-${i + 1} belum diisi.`);
      return;
    }
    if (!item.uraian_informasi) item.uraian_informasi = buildItemUraian(i);
    if (!item.uraian_informasi) {
      showSaveError(`Uraian item ke-${i + 1} belum diisi.`);
      return;
    }
  }

  const saveButtons = [...document.querySelectorAll('[data-save-record]')];
  saveButtons.forEach((button) => { button.disabled = true; });

  const payload = {
    no_berkas: noBerkas,
    kode_klasifikasi: kode,
    indeks_2: $('f_indeks2').value.trim(),
    suggested_indeks_1: STATE.suggestedIndeks1 || '',
    save_new_index2: $('f_saveNewIndex2').checked,
    tingkat_perkembangan: $('f_development').value,
    unit_pengolah: $('f_unit').value,
    lokasi_simpan: $('f_location').value.trim(),
    no_rak: $('f_rack').value.trim(),
    no_box: $('f_box').value.trim(),
    no_folder: $('f_folder').value.trim(),
    drive_url: $('f_driveUrl').value.trim(),
    row_override: $('f_rowOverride').value ? Number($('f_rowOverride').value) : null,
    items: STATE.currentItems.map((it, i) => ({
      no_item: i + 1,
      jenis_dokumen: String(it.jenis_dokumen || '').toUpperCase(),
      nama_jenis_surat: it.nama_jenis_surat || '',
      page_start: Number(it.page_start || 1),
      page_end: Number(it.page_end || 1),
      jumlah: Math.max(1, Number(it.jumlah || 1)),
      nomor_dokumen: it.nomor_dokumen || '',
      tanggal_iso: it.tanggal_iso || '',
      dari: it.dari || '',
      kepada: it.kepada || '',
      perihal: it.perihal || '',
      uraian_informasi: it.uraian_informasi || buildItemUraian(i),
    })),
  };

  try {
    const url = STATE.currentJobId
      ? `/api/jobs/${encodeURIComponent(STATE.currentJobId)}/save`
      : '/api/save-record';
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan ke file XLSX.');

    STATE.outputState = data.state;
    if (data.indexes2) {
      STATE.indexes2 = data.indexes2;
      refreshIndex2Datalist();
    }
    renderOutputState(STATE.outputState);

    if (data.job) {
      STATE.currentJob = data.job;
      await loadJobs();
      renderJobDetail(data.job);
    }

    const extraMsg = [];
    if (data.index2_added_master) {
      extraMsg.push('Indeks 2 baru ditambahkan ke Master dan database.');
    } else if (data.index2_in_master) {
      extraMsg.push('Indeks 2 sudah ada di Master.');
    } else if (data.index2_added_db) {
      extraMsg.push('Indeks 2 baru dicatat di database, tetapi tidak tertulis ke Master.');
    }
    if (data.index2_master_error) {
      extraMsg.push(`Master: ${data.index2_master_error}`);
    }
    if (data.row_override_ignored) {
      extraMsg.push('Baris mulai diabaikan; data disimpan berurutan di database.');
    }
    showAlert(
      'saveAlert',
      `Tersimpan di database. Berkas ${data.no_berkas} (${data.item_count} item) akan ditulis ke XLSX pada baris ${data.first_row}-${data.last_row}.${extraMsg.length ? ' ' + extraMsg.join(' ') : ''}`,
      'success'
    );

    $('lastTsvArea').value = data.tsv_clipboard || '';
    $('tsvCopyBox').classList.remove('hidden');
    $('tsvCopyBox').scrollIntoView({ block: 'nearest' });
  } catch (err) {
    showSaveError(err.message);
  } finally {
    saveButtons.forEach((button) => { button.disabled = false; });
  }
}

async function copyLastTsv() {
  const text = $('lastTsvArea').value;
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
  } catch (err) {
    const area = $('lastTsvArea');
    area.select();
    document.execCommand('copy');
  }
  showAlert('saveAlert', 'Baris TSV berhasil disalin. Paste di Google Sheets Master DIB.', 'success');
}

function openBuildModal(title, message) {
  $('buildModalTitle').textContent = title;
  $('buildModalMessage').textContent = message;
  $('buildModal').classList.remove('hidden');
}

function closeBuildModal() {
  $('buildModal').classList.add('hidden');
}

function closeTsvModal() {
  $('tsvModal').classList.add('hidden');
  hideAlert('tsvModalAlert');
  const fromInput = $('tsvRowFrom');
  const toInput = $('tsvRowTo');
  if (fromInput) fromInput.value = '';
  if (toInput) toInput.value = '';
}

async function waitForLoading(started) {
  const remaining = 300 - (performance.now() - started);
  if (remaining > 0) await new Promise((resolve) => setTimeout(resolve, remaining));
}

async function downloadXlsx() {
  const started = performance.now();
  openBuildModal('Membangun XLSX', 'Menyusun baris dari database sesuai template Master DIB...');
  try {
    const res = await fetch('/api/download-xlsx');
    if (!res.ok) {
      let detail = 'Gagal membangun XLSX.';
      try {
        const data = await res.json();
        detail = data.detail || detail;
      } catch (_) {
        // Respons bukan JSON, pakai pesan default.
      }
      throw new Error(detail);
    }
    const blob = await res.blob();
    await waitForLoading(started);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'hasil_input_dib.xlsx';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  } finally {
    closeBuildModal();
  }
}

function renderTsvSeparator() {
  const semi = $('tsvSepSemicolon');
  const comma = $('tsvSepComma');
  if (!semi || !comma) return;
  const isSemi = STATE.tsvSeparator !== 'comma';
  semi.classList.toggle('active', isSemi);
  comma.classList.toggle('active', !isSemi);
  semi.setAttribute('aria-pressed', String(isSemi));
  comma.setAttribute('aria-pressed', String(!isSemi));
}

function setTsvSeparator(value) {
  if (STATE.tsvSeparator === value) return;
  STATE.tsvSeparator = value;
  renderTsvSeparator();
  buildSavedTsv();
}

async function buildSavedTsv() {
  const total = (STATE.outputState && STATE.outputState.total_saved_rows) || 0;

  // Isi hint dan placeholder sebelum modal terbuka
  const hint = $('tsvRangeHint');
  if (hint) hint.textContent = `Kosongkan untuk menyalin semua baris (total ${total} baris).`;
  const fromInput = $('tsvRowFrom');
  const toInput = $('tsvRowTo');
  if (fromInput) { fromInput.max = total; fromInput.placeholder = `1 (awal)`; fromInput.value = ''; }
  if (toInput) { toInput.max = total; toInput.placeholder = `${total} (akhir)`; toInput.value = ''; }

  await fetchAndRenderTsv();
}

async function applyTsvRange() {
  const total = (STATE.outputState && STATE.outputState.total_saved_rows) || 0;
  const hint = $('tsvRangeHint');
  if (hint) hint.textContent = `Kosongkan untuk menyalin semua baris (total ${total} baris).`;
  await fetchAndRenderTsv();
}

async function fetchAndRenderTsv() {
  const started = performance.now();
  const separator = STATE.tsvSeparator || 'semicolon';
  const total = (STATE.outputState && STATE.outputState.total_saved_rows) || 0;
  const fromInput = $('tsvRowFrom');
  const toInput = $('tsvRowTo');

  const rowFrom = fromInput && fromInput.value.trim() !== '' ? parseInt(fromInput.value, 10) : null;
  const rowTo = toInput && toInput.value.trim() !== '' ? parseInt(toInput.value, 10) : null;

  // Validasi range
  if (rowFrom !== null && (isNaN(rowFrom) || rowFrom < 1)) {
    showAlert('tsvModalAlert', '"Dari baris" harus berupa angka mulai 1.', 'error');
    return;
  }
  if (rowTo !== null && (isNaN(rowTo) || rowTo < 1)) {
    showAlert('tsvModalAlert', '"Sampai baris" harus berupa angka mulai 1.', 'error');
    return;
  }
  if (rowFrom !== null && rowTo !== null && rowFrom > rowTo) {
    showAlert('tsvModalAlert', '"Dari baris" tidak boleh lebih besar dari "Sampai baris".', 'error');
    return;
  }

  openBuildModal('Menyusun TSV', 'Mengambil baris tersimpan dan menambahkan rumus MID/VLOOKUP...');
  try {
    let url = `/api/build-tsv?separator=${encodeURIComponent(separator)}`;
    if (rowFrom !== null) url += `&row_from=${rowFrom}`;
    if (rowTo !== null) url += `&row_to=${rowTo}`;
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal membangun TSV.');
    await waitForLoading(started);
    $('tsvModalArea').value = data.tsv || '';
    const label = separator === 'comma' ? 'koma (,)' : 'titik koma (;)';
    let rangePart = '';
    if (rowFrom !== null || rowTo !== null) {
      rangePart = ` · baris ${rowFrom || 1}–${rowTo || total}`;
    }
    $('tsvModalMeta').textContent = `${data.row_count || 0} baris · 20 kolom · pemisah ${label}${rangePart} · rumus MID/VLOOKUP disertakan.`;
    renderTsvSeparator();
    hideAlert('tsvModalAlert');
    $('tsvModal').classList.remove('hidden');
    setTimeout(() => $('tsvModalArea').focus(), 50);
  } catch (err) {
    showAlert('tsvModalAlert', err.message, 'error');
  } finally {
    closeBuildModal();
  }
}

async function copySavedTsv() {
  const text = $('tsvModalArea').value;
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
  } catch (err) {
    const area = $('tsvModalArea');
    area.select();
    document.execCommand('copy');
  }
  showAlert('tsvModalAlert', 'TSV berhasil disalin. Paste di spreadsheet mulai kolom A.', 'success');
}

async function resetOutputXlsx() {
  if (!confirm('Kosongkan file hasil_input_dib.xlsx? Baris tersimpan di database dan data tugas tidak dihapus.')) return;
  try {
    const res = await fetch('/api/reset-xlsx', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal reset output.');
    STATE.outputState = data.state;
    renderOutputState(STATE.outputState);
    showAlert('globalAlert', 'File output dikosongkan. Baris tersimpan di database tetap ada.', 'success');
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

function toggleOcrRaw() {
  $('ocrRawBox').classList.toggle('hidden');
}

function applyDefaultsToReviewForm(s) {
  $('f_development').value = s.default_development || 'Copy';
  setSelectValue($('f_unit'), s.default_unit || 'Kasubbag TU');
  $('f_location').value = s.default_location || 'Ruang Subbag TU';
  $('f_rack').value = s.default_rack || '1';
  $('providerBadge').textContent = String(s.llm_provider || 'gemini').toUpperCase();
}

function setSelectValue(el, value) {
  if (!el) return;
  const exists = Array.from(el.options).some((opt) => opt.value === value);
  el.value = exists ? value : (el.options[0] ? el.options[0].value : '');
}

function populateSettingsForm(s) {
  $('s_dispFrom').value = s.default_disposition_from || 'Kepala TVRI Stasiun Jawa Tengah';
  $('s_dispTo').value = s.default_disposition_to || 'Kepala Sub Bagian Tata Usaha';
  $('s_development').value = s.default_development || 'Copy';
  setSelectValue($('s_unit'), s.default_unit || 'Kasubbag TU');
  $('s_location').value = s.default_location || 'Ruang Subbag TU';
  $('s_rack').value = s.default_rack || '1';
}

function collectSettingsFromForm() {
  return {
    default_disposition_from: $('s_dispFrom').value.trim(),
    default_disposition_to: $('s_dispTo').value.trim(),
    default_development: $('s_development').value,
    default_unit: $('s_unit').value,
    default_location: $('s_location').value.trim(),
    default_rack: $('s_rack').value.trim(),
  };
}

async function saveAppSettings() {
  hideAlert('settingsAlert');
  const payload = collectSettingsFromForm();
  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan pengaturan.');
    STATE.settings = data.settings;
    applyDefaultsToReviewForm(STATE.settings);
    showAlert('settingsAlert', 'Pengaturan berhasil disimpan.', 'success');
  } catch (err) {
    showAlert('settingsAlert', err.message, 'error');
  }
}

function renderSkill(skill) {
  STATE.skill = skill || {};
  const content = $('skillContent');
  if (content) content.value = STATE.skill.content || '';
  updateSkillMeta();
  const description = $('skillDescription');
  if (description) {
    description.textContent = STATE.skill.description
      || 'Skill ekstraksi arsip TVRI. Perubahan berlaku untuk tugas baru.';
  }
}

function updateSkillMeta() {
  const meta = $('skillMeta');
  if (!meta) return;
  const editor = $('skillContent');
  const dirty = editor && editor.value !== (STATE.skill.content || '');
  const sizeKb = Number(STATE.skill.size || 0) / 1000;
  meta.textContent = `${dirty ? 'Belum disimpan' : 'Tersimpan'} · ${sizeKb.toFixed(1)} KB · ${STATE.skill.updated_at || '-'}`;
}

async function loadSkill() {
  hideAlert('skillAlert');
  try {
    const res = await fetch('/api/skill');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat skill.');
    renderSkill(data.skill || {});
  } catch (err) {
    showAlert('skillAlert', err.message, 'error');
  }
}

async function saveSkill() {
  hideAlert('skillAlert');
  const editor = $('skillContent');
  if (!editor) return;
  try {
    const res = await fetch('/api/skill', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: editor.value }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan skill.');
    renderSkill(data.skill || {});
    showAlert('skillAlert', 'Skill berhasil disimpan. Tugas baru akan memakai prompt ini.', 'success');
  } catch (err) {
    showAlert('skillAlert', err.message, 'error');
  }
}

async function resetSkill() {
  hideAlert('skillAlert');
  if (!window.confirm('Kembalikan skill ke versi bawaan? Perubahan saat ini akan hilang.')) return;
  try {
    const res = await fetch('/api/skill/reset', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal mengembalikan skill.');
    renderSkill(data.skill || {});
    showAlert('skillAlert', 'Skill dikembalikan ke versi bawaan.', 'success');
  } catch (err) {
    showAlert('skillAlert', err.message, 'error');
  }
}

function renderTelegramSettings(telegram) {
  if (!$('tg_enabled')) return;
  const data = telegram || {};
  STATE.telegram = data;
  $('tg_enabled').checked = !!data.enabled;
  $('tg_chatId').value = data.chat_id || '';
  $('tg_notifyFinished').checked = data.notify_finished !== false;
  $('tg_notifyFailed').checked = data.notify_failed !== false;
  $('tg_token').value = '';

  const hint = $('tgTokenHint');
  if (data.token_configured) {
    hint.textContent = `Tersimpan (••••${data.token_suffix || ''}) — kosongkan jika tidak diubah.`;
  } else {
    hint.textContent = 'Belum ada token tersimpan.';
  }
  const status = $('telegramSummaryStatus');
  if (status) status.textContent = data.enabled ? 'Aktif' : 'Nonaktif';
}

async function saveTelegramSettings() {
  hideAlert('telegramAlert');
  const payload = {
    enabled: $('tg_enabled').checked,
    bot_token: $('tg_token').value.trim(),
    chat_id: $('tg_chatId').value.trim(),
    notify_finished: $('tg_notifyFinished').checked,
    notify_failed: $('tg_notifyFailed').checked,
  };
  try {
    const res = await fetch('/api/notifications/telegram', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan notifikasi Telegram.');
    renderTelegramSettings(data.telegram || {});
    showAlert('telegramAlert', 'Pengaturan notifikasi Telegram disimpan.', 'success');
  } catch (err) {
    showAlert('telegramAlert', err.message, 'error');
  }
}

async function testTelegram() {
  hideAlert('telegramAlert');
  const btn = $('telegramTestBtn');
  btn.disabled = true;
  try {
    const res = await fetch('/api/notifications/telegram/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        bot_token: $('tg_token').value.trim(),
        chat_id: $('tg_chatId').value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal mengirim pesan tes.');
    showAlert('telegramAlert', 'Pesan tes berhasil dikirim ke Telegram.', 'success');
  } catch (err) {
    showAlert('telegramAlert', err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

function showAlert(id, message, type) {
  const el = $(id);
  if (!el) return;
  el.textContent = message;
  el.className = `alert ${type}`;
  el.classList.remove('hidden');
}

function hideAlert(id) {
  const el = $(id);
  if (el) el.classList.add('hidden');
}

function esc(str) {
  return String(str == null ? '' : str).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

async function loadAiPool() {
  if ($('aiAccountsList')) $('aiAccountsList').innerHTML = '<p class="text-muted">Memuat daftar akun...</p>';
  if ($('aiModelsList')) $('aiModelsList').innerHTML = '<p class="text-muted">Mencari model yang tersedia...</p>';
  try {
    const [accountsRes, routingRes, statusRes] = await Promise.all([
      fetch('/api/ai/accounts'),
      fetch('/api/ai/routing'),
      fetch('/api/ai/status'),
    ]);
    const accounts = await accountsRes.json();
    const routing = await routingRes.json();
    const status = await statusRes.json();
    if (!accountsRes.ok || !routingRes.ok || !statusRes.ok) {
      throw new Error(accounts.detail || routing.detail || status.detail || 'Gagal memuat AI Pool.');
    }
    STATE.aiAccounts = accounts.accounts || [];
    STATE.aiRouting = routing.routing || null;
    STATE.aiStatus = status;
    renderAiAccounts();
    renderAiRouting();
    renderAiStatus();
    await loadAiModels();
  } catch (err) {
    showAlert('aiAccountAlert', `${err.message} Tekan Segarkan untuk mencoba lagi.`, 'error');
    if ($('aiAccountsList')) {
      $('aiAccountsList').innerHTML = '<p class="text-muted">Daftar akun tidak dapat dimuat.</p>';
    }
    if ($('aiModelsList')) {
      $('aiModelsList').innerHTML = '<p class="text-muted">Daftar model tidak dapat dimuat.</p>';
    }
  }
}

function toggleAiAccountForm() {
  const form = $('aiAccountForm');
  if (!form) return;
  form.classList.toggle('hidden');
  if (!form.classList.contains('hidden')) {
    toggleOpenaiFields();
    $('aiAliasInput').focus();
  }
}

function toggleOpenaiFields() {
  const isOpenai = $('aiProviderSelect').value === 'openai_compatible';
  $('aiBaseUrlField').classList.toggle('hidden', !isOpenai);
  $('aiModelField').classList.toggle('hidden', !isOpenai);
  $('addAiAccountBtn').textContent = isOpenai ? 'Tambah akun' : 'Tambah dan cari model';
}

function renderAiAccounts() {
  const host = $('aiAccountsList');
  if (!host) return;
  if (!STATE.aiAccounts.length) {
    host.innerHTML = '<p class="text-muted">Belum ada akun. Akun dari .env tetap dipakai sebagai fallback.</p>';
    return;
  }
  host.innerHTML = STATE.aiAccounts.map((a) => `
    <div class="ai-account-card">
      <div class="ai-account-head">
        <div>
          <strong>${esc(a.alias)}</strong>
          <span class="status-chip ${esc(a.health_status)}">${esc(a.health_status)}</span>
        </div>
        <div class="hstack gap-6">
          <button type="button" class="btn-outline btn-sm" onclick="testAiAccount(${a.id})">Tes</button>
          <button type="button" class="btn-outline btn-sm" onclick="discoverAiAccount(${a.id})">Refresh Model</button>
          <button type="button" class="btn-outline btn-sm" onclick="toggleAiAccount(${a.id}, ${!a.is_active})">${a.is_active ? 'Nonaktifkan' : 'Aktifkan'}</button>
          <button type="button" class="btn-outline btn-sm btn-danger" onclick="deleteAiAccount(${a.id})">Hapus</button>
        </div>
      </div>
      <p class="ai-account-meta">${esc(a.provider)} · key ${esc(a.key_suffix)} · prioritas ${a.priority} · ${a.model_count} model${a.provider === 'openai_compatible' ? ' · model manual' : ''}${a.in_cooldown ? ' · cooldown aktif' : ''}</p>
      <p class="ai-account-meta">Discovery: ${esc(a.discovery_status)} · Tes: ${esc(a.last_test_status || '-')}</p>
    </div>
  `).join('');
}

async function addAiAccount() {
  hideAlert('aiAccountAlert');
  const isOpenai = $('aiProviderSelect').value === 'openai_compatible';
  const payload = {
    provider: $('aiProviderSelect').value,
    alias: $('aiAliasInput').value.trim(),
    api_key: $('aiKeyInput').value.trim(),
    base_url: $('aiBaseUrlInput').value.trim(),
    model: $('aiModelInput').value.trim(),
    priority: Number($('aiPriorityInput').value || 1),
  };
  if (!isOpenai && !payload.api_key) {
    showAlert('aiAccountAlert', 'API key wajib diisi.', 'error');
    return;
  }
  if (isOpenai && !payload.base_url) {
    showAlert('aiAccountAlert', 'Base URL wajib diisi untuk OpenAI-compatible.', 'error');
    return;
  }
  if (isOpenai && !payload.model) {
    showAlert('aiAccountAlert', 'Nama model wajib diisi untuk OpenAI-compatible.', 'error');
    return;
  }
  try {
    const res = await fetch('/api/ai/accounts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menambah akun.');
    $('aiKeyInput').value = '';
    $('aiAliasInput').value = '';
    $('aiBaseUrlInput').value = '';
    $('aiModelInput').value = '';
    $('aiAccountForm').classList.add('hidden');
    const note = isOpenai ? `Model ${payload.model} disimpan manual.` : 'Model sedang dicari.';
    showAlert('aiAccountAlert', `Akun ${data.account.alias} ditambahkan. ${note}`, 'success');
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

async function testAiAccount(id) {
  try {
    const res = await fetch(`/api/ai/accounts/${id}/test`, { method: 'POST' });
    const data = await res.json();
    const r = data.result || {};
    showAlert('aiAccountAlert', r.ok ? `Tes berhasil pada model ${r.model} (${r.latency_ms} ms).` : `Tes gagal: ${r.message}`, r.ok ? 'success' : 'error');
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

async function discoverAiAccount(id) {
  try {
    const res = await fetch(`/api/ai/accounts/${id}/discover`, { method: 'POST' });
    const data = await res.json();
    const d = data.discovery || {};
    showAlert('aiAccountAlert', `Pencarian ${d.source}: ${d.discovered} model, ${d.eligible} siap dipakai.`, d.error ? 'warn' : 'success');
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

async function toggleAiAccount(id, active) {
  try {
    const res = await fetch(`/api/ai/accounts/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: active }),
    });
    if (!res.ok) {
      const data = await res.json();
      throw new Error(data.detail || 'Gagal mengubah akun.');
    }
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

async function deleteAiAccount(id) {
  if (!confirm('Hapus akun API ini?')) return;
  try {
    const res = await fetch(`/api/ai/accounts/${id}`, { method: 'DELETE' });
    if (!res.ok) {
      const data = await res.json();
      throw new Error(data.detail || 'Gagal menghapus akun.');
    }
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

async function loadAiModels() {
  if (!STATE.aiAccounts.length) {
    STATE.aiModels = [];
    renderAiModels();
    return;
  }
  try {
    const lists = await Promise.all(
      STATE.aiAccounts.map(async (a) => {
        const res = await fetch(`/api/ai/accounts/${a.id}/models`);
        const data = await res.json();
        return { account: a, models: data.models || [] };
      })
    );
    STATE.aiModels = lists;
    renderAiModels();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

function renderAiModels() {
  const host = $('aiModelsList');
  if (!host) return;
  const groups = STATE.aiModels.filter((g) => g.models.length);
  if (!groups.length) {
    host.innerHTML = '<p class="text-muted">Belum ada model. Tekan Refresh Model pada akun.</p>';
    return;
  }
  host.innerHTML = groups.map((g) => {
    const freeCount = g.models.filter((m) => m.free_tier === 'free').length;
    return `
    <details class="ai-model-group">
      <summary>${esc(g.account.alias)} <span class="text-muted">${g.models.length} model, ${freeCount} gratis</span></summary>
      <div class="ai-model-list">
        ${g.models.map((m) => `
          <div class="ai-model-row">
            <span class="ai-model-name">${esc(m.model_id)}</span>
            <span class="ai-badge ${esc(m.free_tier)}">${esc(m.free_tier)}</span>
            <span class="text-muted">${esc(m.variant)} · ${esc(m.release_channel)}</span>
            <button type="button" class="btn-outline btn-sm" onclick="toggleAiModel(${m.id}, ${!m.is_enabled})">${m.is_enabled ? 'Nonaktifkan' : 'Aktifkan'}</button>
          </div>
        `).join('')}
      </div>
    </details>
  `;
  }).join('');
}

async function toggleAiModel(id, enabled) {
  try {
    const res = await fetch(`/api/ai/models/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
    });
    if (!res.ok) {
      const data = await res.json();
      throw new Error(data.detail || 'Gagal mengubah model.');
    }
    await loadAiPool();
  } catch (err) {
    showAlert('aiAccountAlert', err.message, 'error');
  }
}

function renderAiRouting() {
  const r = STATE.aiRouting;
  if (!r) return;
  $('r_mode').value = r.mode || 'auto';
  $('r_freePolicy').value = r.free_policy || 'free_first';
  $('r_allowPaid').checked = Boolean(r.allow_paid_fallback);
  $('r_maxCandidates').value = r.max_candidates || 4;
  $('r_maxAttempts').value = r.max_attempts || 8;
  $('r_primaryProvider').value = r.primary_provider || '';
  $('r_primaryModel').value = r.primary_model || '';
  $('r_fallbackModels').value = (r.fallback_models || []).join(', ');
}

async function saveAiRouting() {
  hideAlert('routingAlert');
  const payload = {
    mode: $('r_mode').value,
    free_policy: $('r_freePolicy').value,
    allow_paid_fallback: $('r_allowPaid').checked,
    max_candidates: Number($('r_maxCandidates').value || 4),
    max_attempts: Number($('r_maxAttempts').value || 8),
    primary_provider: $('r_primaryProvider').value,
    primary_model: $('r_primaryModel').value.trim(),
    fallback_models: $('r_fallbackModels').value,
  };
  try {
    const res = await fetch('/api/ai/routing', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan routing.');
    STATE.aiRouting = data.routing;
    showAlert('routingAlert', 'Routing berhasil disimpan.', 'success');
    await loadAiPool();
  } catch (err) {
    showAlert('routingAlert', err.message, 'error');
  }
}

function renderAiStatus() {
  const box = $('aiStatusBox');
  if (!box || !STATE.aiStatus) return;
  const candidates = STATE.aiStatus.candidates || [];
  $('aiCandidateList').innerHTML = candidates.length
    ? candidates.map((c) => `<span class="chip">${esc(c.account)} · ${esc(c.model)} · ${esc(c.free_tier)}</span>`).join('')
    : '<span class="text-muted">Tidak ada kandidat aktif.</span>';
  box.classList.remove('hidden');
}

function renderJobAiInfo(job) {
  const host = $('jobAiInfo');
  if (!host) return;
  const routing = job.routing || {};
  if (!routing.status) {
    host.textContent = 'Belum ada informasi AI.';
    return;
  }
  if (routing.status === 'success') {
    let text = `AI memakai ${routing.selected_account || '?'} / ${routing.selected_model || '?'} (${routing.free_tier || '?'}), ${routing.attempt_count} percobaan.`;
    if (routing.fallback_from) text += ` Fallback dari ${routing.fallback_from}.`;
    host.textContent = text;
  } else {
    host.textContent = `AI gagal: ${routing.error || 'tidak ada kandidat'}`;
  }
}
