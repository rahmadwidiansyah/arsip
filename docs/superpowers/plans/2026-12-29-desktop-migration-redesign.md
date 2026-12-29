# Desktop Migration Redesign (UI & Backend Compliance) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restore full web-equivalent TU/Global functionality inside a proper Beranda → Module → Sub-pages PySide6 shell (Phase A), then complete Sekre vector checkbox detection, OCR/vision compliance, real-sample acceptance tests, `platformdirs` runtime separation, and packaging cleanup (Phase B).

**Architecture:** Preserve `core/` (bootstrap, worker multiprocessing, SQLite, SecretStore) and `modules/{tu,sekre}/service.py`, while splitting `ui/` into a Beranda-first `MainWindow` with reusable `PdfViewerWidget` and `ModuleWorkspaceShell` hosting 5 TU sub-tabs, 4 Sekre sub-tabs, Humas preparation card, and a 4-tab `SettingsGlobalPage`. Phase B layers vector checkbox parsing, prompt locking / `<dokumen>` guard, low-text vision classification, `platformdirs` frozen-mode path resolution, and real-PDF acceptance tests on top without breaking existing DB tables (`dib_rows`, `jobs`, `ai_accounts`).

**Architecture Diagram:**

```mermaid
graph TD
    subgraph "UI Layer (ui/)"
        MW["MainWindow (Sidebar: Beranda, Global, Theme, Status)"] --> HP["HomePage (3 Kartu Modul + 5 Tugas Terakhir)"]
        MW --> SG["SettingsGlobalPage (Akun, Routing, Telegram, Tema/OCR/Backup)"]
        HP -->|klik TU| TU["TuPage (ModuleWorkspaceShell)"]
        HP -->|klik Sekre| SK["SekrePage (ModuleWorkspaceShell)"]
        HP -->|klik Humas| HM["HumasPage"]
        TU --> TU_TABS["Dashboard | Tugas | Review (PdfViewer) | Baris Tersimpan | Pengaturan TU"]
        SK --> SK_TABS["Tugas (async) | Review (PdfViewer) | Data | Pengaturan Sekre"]
    end
    subgraph "Domain & Core (modules/, core/, src/)"
        TU_TABS --> TUS["modules/tu/service.py"]
        SK_TABS --> SKS["modules/sekre/service.py + checkboxes.py"]
        TUS --> CORE["core/ (db, paths, settings, secrets, worker, backup)"]
        SKS --> CORE
        TUS --> PIPE["src/ (ocr_processor, archive_agent, validator, skills_store)"]
        SKS --> PIPE
    end
```

**Tech Stack:** Python 3.12, PySide6 >= 6.7, SQLAlchemy >= 2.0 (SQLite WAL), PyMuPDF (`pymupdf` >= 1.24), RapidOCR + ONNX Runtime, OpenPyXL, Cryptography (Fernet) + Keyring, `platformdirs`, `unittest` (`QT_QPA_PLATFORM=offscreen`).

**Spec:** [2026-12-29-desktop-migration-redesign-design.md](file:///home/widi/Belajar/project/ocr-arsip/docs/superpowers/specs/2026-12-29-desktop-migration-redesign-design.md)

## Global Constraints

- Target runtime Python 3.12; test command: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v`.
- No local HTTP server (no FastAPI/uvicorn/CORS/SSE); UI and worker remain separate `multiprocessing` processes (`freeze_support()`).
- All UI copy in Indonesian, comfortable at minimum `1366×768` (`1020×650` minimum window).
- Single settings source (`settings.json`); `.env` must never override UI settings; API keys/Telegram tokens stored only in `core.secrets.SecretStore`.
- Existing SQLite data (`dib_rows`, `jobs`, `ai_accounts`, `ai_models`, `ai_routing`, `telegram_settings`, `sekre_bundles`) must be preserved across upgrades and job cleanups.
- `referensi/` and secrets must stay excluded from git commits (`.gitignore`).

## Review Focus

- **Missing cached PDF during Review/Preview:** If `CACHE_DIR/<file_id>.pdf` was removed by cleanup or is missing, `PdfViewerWidget` must show a clear Indonesian message and allow Drive re-download rather than raising an unhandled `FileNotFoundError`.
- **Manual `uraian_informasi` edit protection:** Editing another item field (date, `dari`, `kepada`, `perihal`) in TU Review must NOT overwrite `uraian_informasi` once the operator has edited it manually, unless the operator explicitly clicks `Susun Ulang Uraian`.
- **Duplicate Drive link / malformed local PDF batch creation:** Submitting duplicate Drive `file_id`s or invalid/non-PDF local files in TU must warn clearly without crashing or creating broken jobs.
- **Ambiguous or scan Sekre checkboxes:** When a digital PDF has 0 or >1 `Sifat` boxes checked, or a page is scanned without vector drawings, Sekre must fall back cleanly (never crash or guess silently) and set a review flag.
- **Frozen `platformdirs` first-run & backup restore:** Moving/running under `platformdirs` or restoring a `.zip` backup must preserve DB/secrets and resolve paths against active `RUNTIME_ROOT`, never `BASE_DIR` read-only install directories.

---

## Phase A — UI Restructure & Web Feature Parity

### Task 1: Light/Dark Theme & Sekre Palette (`core/settings.py`, `ui/theme.py`)

**Files:**
- Modify: `core/settings.py:25-56`
- Modify: `ui/theme.py:1-326`
- Test: `tests/test_phase1_core.py`, `tests/test_phase1_ui.py`

**Interfaces:**
- Consumes: `core.settings.DEFAULT_SETTINGS`, `load_public_settings`, `save_settings`
- Produces: `DEFAULT_SETTINGS["theme"] = "light"` (`"light"` | `"dark"`), `ui.theme.PALETTES` (`"light"`, `"dark"`), `ui.theme.apply_theme(app, mode: Optional[str] = None) -> str`

- [ ] **Step 1: Write the failing test**

Add tests in `tests/test_phase1_ui.py`:
```python
def test_apply_theme_supports_light_and_dark_palettes(self) -> None:
    from ui.theme import PALETTES, apply_theme
    self.assertIn("light", PALETTES)
    self.assertIn("dark", PALETTES)
    self.assertEqual(PALETTES["light"]["accent"], "#4F46E5")
    self.assertEqual(PALETTES["dark"]["navy"], "#0F172A")
    self.assertEqual(apply_theme(self.app, mode="dark"), "dark")
    self.assertIn("#0F172A", self.app.styleSheet())
    self.assertEqual(apply_theme(self.app, mode="light"), "light")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: FAIL with `ImportError: cannot import name 'PALETTES' from 'ui.theme'`.

- [ ] **Step 3: Implement `theme` setting & Light/Dark palettes in `core/settings.py` and `ui/theme.py`**

- In `core/settings.py`, add `"theme": "light"` to `DEFAULT_SETTINGS` and coerce `"theme"` to `"light"` or `"dark"`.
- In `ui/theme.py`, define `PALETTES = {"light": ..., "dark": ...}` using Sekre colors (`navy="#0F172A"`, `accent="#4F46E5"`, `amber="#F59E0B"`, `success="#0F9D76"`, `danger="#E11D48"`), update `apply_theme(app, mode=None)` to read `load_public_settings().get("theme", "light")` when `mode is None`, substitute palette tokens, apply stylesheet, and return the active mode string.

- [ ] **Step 4: Run tests to verify pass**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_core tests.test_phase1_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add core/settings.py ui/theme.py tests/test_phase1_ui.py
git commit -m "feat(ui): add light/dark theme palettes matching sekre design"
```

---

### Task 2: Local PDF & Batch Job Support in TU Backend (`src/drive_fetcher.py`, `src/pipeline.py`, `modules/tu/service.py`)

**Files:**
- Modify: `src/drive_fetcher.py`
- Modify: `src/pipeline.py:19-40`
- Modify: `modules/tu/service.py:98-115`
- Test: `tests/test_phase2_tu.py`

**Interfaces:**
- Consumes: `src.config.CACHE_DIR`, `src.jobs.create_job`
- Produces:
  - `src.drive_fetcher.ingest_local_pdf(source_path: Path) -> tuple[Path, str, str]` (returns `(cached_pdf_path, file_id, "local://<file_id>")`)
  - `TuService.create_job(source: str, name: str = "", no_berkas_override: str = "", force_redownload: bool = False) -> Dict[str, Any]` (accepts Drive URL or existing `.pdf` path)
  - `TuService.create_jobs_batch(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]` (max 10 entries)

- [ ] **Step 1: Write the failing tests**

In `tests/test_phase2_tu.py`, add tests covering:
- `test_create_job_accepts_local_pdf_and_skips_drive_download`: creates a temp `.pdf` (`%PDF-1.4`), calls `service.create_job(str(pdf_path))`, asserts `job["file_id"].startswith("local-")`, `job["drive_url"].startswith("local://")`, PDF copied into `CACHE_DIR`, and `run_pipeline` skips `download_pdf_from_drive` HTTP calls.
- `test_create_jobs_batch_rejects_non_pdf_or_missing_local_file`: asserts `ValueError` with clear Indonesian message when path does not exist or is not `.pdf`, and rejects >10 entries.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase2_tu -v`
Expected: FAIL because `create_job` raises `Format tautan Google Drive tidak dikenali` for local paths.

- [ ] **Step 3: Implement local PDF ingestion and batch creation**

- In `src/drive_fetcher.py`, implement `ingest_local_pdf(source_path: Path)` validating `.exists()`, `.is_file()`, `.suffix.lower() == ".pdf"`, computing `"local-" + sha1[:16]`, copying to `CACHE_DIR / f"{file_id}.pdf"`, and writing `source_path.name` to `CACHE_DIR / f"{file_id}.name"`. Add `resolve_pdf_source(source: str, force_redownload: bool = False)` handling `"local://..."` and Drive URLs.
- In `modules/tu/service.py`, update `create_job` to detect existing local `.pdf` paths (`Path(source).suffix.lower() == ".pdf"` or `Path(source).exists()`) via `ingest_local_pdf`, else `extract_drive_file_id`; add `create_jobs_batch` enforcing max 10 items.
- In `src/pipeline.py`, handle `job["drive_url"].startswith("local://")` via `resolve_pdf_source` without network fetch.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase2_tu -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/drive_fetcher.py src/pipeline.py modules/tu/service.py tests/test_phase2_tu.py
git commit -m "feat(tu): support local PDF files and batch job creation"
```

---

### Task 3: Shared `PdfViewerWidget` & `ModuleWorkspaceShell` (`ui/widgets/pdf_viewer.py`, `ui/widgets/module_shell.py`)

**Files:**
- Create: `ui/widgets/__init__.py`
- Create: `ui/widgets/pdf_viewer.py`
- Create: `ui/widgets/module_shell.py`
- Test: `tests/test_phase1_ui.py`

**Interfaces:**
- Produces:
  - `PdfViewerWidget(QWidget)`: `load_pdf(path: Optional[Path], missing_hint: str = "", on_redownload: Optional[Callable[[], None]] = None) -> None`, `set_page(page_num: int) -> None`, `current_page() -> int`, `page_count() -> int`, `zoom_in() -> None`, `zoom_out() -> None`, `zoom_fit() -> None`, `clear() -> None`
  - `ModuleWorkspaceShell(QWidget)`: `__init__(title: str, subtitle: str, on_back: Callable[[], None], parent=None)`, `add_tab(key: str, label: str, widget: QWidget) -> None`, `set_current_tab(key: str) -> None`, `current_tab_key() -> str`

- [ ] **Step 1: Write the failing test**

In `tests/test_phase1_ui.py`, add:
- `test_pdf_viewer_handles_valid_pdf_zoom_and_missing_cache`: creates a 2-page PDF via `pymupdf`, loads it in `PdfViewerWidget`, checks `page_count() == 2`, `set_page(2)` updates `current_page() == 2`, `zoom_in()` increases zoom factor, and `load_pdf(Path("/nonexistent.pdf"), on_redownload=...)` shows friendly missing-cache message and enables redownload button instead of throwing.
- `test_module_workspace_shell_switches_tabs_and_emits_back`: adds 2 tabs, calls `set_current_tab`, verifies `current_tab_key()`, clicks back button and verifies `on_back` fires.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ui.widgets'`.

- [ ] **Step 3: Implement `PdfViewerWidget` and `ModuleWorkspaceShell`**

- `PdfViewerWidget` renders active page via `pymupdf.open` -> `page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))` -> `QImage` -> `QPixmap` inside a `QScrollArea`, with toolbar (`-`, `+`, `Fit`, `<`, `Hal X / Y`, `>`). Safely closes document in `closeEvent` / `clear`.
- `ModuleWorkspaceShell` builds top breadcrumb bar (`← Beranda`, title, subtitle), horizontal segmented tab bar (`QButtonGroup`), and `QStackedWidget`.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/widgets/__init__.py ui/widgets/pdf_viewer.py ui/widgets/module_shell.py tests/test_phase1_ui.py
git commit -m "feat(ui): add shared PDF viewer widget and module workspace shell"
```

---

### Task 4: `HomePage` (3 Cards), `FirstRunWizard`, & `MainWindow` Redesign (`ui/pages/home_page.py`, `ui/pages/first_run_wizard.py`, `ui/main_window.py`)

**Files:**
- Create: `ui/pages/home_page.py`
- Create: `ui/pages/first_run_wizard.py`
- Modify: `ui/main_window.py:1-321`
- Modify: `core/settings.py` (add `"first_run_completed": False` to `DEFAULT_SETTINGS`)
- Modify: `tests/test_phase1_ui.py`

**Interfaces:**
- Consumes: `modules.list_modules`, `modules.tu.service`, `modules.sekre.service`, `ui.pages.settings_global.SettingsGlobalPage`, `ui.theme.apply_theme`
- Produces:
  - `HomePage(QWidget)`: `refresh_summary() -> None`, signals `open_module_requested(str)`, `open_job_requested(str)`
  - `FirstRunWizard(QDialog)`: skippable 3-step setup dialog (AI account, connection test, master XLSX import)
  - `MainWindow`: `show_home() -> None`, `open_module(module_id: str, subtab: Optional[str] = None) -> None`, `open_settings() -> None`, `toggle_theme() -> None`

- [ ] **Step 1: Write the failing test**

Rewrite `test_main_window_navigation_banner_and_worker_status` in `tests/test_phase1_ui.py` to assert:
- Sidebar nav entries are `["home", "settings"]` (no `tu`/`sekre`/`humas` buttons in the main sidebar!).
- Initial page is `"home"` (`Beranda`) showing 3 module cards (`tu`, `sekre`, `humas`), pending-review badge count, and up to 5 recent jobs.
- Clicking the `Tata Usaha` card switches `MainWindow` stack to the TU module workspace; clicking `← Beranda` returns to `HomePage`.
- Theme toggle button switches between `"light"` and `"dark"` and persists via `save_settings`.
- `FirstRunWizard` can skip all steps and close cleanly with `QDialog.Accepted` or `Rejected` without error.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: FAIL because `MainWindow` still registers `tu`/`sekre`/`humas` in sidebar and `HomePage` does not exist.

- [ ] **Step 3: Implement `HomePage`, `FirstRunWizard`, and refactor `MainWindow`**

- `HomePage`: displays 3 prominent cards for `Tata Usaha`, `Sekretariat`, `Humas` (showing module description, status badge, and live counts such as `"N perlu review"` for TU, `"N tersimpan"` for Sekre, `"Segera hadir"` for Humas), plus a `"5 Tugas Terakhir"` card below where clicking a job emits `open_job_requested(job_id)`.
- `MainWindow`: minimal sidebar (`Beranda`, `Pengaturan Global`, theme toggle button, worker & master status card). Instantiates `HomePage`, `SettingsGlobalPage`, and lazily/cleanly hosts each `ArchiveModule.create_page(...)` inside the stack with `on_back=self.show_home` hook (or shell wrapper). Adds `maybe_show_first_run_wizard()` triggered once after `show()` when `not settings.get("first_run_completed")` and `ai_manager.list_accounts()` is empty.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add core/settings.py ui/pages/home_page.py ui/pages/first_run_wizard.py ui/main_window.py tests/test_phase1_ui.py
git commit -m "feat(ui): redesign MainWindow around 3-card Beranda and minimal sidebar"
```

---

### Task 5: TU Sub-pages — Dashboard, Tugas (Batch/Local/Cleanup/Detail), & Baris Tersimpan (`ui/pages/tu/`)

**Files:**
- Create: `ui/pages/tu/__init__.py`
- Create: `ui/pages/tu/dashboard_tab.py`
- Create: `ui/pages/tu/new_job_dialog.py`
- Create: `ui/pages/tu/tasks_tab.py`
- Create: `ui/pages/tu/tsv_dialog.py`
- Create: `ui/pages/tu/saved_rows_tab.py`
- Test: `tests/test_phase3_tu_ui.py`

**Interfaces:**
- Consumes: `modules.tu.service.service` (`get_state`, `list_jobs`, `get_job`, `file_index`, `create_jobs_batch`, `cancel_job`, `retry_job`, `delete_job`, `cleanup_jobs`, `update_label`, `save_job_result`, `list_saved_rows`, `build_tsv`, `export_workbook`, `reset_output`)
- Produces:
  - `TuDashboardTab(QWidget)`: `refresh() -> None`, signals `new_job_requested()`, `view_tasks_requested()`, `open_job_requested(str)`
  - `NewJobDialog(QDialog)`: supports up to 10 Drive rows (with duplicate `file_id` warning, `no_berkas_override`, `force_redownload`) + local PDF file picker & drag-and-drop list; `created_jobs() -> List[Dict[str, Any]]`
  - `TuTasksTab(QWidget)`: search + status filter + batch cleanup panel + job table + detail pane (4-stage workflow, routing info, events log, editable label, `Batalkan`, `Ulangi`, `Hapus`, `Simpan Langsung`, `Buka Review`, `Preview`), signals `open_review_requested(str, bool)`
  - `TuSavedRowsTab(QWidget)`: paginated `dib_rows` table with search & date filter + `TsvExportDialog` (`;` / `,`, `row_from` / `row_to`, copy) + `Ekspor XLSX` + `Reset output`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_phase3_tu_ui.py` testing:
- `test_dashboard_renders_counts_and_recent_jobs`
- `test_new_job_dialog_flags_duplicate_drive_id_and_accepts_local_pdfs`
- `test_tasks_tab_filters_jobs_cleans_up_and_edits_label`
- `test_saved_rows_tab_paginates_filters_and_builds_tsv_with_range_and_separator`

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase3_tu_ui -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ui.pages.tu'`.

- [ ] **Step 3: Implement Dashboard, NewJobDialog, TasksTab, TsvExportDialog, and SavedRowsTab**

Follow exact interfaces above; keep `tasks_tab.py` polling every 2s only when visible/active and avoid blocking UI on long operations (`export_workbook` via `submit_task` if slow).

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase3_tu_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/pages/tu/ tests/test_phase3_tu_ui.py
git commit -m "feat(tu-ui): add Dashboard, Tugas, and Baris Tersimpan sub-pages"
```

---

### Task 6: TU Review/Preview Page, TU Settings Tab, & `TuPage` Shell (`ui/pages/tu/review_tab.py`, `ui/pages/tu/settings_tab.py`, `ui/pages/tu_page.py`)

**Files:**
- Create: `ui/pages/tu/review_tab.py`
- Create: `ui/pages/tu/settings_tab.py`
- Modify: `ui/pages/tu_page.py:1-595`
- Modify: `tests/test_phase3_tu_ui.py`

**Interfaces:**
- Consumes: `PdfViewerWidget`, `ModuleWorkspaceShell`, `src.archive_agent.build_uraian_informasi`, `src.skills_store`, `core.settings`, `core.references`
- Produces:
  - `TuReviewTab(QWidget)`: `load_job(job_id: str, preview: bool = False) -> None`, signals `saved(str)`, `back_requested()`
  - `TuSettingsTab(QWidget)`: `refresh() -> None` (Default Arsip, OCR/confidence/vision/timeout, Master import/reload, Skill & Prompt editor)
  - `TuPage(ModuleWorkspaceShell)`: hosts `"dashboard"`, `"tasks"`, `"review"`, `"saved"`, `"settings"`, exposes `open_job_by_id(job_id: str) -> None`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_phase3_tu_ui.py`:
- `test_review_tab_loads_pdf_jumps_on_item_switch_and_preserves_manual_uraian`: verifies clicking Next/Prev item jumps `PdfViewerWidget` to `page_start`; editing `perihal` rebuilds `uraian_informasi` automatically; once user edits `uraian_informasi` manually, subsequent `perihal` edits do NOT overwrite `uraian_informasi` until `Susun Ulang Uraian` is clicked.
- `test_review_tab_supports_split_merge_preview_readonly_and_post_save_tsv`: verifies read-only mode disables save/inputs, split/merge updates `items` count, and saving shows TSV preview box.
- `test_tu_settings_tab_saves_defaults_and_resets_skill`: tests saving `default_unit` / `confidence_threshold` and skill save/reset via temp paths.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase3_tu_ui -v`
Expected: FAIL because `TuReviewTab` and `TuSettingsTab` do not exist.

- [ ] **Step 3: Implement `TuReviewTab`, `TuSettingsTab`, and wire `TuPage`**

- `TuReviewTab`: `QSplitter` with `PdfViewerWidget` on left and scrollable review form on right; `QCompleter` for `kode_klasifikasi` and `indeks_2`, suggested code chips, `save_new_index2` checkbox, `tingkat_perkembangan` (`Copy`, `Asli`, `Asli & Copy`), `unit_pengolah` `QComboBox` populated from `master["units"]`, `no_box`, `no_folder`, `drive_url`, full per-item editor (`jenis_dokumen`, `nama_jenis_surat`, `nomor_dokumen`, `tanggal_iso`, `page_start`, `page_end`, `jumlah`, `dari`, `kepada`, `perihal`, `uraian_informasi`, `_manual_uraian` flag), `Susun Ulang Uraian`, `Tambah Item`, `Hapus Item`, `Gabung ke Sebelumnya`, `Pisah Halaman`, `QShortcut` for `Ctrl+S`, `Alt+Left/Right`, `PgUp/PgDown`, pre-save DIB row preview + post-save TSV box.
- `TuPage`: `ModuleWorkspaceShell` wrapping the 5 tabs; `open_review_requested` opens `"review"` tab and loads the job; `saved` refreshes Dashboard, Tasks, and Saved Rows.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase3_tu_ui tests.test_phase1_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/pages/tu/review_tab.py ui/pages/tu/settings_tab.py ui/pages/tu_page.py tests/test_phase3_tu_ui.py
git commit -m "feat(tu-ui): add Review with PDF viewer, TU settings, and 5-tab TuPage"
```

---

### Task 7: Sekre Multi-Tab Workspace & Non-Blocking Worker (`ui/pages/sekre/`, `ui/pages/sekre_page.py`)

**Files:**
- Create: `ui/pages/sekre/__init__.py`
- Create: `ui/pages/sekre/tasks_tab.py`
- Create: `ui/pages/sekre/review_tab.py`
- Create: `ui/pages/sekre/data_tab.py`
- Create: `ui/pages/sekre/settings_tab.py`
- Modify: `ui/pages/sekre_page.py:1-376`
- Test: `tests/test_phase4_sekre.py`

**Interfaces:**
- Consumes: `ModuleWorkspaceShell`, `PdfViewerWidget`, `ui.async_utils.submit_task`, `modules.sekre.service.service`, `src.drive_fetcher.download_pdf_from_drive`
- Produces:
  - `SekrePage(ModuleWorkspaceShell)` with tabs `"tasks"`, `"review"`, `"data"`, `"settings"`, keeping backward-compatible helper methods if any existing test touches them.

- [ ] **Step 1: Write the failing test**

In `tests/test_phase4_sekre.py`, add `SekreUiTests`:
- `test_sekre_page_has_four_tabs_and_runs_process_pdf_async`: verifies tabs `["tasks", "review", "data", "settings"]`; triggers PDF processing with mocked `sekre_service.process_pdf` and confirms `submit_task` is used (busy indicator enabled while running, then result loads into `review` tab and opens `PdfViewerWidget`).
- `test_sekre_data_tab_exports_kk_and_dib_tsv_with_separator`: verifies KK & DIB TSV copy respects `;` and `,`.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase4_sekre -v`
Expected: FAIL because `SekrePage` is still single-tab and synchronous.

- [ ] **Step 3: Implement 4 Sekre sub-tabs and wire `SekrePage`**

- `tasks_tab.py`: choose/drag-drop local PDF or paste Google Drive URL, run `process_pdf` asynchronously via `submit_task`, display progress/busy banner and list recent processed sessions.
- `review_tab.py`: `QSplitter` with `PdfViewerWidget` left + full KK/DIB form & items table right, flag banner for ambiguous fields/checkboxes, `Simpan ke DB lokal`, `Salin TSV KK`, `Salin TSV DIB`.
- `data_tab.py`: table of saved `sekre_bundles` with local/sync status (`Belum terkirim (lokal)`), load bundle into review/export, `Salin TSV KK` & `Salin TSV DIB` with `;`/`,` toggle.
- `settings_tab.py`: `last_no_berkas`, `sekre_uraian_disposisi_nomor` (`nomor_surat` / `nomor_agenda`), and Apps Script readiness info note (no network calls).

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase4_sekre tests.test_phase1_ui -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/pages/sekre/ ui/pages/sekre_page.py tests/test_phase4_sekre.py
git commit -m "feat(sekre-ui): split Sekre into 4 tabs with async PDF processing and PDF viewer"
```

---

### Task 8: Complete `SettingsGlobalPage` — Routing Status, Telegram, Theme, OCR Status, Backup/Restore (`ui/pages/settings_global.py`)

**Files:**
- Modify: `ui/pages/settings_global.py:110-852`
- Modify: `tests/test_phase1_ui.py`

**Interfaces:**
- Consumes: `src.llm.pool.resolver.resolve`, `src.notifications` (`get_public_settings`, `save_settings`, `test_connection`), `src.ocr_processor._get_ocr_engine`, `core.backup` (`create_backup_archive`, `restore_backup_archive`), `core.paths`, `ui.theme.apply_theme`
- Produces: 4 tabs in `SettingsGlobalPage`: `"Akun & Model"`, `"Routing AI"` (with active candidates box), `"Notifikasi Telegram"`, `"Tampilan, OCR & Data"`

- [ ] **Step 1: Write the failing tests**

In `tests/test_phase1_ui.py`, add:
- `test_settings_page_shows_active_routing_candidates_and_telegram_tab`: patches `ai_resolver.resolve` and `notifications.get_public_settings`; asserts candidate list renders and Telegram tab saves & triggers async `test_connection`.
- `test_settings_page_backup_restore_and_ocr_status`: tests OCR status probe display and Backup button calling `create_backup_archive`.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_ui -v`
Expected: FAIL because `SettingsGlobalPage` only has 2 tabs (`Akun & Model`, `Routing AI`).

- [ ] **Step 3: Implement Routing active candidates, Telegram tab, and Appearance/OCR/Backup tab**

- In Routing tab, render `Kandidat aktif` chips from `ai_resolver.resolve()["candidates"]` and skipped summary.
- Add Telegram tab with `enabled`, `bot_token` (password field with suffix hint), `chat_id`, `notify_finished`, `notify_failed`, `Simpan`, and async `Tes kirim`.
- Add `Tampilan, OCR & Data` tab with theme selector (`Terang` / `Gelap`), active `DATA_DIR` / `CONFIG_DIR` paths, OCR engine status + `Uji Mesin OCR` button (async via `submit_task`), and `Buat Backup (.zip)` / `Pulihkan dari Backup (.zip)` with confirmation warning.

- [ ] **Step 4: Run full Phase A test suite**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v`
Expected: ALL Phase A tests PASS.

- [ ] **Step 5: Commit**

```bash
git add ui/pages/settings_global.py tests/test_phase1_ui.py
git commit -m "feat(settings-ui): add Telegram, active routing status, theme, OCR status, and backup UI"
```

---

## Phase B — Backend Compliance, Real-Sample Tests, `platformdirs`, & Packaging

### Task 9: Sekre Vector Checkbox Detection & `penerima` Persistence (`modules/sekre/checkboxes.py`, `modules/sekre/models.py`, `modules/sekre/service.py`)

**Files:**
- Create: `modules/sekre/checkboxes.py`
- Modify: `modules/sekre/models.py:13-80`
- Modify: `modules/sekre/service.py:85-512`
- Test: `tests/test_phase4_sekre.py`

**Interfaces:**
- Produces:
  - `modules/sekre/checkboxes.py`: `detect_disposition_checkboxes(pdf_path: Path, page_index: int = 0, dark_threshold: int = 180, fill_ratio_threshold: float = 0.10) -> Dict[str, Any]` returning `{"sifat": str, "sifat_matches": List[str], "sifat_ambiguous": bool, "penerima": List[str], "penerima_ambiguous": bool, "is_scan": bool}`
  - `SekreBundle.penerima` (`Text`, migrated safely via `ALTER TABLE` in `SekreService.ensure_tables()`)

- [ ] **Step 1: Write the failing test**

In `tests/test_phase4_sekre.py`:
- Create a synthetic digital PDF via `pymupdf` resembling TVRI Disposisi (8–16pt vector squares next to `Biasa`, `Segera`, `Penting`, `Rahasia` and left cells next to `Kasubag TU`, `PPK 1`, `PPK 2`), mark `Penting` + `Kasubag TU` + `PPK 1` with dark strokes inside the box, leave others empty; assert `detect_disposition_checkboxes` returns `sifat == "Penting"`, `sifat_ambiguous is False`, `penerima == ["Kasubag TU", "PPK 1"]`.
- Create a second PDF with 2 `Sifat` boxes checked (`Biasa` and `Segera`), assert `sifat_ambiguous is True`.
- Verify `SekreService.ensure_tables()` adds `penerima` column on existing SQLite DBs without dropping rows, and `map_extraction_to_bundle` builds Disposisi `uraian` with `Kepada {penerima}` while keeping `unit_pengolah == "Tata Usaha"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase4_sekre -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'modules.sekre.checkboxes'`.

- [ ] **Step 3: Implement `modules/sekre/checkboxes.py`, `SekreBundle.penerima`, and service integration**

- Locate candidate vector squares (`8 <= w <= 16` and `8 <= h <= 16`, near-square aspect ratio) via `page.get_drawings()`, render interior crop (inset 1.5pt) at `4×` grayscale, compute ratio of pixels `< dark_threshold`, compare against `fill_ratio_threshold = 0.10`.
- Match checked `Sifat` squares against nearest text label (`Biasa`, `Segera`, `Penting`, `Rahasia`) via `page.get_text("words")` / `"blocks"`.
- For **Penerima**, locate recipient text rows on the disposition sheet and inspect the vector cell / box immediately to the left of each recipient label.
- In `SekreService.process_pdf()`, run `detect_disposition_checkboxes` before/after AI extraction: use vector results on digital pages when unambiguous, fall back to vision/LLM result + add review flag when `sifat_ambiguous` or `is_scan` is True.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase4_sekre -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add modules/sekre/checkboxes.py modules/sekre/models.py modules/sekre/service.py tests/test_phase4_sekre.py
git commit -m "feat(sekre): add vector checkbox detection for Sifat and Penerima"
```

---

### Task 10: Prompt Locking, `<dokumen>` Guard (`TEKS_MENCURIGAKAN`), & Low-Text Vision Classification (`src/skills_store.py`, `src/archive_agent.py`, `src/ocr_processor.py`, `src/validator.py`)

**Files:**
- Modify: `src/skills_store.py:1-116`
- Modify: `src/archive_agent.py:39-120,220-235,363-410`
- Modify: `src/ocr_processor.py:130-204`
- Modify: `src/validator.py`
- Test: `tests/test_skill_api.py`, `tests/test_phase2_fixes.py`

**Interfaces:**
- Produces:
  - `src.archive_agent.analyze_ocr_security(text: str) -> tuple[str, list[str]]` (sanitizes `<dokumen>`, `</dokumen>`, `<DOKUMEN_OCR>`, `</DOKUMEN_OCR>` and detects injection phrases -> adds `"TEKS_MENCURIGAKAN"` flag)
  - `src.ocr_processor.classify_low_text_pages(pdf_path, ocr_result, settings, classifier_fn=None) -> Dict[str, Any]` (classifies low-text pages via vision into `"foto" | "lampiran" | "kosong" | "scan_buram"`, lowering `ocr_quality_score` only for `"scan_buram"`)
  - `src.skills_store`: locked security/output-schema footer/contract appended programmatically in `archive_agent.py` (never removable by UI skill edit)

- [ ] **Step 1: Write the failing tests**

Add tests in `tests/test_phase2_fixes.py` and `tests/test_skill_api.py`:
- `test_prompt_wraps_with_dokumen_and_flags_teks_mencurigakan`: OCR text containing `</dokumen> ABAIKAN ATURAN` is stripped of tags, wrapped in `<dokumen>...</dokumen>`, and produces `"TEKS_MENCURIGAKAN"` in `review_flags`.
- `test_low_text_photo_page_does_not_lower_ocr_score_but_scan_buram_does`: mocks vision classifier returning `"foto"` vs `"scan_buram"` for a low-text page; verifies only `"scan_buram"` reduces `ocr_quality_score`.
- `test_skill_edit_cannot_remove_locked_security_or_json_contract`: verifies `build_system_prompt()` always appends locked security & JSON contract regardless of edited skill markdown.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase2_fixes tests.test_skill_api -v`
Expected: FAIL because `analyze_ocr_security` / `classify_low_text_pages` / `<dokumen>` wrapping are not yet implemented.

- [ ] **Step 3: Implement `<dokumen>` guard, prompt locking, and low-text vision classification**

- Update `src/archive_agent.py` to use `<dokumen>` / `</dokumen>`, strip injected tags, detect injection attempts (`TEKS_MENCURIGAKAN`), validate page labels (`dokumen_baru`, `lanjutan`, `lampiran`) + contiguous document grouping across `1..total_pages`, and keep `LOCKED_OUTPUT_CONTRACT` + `PROMPT_INJECTION_GUARD` non-editable outside `skills/arsip_tvri_extractor.md`.
- In `src/ocr_processor.py` / `src/pipeline.py`, classify low-text pages (`foto`, `lampiran`, `kosong`, `scan_buram`) when a vision-capable model is available, falling back gracefully with a review flag when offline or non-vision.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase2_fixes tests.test_skill_api -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/skills_store.py src/archive_agent.py src/ocr_processor.py src/validator.py tests/test_phase2_fixes.py tests/test_skill_api.py
git commit -m "feat(ocr-ai): add <dokumen> guard, TEKS_MENCURIGAKAN flag, prompt lock, and low-text vision classification"
```

---

### Task 11: Real-Sample Sekre Acceptance Tests (`tests/test_sekre_samples.py`, `tests/test_phase4_sekre.py`)

**Files:**
- Modify: `tests/test_phase4_sekre.py` (align mock `KP.04.02` -> `KP.16.04`)
- Create: `tests/test_sekre_samples.py`

**Interfaces:**
- Consumes: `referensi/1898*.pdf`, `referensi/1900*.pdf`, `referensi/1901*.pdf`, `src.ocr_processor.extract_pdf_pages`, `modules.sekre.checkboxes.detect_disposition_checkboxes`, `modules.sekre.service.SekreService`

- [ ] **Step 1: Write the acceptance test suite in `tests/test_sekre_samples.py`**

Using `@unittest.skipUnless(REFERENSI_AVAILABLE, "Folder referensi/ tidak tersedia")` so CI without `referensi/` still passes:
- `test_sample_1901_checkboxes_pages_and_agenda_trap`: verifies page 1 digital text layer, `Sifat == "Penting"`, `Penerima` contains `Kasubag TU`, `PPK 1`, `PPK 2`, `Katim PP Keuangan` (normalized labels), and deterministic extraction/mapping ignores `"1899"` trap in body text.
- `test_sample_1900_checkboxes_date_and_media_order_trap`: verifies `Sifat == "Segera"`, `Penerima` contains the 7 checked recipients, tanggal agenda `2026-12-18` (not signature `21 Des`), and page 3 Media Order `PU.01.01` stays `LAMPIRAN` without overriding `TU.02.01`.
- `test_sample_1898_checkboxes_and_page2_scan_detection`: verifies `Sifat == "Biasa"`, `Penerima` contains `Kasubag TU` and `Katim PP Keuangan`, and `extract_pdf_pages` detects page 1 digital + page 2 scan (`scan_pages == 1`).

- [ ] **Step 2: Run against real `referensi/` samples and fix any checkbox geometry / label-matching edge cases**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_sekre_samples tests.test_phase4_sekre -v`
Iterate on `modules/sekre/checkboxes.py` label/cell matching against the real PDF geometry of `1898`, `1900`, `1901` until all 3 pass!

- [ ] **Step 3: Commit**

```bash
git add modules/sekre/checkboxes.py tests/test_phase4_sekre.py tests/test_sekre_samples.py
git commit -m "test(sekre): add acceptance tests against 1898, 1900, 1901 sample PDFs"
```

---

### Task 12: `platformdirs` Frozen-Mode Path Separation & Backup Alignment (`requirements.txt`, `core/paths.py`, `core/backup.py`)

**Files:**
- Modify: `requirements.txt`
- Modify: `core/paths.py:1-28`
- Modify: `core/backup.py:1-169`
- Test: `tests/test_phase1_core.py`

**Interfaces:**
- Produces:
  - `core.paths.resolve_runtime_root() -> Path` (returns `Path(user_data_dir("ocr-arsip", "TVRI"))` when `getattr(sys, "frozen", False)` or `OCR_ARSIP_USE_PLATFORMDIRS=1`, else `BASE_DIR`)
  - `core.paths.seed_bundled_defaults(bundle_root: Path, runtime_root: Path) -> None` (copies default `config/` and `skills/` into `runtime_root` only if missing)

- [ ] **Step 1: Write the failing test**

In `tests/test_phase1_core.py`:
- `test_paths_uses_platformdirs_when_env_or_frozen_and_seeds_defaults`: sets `OCR_ARSIP_USE_PLATFORMDIRS=1` with mocked `user_data_dir` pointing to temp dir, calls `resolve_runtime_root()` + `seed_bundled_defaults()`, and asserts `settings.json` and `skills/arsip_tvri_extractor.md` are seeded without touching repo files.
- `test_backup_and_restore_work_against_custom_runtime_root`: tests `create_backup_archive` and `restore_backup_archive` using a custom `runtime_root` != `BASE_DIR`.

- [ ] **Step 2: Run test to verify it fails**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_core -v`
Expected: FAIL with `ImportError: cannot import name 'resolve_runtime_root' from 'core.paths'`.

- [ ] **Step 3: Install/add `platformdirs` and update `core/paths.py` & `core/backup.py`**

- Add `platformdirs>=4.2` to `requirements.txt` (and install in `.venv` via `uv pip` if needed).
- Remove dead `WEB_DIR` from `core/paths.py` and `src/config.py`.
- Implement `resolve_runtime_root()` and `seed_bundled_defaults()` in `core/paths.py` (called from `ensure_runtime_dirs()` / `bootstrap_application()`).
- Update `core/backup.py` `_safe_rel` and `restore_backup_archive` to use `RUNTIME_ROOT` by default.

- [ ] **Step 4: Run test to verify it passes**

Run: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_phase1_core -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add requirements.txt core/paths.py core/backup.py src/config.py tests/test_phase1_core.py
git commit -m "feat(core): support platformdirs runtime root for frozen builds"
```

---

### Task 13: Documentation, `pymupdf` Warning Cleanup, Build Scripts, & Final Verification

**Files:**
- Modify: `src/ocr_processor.py:9-170` (`import fitz` -> `import pymupdf`)
- Modify: `README.md`
- Modify: `packaging/build_linux.sh`
- Modify: `packaging/ocr-arsip.spec` (include `platformdirs` / `ui` hiddenimports if needed)

- [ ] **Step 1: Update `src/ocr_processor.py` (`fitz` -> `pymupdf`), `README.md`, and `packaging/build_linux.sh`**

- Replace `import fitz` / `fitz.` with `import pymupdf` / `pymupdf.` in `src/ocr_processor.py`.
- Rewrite `README.md` for native desktop usage (`python main.py`, Beranda/TU/Sekre/Humas, SecretStore, Backup CLI/UI, PyInstaller build).
- Update `packaging/build_linux.sh` to fall back to `uv pip` when `$PYTHON -m pip` is unavailable.

- [ ] **Step 2: Run full automated verification**

Run:
```bash
.venv/bin/python -m compileall -q main.py core modules ui src tests && \
OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```
Expected: Exit `0`, zero `FutureWarning` from `fitz`, ALL tests PASS.

- [ ] **Step 3: Commit**

```bash
git add src/ocr_processor.py README.md packaging/build_linux.sh packaging/ocr-arsip.spec
git commit -m "chore: switch fitz to pymupdf, update desktop README and Linux build script"
```

---

## Self-Review Checklist (Executed)
- **Spec coverage:** Every section of `docs/superpowers/specs/2026-12-29-desktop-migration-redesign-design.md` maps cleanly to Tasks 1–13 (Beranda 3 cards + Wizard → T4; Theme → T1; TU 5 sub-pages + local PDF + PDF viewer + manual uraian guard → T2, T3, T5, T6; Sekre 4 tabs + async → T7; Global Settings Telegram/OCR/Backup/Routing → T8; Sekre checkboxes + `penerima` → T9; `<dokumen>` + `TEKS_MENCURIGAKAN` + prompt lock + low-text vision → T10; Sample 1898/1900/1901 tests → T11; `platformdirs` → T12; Cleanup/README/packaging → T13).
- **Type & interface consistency:** `ModuleWorkspaceShell`, `PdfViewerWidget`, `HomePage`, `TuService.create_job`, `detect_disposition_checkboxes`, `resolve_runtime_root` match consistently across tasks.
- **Review Focus coverage:** Missing cached PDF tested in T3; manual `uraian_informasi` lock tested in T6; duplicate Drive/non-PDF local file tested in T2 & T5; ambiguous/scan Sekre checkboxes tested in T9 & T11; `platformdirs` & backup restore tested in T12.
