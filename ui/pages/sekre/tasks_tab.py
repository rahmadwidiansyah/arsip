"""Tab Tugas Sekre: sumber PDF, proses async, dan daftar tugas/riwayat persisten."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.sekre.service import service as sekre_service
from src import drive_fetcher
from ui.async_utils import submit_task


class SekreTasksTab(QWidget):
    """Pilih PDF/URL, proses OCR + AI di thread pool, daftar sesi + riwayat DB."""

    result_ready = Signal(dict)
    process_failed = Signal(str)
    open_bundle_requested = Signal(dict)
    sync_bundle_requested = Signal(int)
    data_changed = Signal()
    jobs_created = Signal(list)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._syncing_id: Optional[int] = None
        self._last_pdf = ""
        self._sessions: List[Dict[str, Any]] = []
        self._saved_rows: List[Dict[str, Any]] = []
        self._jobs: List[Dict[str, Any]] = []
        self.setAcceptDrops(True)
        self._build_ui()
        self.refresh()
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._poll_jobs)

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        source_frame = QFrame()
        source_frame.setProperty("card", True)
        source_layout = QVBoxLayout(source_frame)
        source_layout.setContentsMargins(20, 16, 20, 16)
        source_layout.setSpacing(12)

        source_head = QHBoxLayout()
        source_title = QLabel("Sumber dokumen PDF (Lokal / Google Drive)")
        source_title.setProperty("sectionTitle", True)
        self.new_job_btn = QPushButton("Tugas Baru")
        self.new_job_btn.setProperty("role", "primary")
        self.new_job_btn.clicked.connect(self.open_new_job_dialog)
        source_head.addWidget(source_title)
        source_head.addStretch(1)
        source_head.addWidget(self.new_job_btn)
        source_layout.addLayout(source_head)

        source_card = QHBoxLayout()
        source_card.setSpacing(8)
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Tempel tautan Google Drive atau pilih jalur PDF lokal")
        browse_btn = QPushButton("Pilih PDF")
        browse_btn.setProperty("role", "secondary")
        browse_btn.clicked.connect(self.pick_pdf)
        self.process_btn = QPushButton("Proses PDF")
        self.process_btn.setProperty("role", "primary")
        self.process_btn.clicked.connect(self.process)
        source_card.addWidget(self.source_edit, 1)
        source_card.addWidget(browse_btn)
        source_card.addWidget(self.process_btn)
        source_layout.addLayout(source_card)

        self.busy_banner = QLabel("Memproses PDF (OCR dan AI) di latar belakang")
        self.busy_banner.setProperty("busyBanner", True)
        self.busy_banner.setWordWrap(True)
        self.busy_banner.setVisible(False)
        source_layout.addWidget(self.busy_banner)

        self.status_label = QLabel("Belum ada sesi")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        source_layout.addWidget(self.status_label)
        layout.addWidget(source_frame)

        tasks_card = QFrame()
        tasks_card.setProperty("card", True)
        tasks_layout = QVBoxLayout(tasks_card)
        tasks_layout.setContentsMargins(16, 16, 16, 16)
        tasks_layout.setSpacing(12)

        head = QHBoxLayout()
        tasks_title = QLabel("Daftar tugas & riwayat")
        tasks_title.setProperty("sectionTitle", True)
        self.count_label = QLabel("0 dokumen")
        self.count_label.setProperty("helper", True)
        refresh_btn = QPushButton("Muat ulang")
        refresh_btn.setProperty("role", "secondary")
        refresh_btn.clicked.connect(self.refresh)
        head.addWidget(tasks_title)
        head.addWidget(self.count_label)
        head.addStretch(1)
        head.addWidget(refresh_btn)
        tasks_layout.addLayout(head)

        self.tasks_table = QTableWidget(0, 5)
        self.tasks_table.setHorizontalHeaderLabels(
            ["Sumber / Dokumen", "Agenda", "Hal", "Status", "Aksi"]
        )
        self.tasks_table.verticalHeader().setVisible(False)
        self.tasks_table.verticalHeader().setDefaultSectionSize(44)
        self.tasks_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tasks_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tasks_table.setAlternatingRowColors(True)
        self.tasks_table.setShowGrid(False)
        self.tasks_table.setWordWrap(False)
        self.tasks_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tasks_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        hh = self.tasks_table.horizontalHeader()
        hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 88), (3, 136), (4, 108)):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.tasks_table.setColumnWidth(col, width)
        tasks_layout.addWidget(self.tasks_table, 1)

        self.empty_label = QLabel(
            "Belum ada tugas. Pilih file PDF di atas atau tempel URL Google Drive untuk mulai memproses."
        )
        self.empty_label.setProperty("helper", True)
        self.empty_label.setWordWrap(True)
        tasks_layout.addWidget(self.empty_label)
        layout.addWidget(tasks_card, 1)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def is_busy(self) -> bool:
        return self._busy

    def status_text(self) -> str:
        return self.status_label.text()

    def session_count(self) -> int:
        return len(self._sessions)

    def queue_jobs(self) -> List[Dict[str, Any]]:
        return [dict(job) for job in self._jobs]

    def has_active_jobs(self) -> bool:
        return any(
            str(job.get("status") or "") in {"queued", "running"}
            for job in self._jobs
        )

    def open_new_job_dialog(self) -> None:
        """Buka dialog Tugas Baru bersama dengan konfigurasi modul Sekre."""
        from ui.widgets.new_job_dialog import NewJobDialog

        dialog = NewJobDialog(self, module="sekre")
        if dialog.exec():
            created = list(dialog.created_jobs())
            self.refresh()
            self.status_label.setText(f"{len(created)} tugas Sekre masuk antrean.")
            self.jobs_created.emit(created)

    def mark_agenda_saved(self, agenda_number: Any) -> None:
        """Hapus sesi sementara 'Perlu review' yang baru saja disimpan ke DB."""
        target = str(agenda_number or "").strip()
        if not target:
            return
        before = len(self._sessions)
        self._sessions = [
            item
            for item in self._sessions
            if not (item.get("kind") == "session" and str(item.get("agenda") or "") == target)
        ]
        if len(self._sessions) != before:
            self._rebuild_table()

    def refresh(self) -> None:
        """Muat ulang antrean job Sekre + riwayat bundle tersimpan dari DB lokal."""
        try:
            self._saved_rows = sekre_service.list_bundles(limit=50) or []
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat riwayat tugas: {exc}")
            self._rebuild_table()
            return
        try:
            self._jobs = sekre_service.list_jobs(limit=100, include_events=False) or []
        except Exception:  # noqa: BLE001 - kompatibel dengan layanan mock lama tanpa list_jobs
            self._jobs = []
        self._rebuild_table()
        if not self._busy and not self._sessions and not self._saved_rows and not self._jobs:
            self.status_label.setText("Belum ada sesi")

    def _poll_jobs(self) -> None:
        try:
            jobs = sekre_service.list_jobs(limit=100, include_events=False) or []
        except Exception:  # noqa: BLE001
            return
        if jobs != self._jobs:
            self._jobs = jobs
            self._rebuild_table()

    def process(self) -> None:
        """Jalankan proses_pdf di thread pool (non-blocking)."""
        source = self.source_edit.text().strip()
        if not source:
            self.status_label.setText("Isi tautan Google Drive atau pilih file PDF lokal dulu.")
            return
        if self._busy:
            return

        self._busy = True
        self._last_pdf = ""
        is_drive = source.lower().startswith("http")
        self.busy_banner.setText(
            "Mengunduh dari Google Drive & memproses OCR/AI…"
            if is_drive
            else "Memproses PDF (OCR dan AI) di latar belakang…"
        )
        self.busy_banner.setVisible(True)
        self.process_btn.setEnabled(False)
        self.status_label.setText("Memproses…")
        self._sessions = [
            item for item in self._sessions if item.get("kind") != "processing"
        ]
        self._sessions = [
            item for item in self._sessions if item.get("kind") not in {"processing", "failed"}
        ]
        self._sessions.insert(
            0,
            {
                "kind": "processing",
                "source": (f"[Drive] {source}" if is_drive else Path(source).name),
                "raw_source": source,
                "agenda": "-",
                "hal": "-",
                "status": "Diproses",
                "tone": "accent",
                "action": "Diproses",
                "btn_role": "secondary",
            },
        )
        self._rebuild_table()

        def run() -> Dict[str, Any]:
            drive_url = ""
            if is_drive:
                local, file_id, canonical_url = drive_fetcher.resolve_pdf_source(source)
                drive_url = canonical_url if str(canonical_url).startswith("http") else source
                display_name = drive_fetcher.resolve_pdf_name(file_id, drive_url)
            else:
                local = Path(source)
                display_name = local.name
            self._last_pdf = str(local)
            try:
                return sekre_service.process_pdf(
                    str(local),
                    source_name=display_name,
                    drive_url=drive_url,
                )
            except TypeError:
                # Kompatibilitas mock/test lama yang hanya menerima (path, source_name).
                return sekre_service.process_pdf(str(local), source_name=display_name)

        submit_task(
            run,
            on_success=self._on_success,
            on_error=self._on_error,
            on_finished=self._on_finished,
        )

    def pick_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih PDF", str(Path.home()), "PDF (*.pdf)"
        )
        if path:
            self.source_edit.setText(path)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _rebuild_table(self) -> None:
        self.tasks_table.setRowCount(0)
        entries: List[Dict[str, Any]] = []

        for s in self._sessions:
            if s.get("kind") == "failed":
                s = {
                    **s,
                    "action": "Ulangi",
                    "btn_role": "accentSoft",
                }
            entries.append(s)
        job_status_labels = {
            "queued": "Antre",
            "running": "Diproses",
            "review": "Perlu review",
            "completed": "Selesai",
            "failed": "Gagal",
            "cancelled": "Dibatalkan",
        }
        for job in self._jobs:
            status = str(job.get("status") or "").strip().lower()
            progress = int(job.get("progress") or 0)
            status_text = job_status_labels.get(status, status or "-")
            if status == "running":
                status_text = f"Diproses {progress}%"
            tone = {
                "queued": "neutral",
                "running": "accent",
                "review": "warn",
                "completed": "success",
                "failed": "danger",
                "cancelled": "muted",
            }.get(status, "neutral")
            if status == "review":
                action, role = "Review", "warnSoft"
            elif status == "completed":
                action, role = "Buka", "successSoft"
            elif status in {"failed", "cancelled"}:
                action, role = "Ulangi", "accentSoft"
            elif status in {"running", "queued"}:
                action, role = "Batalkan", "dangerSoft" if status == "running" else "secondary"
            else:
                action, role = "Detail", "secondary"
            result = job.get("result") or {}
            bundle_payload = job.get("review_payload") or {}
            if not isinstance(bundle_payload, dict):
                bundle_payload = {}
            agenda = (
                result.get("agenda_number")
                or bundle_payload.get("agenda_number")
                or "-"
            )
            hal = bundle_payload.get("hal") or "-"
            source_name = (
                job.get("label")
                or job.get("name")
                or job.get("file_id")
                or job.get("id")
                or "Tugas"
            )
            entries.append(
                {
                    "kind": "job",
                    "job_id": str(job.get("id") or ""),
                    "job_status": status,
                    "source": str(source_name),
                    "agenda": str(agenda),
                    "hal": str(hal),
                    "status": status_text,
                    "tone": tone,
                    "action": action,
                    "btn_role": role,
                    "progress": progress,
                }
            )
        for row in self._saved_rows:
            link = str(row.get("link_url") or "").strip()
            src_prefix = "[Drive] " if link.lower().startswith("http") else ""
            sync_status = str(row.get("sync_status") or "local")
            state = str(row.get("state") or "completed")
            if sync_status == "sent":
                status, tone, action, role = "Terkirim", "success", "Kirim ulang", "successSoft"
            elif sync_status == "failed":
                status, tone, action, role = "Gagal kirim", "danger", "Kirim", "dangerSoft"
            elif state == "review":
                status, tone, action, role = "Perlu review", "warn", "Review", "warnSoft"
            else:
                status, tone, action, role = "Selesai", "success", "Buka", "successSoft"
            entries.append(
                {
                    "kind": "saved",
                    "bundle_id": row.get("id"),
                    "source": src_prefix + str(row.get("source_name") or f"Agenda {row.get('agenda_number')}"),
                    "agenda": str(row.get("agenda_number") or "-"),
                    "hal": str(row.get("hal") or "-"),
                    "status": status,
                    "tone": tone,
                    "action": action,
                    "btn_role": role,
                    "sync_status": sync_status,
                }
            )

        for entry in entries:
            r = self.tasks_table.rowCount()
            self.tasks_table.insertRow(r)
            self.tasks_table.setItem(r, 0, QTableWidgetItem(entry["source"]))
            self.tasks_table.setItem(r, 1, QTableWidgetItem(entry["agenda"]))
            self.tasks_table.setItem(r, 2, QTableWidgetItem(entry["hal"]))

            pill_host = QWidget()
            pill_host.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            pill_lay = QHBoxLayout(pill_host)
            pill_lay.setContentsMargins(8, 0, 4, 0)
            pill = QLabel(f"●  {entry['status']}")
            pill.setObjectName("statusPill")
            pill.setProperty("tone", entry["tone"])
            pill_lay.addWidget(pill, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            pill_lay.addStretch(1)
            self.tasks_table.setItem(r, 3, QTableWidgetItem(""))
            self.tasks_table.setCellWidget(r, 3, pill_host)

            action_host = QWidget()
            action_lay = QHBoxLayout(action_host)
            action_lay.setContentsMargins(4, 4, 8, 4)
            btn = QPushButton(entry["action"])
            btn.setProperty("role", entry["btn_role"])
            btn.setFixedHeight(28)
            btn.setStyleSheet("padding: 2px 12px; font-size: 12px;")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if entry["kind"] == "processing":
                btn.setEnabled(False)
            elif entry["kind"] == "job":
                btn.setEnabled(bool(entry.get("job_id")))
            elif entry.get("sync_status") == "sent" or entry.get("sync_status") == "failed":
                btn.setEnabled(self._syncing_id != entry.get("bundle_id"))
            btn.clicked.connect(lambda _checked=False, e=entry: self._on_entry_action(e))
            action_lay.addWidget(btn)
            if entry["kind"] == "saved" and entry.get("bundle_id") is not None:
                del_btn = QPushButton("Hapus")
                del_btn.setProperty("role", "dangerSoft")
                del_btn.setFixedHeight(28)
                del_btn.setStyleSheet("padding: 2px 10px; font-size: 12px;")
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.clicked.connect(
                    lambda _checked=False, bid=entry.get("bundle_id"): self._delete_bundle(bid)
                )
                action_lay.addWidget(del_btn)
            self.tasks_table.setItem(r, 4, QTableWidgetItem(""))
            self.tasks_table.setCellWidget(r, 4, action_host)

        total = len(entries)
        self.count_label.setText(f"{total} dokumen")
        self.empty_label.setVisible(total == 0)
        self.tasks_table.setVisible(total > 0)

    def _on_entry_action(self, entry: Dict[str, Any]) -> None:
        if entry.get("kind") == "job":
            self._on_job_action(entry)
            return
        if entry.get("kind") == "failed":
            raw_source = str(entry.get("raw_source") or entry.get("source") or "").strip()
            if not raw_source:
                return
            self.source_edit.setText(raw_source)
            self.process()
            return
        if entry.get("kind") == "session":
            self.open_bundle_requested.emit(
                {
                    "bundle": entry.get("bundle") or {},
                    "pdf_path": entry.get("pdf_path") or "",
                    "flags": entry.get("flags") or [],
                }
            )
            return
        bundle_id = entry.get("bundle_id")
        if bundle_id is None:
            return
        try:
            bundle = sekre_service.get_bundle(int(bundle_id))
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat bundle: {exc}")
            return
        pdf_path = ""
        if not bundle.get("document_id"):
            link = str(bundle.get("link_url") or "").strip()
            file_id = ""
            if link.startswith("local://"):
                file_id = link[len("local://") :].strip()
            elif link.lower().startswith("http"):
                try:
                    file_id = drive_fetcher.extract_drive_file_id(link)
                except ValueError:
                    file_id = ""
            if file_id:
                cached = drive_fetcher.CACHE_DIR / f"{file_id}.pdf"
                if cached.exists():
                    pdf_path = str(cached)
        if entry.get("sync_status") == "failed":
            self.sync_bundle(int(bundle_id))
            return
        flags = []
        if str(bundle.get("state") or "") == "review":
            flags = ["Belum diverifikasi di tab Review"]
        self.open_bundle_requested.emit({"bundle": bundle, "pdf_path": pdf_path, "flags": flags})

    def _job_bundle_payload(self, job: Dict[str, Any]) -> tuple[Dict[str, Any], str, List[str]]:
        result = job.get("result") or {}
        if not isinstance(result, dict):
            result = {}
        bundle_payload = job.get("review_payload")
        bundle: Dict[str, Any] = {}
        if isinstance(bundle_payload, dict) and bundle_payload.get("items"):
            bundle = dict(bundle_payload)
        else:
            candidate = result.get("bundle") if isinstance(result.get("bundle"), dict) else {}
            if candidate:
                bundle = dict(candidate)
        bundle_id = result.get("bundle_id")
        if bundle_id in (None, ""):
            bundle_id = bundle.get("id")
        if not bundle and bundle_id not in (None, ""):
            try:
                bundle = dict(sekre_service.get_bundle(int(bundle_id)))
            except Exception:  # noqa: BLE001
                bundle = {}
        if bundle_id not in (None, ""):
            try:
                bundle["id"] = int(bundle_id)
            except (TypeError, ValueError):
                pass
        document_id = job.get("document_id") or bundle.get("document_id")
        if document_id not in (None, ""):
            try:
                bundle["document_id"] = int(document_id)
            except (TypeError, ValueError):
                pass
        if not bundle.get("source_name"):
            bundle["source_name"] = str(job.get("name") or job.get("label") or "")
        pdf_path = ""
        if not bundle.get("document_id"):
            link = str(job.get("drive_url") or bundle.get("link_url") or "").strip()
            file_id = str(job.get("file_id") or "").strip()
            if not file_id and link.startswith("local://"):
                file_id = link[len("local://"):].strip()
            elif not file_id and link.lower().startswith("http"):
                try:
                    file_id = drive_fetcher.extract_drive_file_id(link)
                except ValueError:
                    file_id = ""
            if file_id:
                cached = drive_fetcher.CACHE_DIR / f"{file_id}.pdf"
                if cached.exists():
                    pdf_path = str(cached)
        flags: List[str] = list(result.get("review_flags") or [])
        if str(job.get("status") or "") == "review" and not flags:
            flags = ["Belum diverifikasi di tab Review"]
        return bundle, pdf_path, flags

    def _on_job_action(self, entry: Dict[str, Any]) -> None:
        job_id = str(entry.get("job_id") or "").strip()
        if not job_id:
            return
        status = str(entry.get("job_status") or "").strip().lower()
        if status in {"failed", "cancelled"}:
            try:
                sekre_service.retry_job(job_id)
                self.status_label.setText("Tugas diantrekan ulang.")
            except Exception as exc:  # noqa: BLE001
                self.status_label.setText(f"Gagal mengulang tugas: {exc}")
            self.refresh()
            return
        if status in {"running", "queued"}:
            try:
                sekre_service.cancel_job(job_id)
                self.status_label.setText("Tugas dibatalkan.")
            except Exception as exc:  # noqa: BLE001
                self.status_label.setText(f"Gagal membatalkan tugas: {exc}")
            self.refresh()
            return
        try:
            job = sekre_service.get_job(job_id)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat tugas: {exc}")
            return
        bundle, pdf_path, flags = self._job_bundle_payload(job or {})
        if not bundle:
            self.status_label.setText("Hasil tugas belum tersedia untuk dibuka.")
            return
        self.open_bundle_requested.emit(
            {"bundle": bundle, "pdf_path": pdf_path, "flags": flags}
        )

    def sync_bundle(self, bundle_id: int) -> None:
        """Kirim ulang bundle yang gagal/gagal sinkron ke Google Sheets."""
        if self._syncing_id is not None:
            return
        self._syncing_id = bundle_id
        self.sync_bundle_requested.emit(int(bundle_id))
        self._rebuild_table()

    def sync_finished(self) -> None:
        self._syncing_id = None
        self._rebuild_table()

    def _delete_bundle(self, bundle_id: Any) -> None:
        try:
            bid = int(bundle_id)
        except (TypeError, ValueError):
            return
        bundle = next((r for r in self._saved_rows if int(r.get("id") or 0) == bid), {})
        ans = QMessageBox.question(
            self,
            "Hapus data Sekre",
            f"Hapus bundle lokal Agenda {bundle.get('agenda_number', '-')} "
            f"(No. berkas {bundle.get('no_berkas', '-')})?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            sekre_service.delete_bundle(bid)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menghapus: {exc}")
            return
        self.status_label.setText("Data lokal dihapus.")
        self.refresh()
        self.data_changed.emit()

    def _on_success(self, result: Dict[str, Any]) -> None:
        result = result or {}
        self._sessions = [
            item for item in self._sessions if item.get("kind") != "processing"
        ]
        bundle = dict(result.get("bundle") or {})
        meta = result.get("ocr_meta") or {}
        res_detail = result.get("result") or {}
        document_id = result.get("document_id") or bundle.get("document_id")
        if document_id:
            try:
                bundle["document_id"] = int(document_id)
            except (TypeError, ValueError):
                pass
        agenda = str(bundle.get("agenda_number") or "?")
        name = Path(self._last_pdf).name if self._last_pdf else "PDF"

        # Persist hasil proses ke DB lokal (mirip job TU): baris "Perlu review"
        # tetap tampil di riwayat meski aplikasi di-restart.
        try:
            sekre_service.auto_save_bundle(bundle, pdf_path=self._last_pdf)
            self.refresh()
        except Exception as exc:  # noqa: BLE001
            self._sessions.insert(
                0,
                {
                    "kind": "session",
                    "source": f"{name} ({meta.get('total_pages', '?')} hal)",
                    "agenda": agenda,
                    "hal": str(bundle.get("hal") or "-"),
                    "status": "Perlu review",
                    "tone": "warn",
                    "action": "Review",
                    "btn_role": "warnSoft",
                    "bundle": bundle,
                    "pdf_path": self._last_pdf,
                    "flags": list(res_detail.get("review_flags") or []),
                },
            )
            self._rebuild_table()
            self.status_label.setText(
                f"Selesai, tapi auto-save gagal: {exc}. Hasil hanya di memori sesi ini."
            )
            self.result_ready.emit(
                {"bundle": bundle, "pdf_path": self._last_pdf, "result": res_detail}
            )
            return
        self.status_label.setText(
            f"Selesai. Agenda {agenda}, {meta.get('total_pages', '?')} hal. "
            f"Tersimpan lokal — periksa di tab Review."
        )
        self.result_ready.emit(
            {"bundle": bundle, "pdf_path": self._last_pdf, "result": res_detail}
        )

    def _on_error(self, message: str) -> None:
        previous = next(
            (item for item in self._sessions if item.get("kind") == "processing"),
            {},
        )
        self._sessions = [
            item for item in self._sessions if item.get("kind") != "processing"
        ]
        self._sessions.insert(
            0,
            {
                "kind": "failed",
                "source": str(previous.get("source") or "Dokumen"),
                "raw_source": str(previous.get("raw_source") or ""),
                "agenda": "-",
                "hal": "-",
                "status": "Gagal",
                "tone": "danger",
                "action": "Ulangi",
                "btn_role": "accentSoft",
            },
        )
        self._rebuild_table()
        self.status_label.setText(f"Gagal memproses PDF: {message}")
        self.process_failed.emit(message)

    def _on_finished(self) -> None:
        self._busy = False
        self.busy_banner.setVisible(False)
        self.process_btn.setEnabled(True)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasUrls() and any(
            url.toLocalFile().lower().endswith(".pdf") for url in mime.urls()
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        pdfs = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.toLocalFile().lower().endswith(".pdf")
        ]
        if pdfs:
            self.source_edit.setText(pdfs[0])
            self.status_label.setText(f"File dipilih: {Path(pdfs[0]).name}")
            event.acceptProposedAction()
        else:
            event.ignore()


    def showEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.stop()
        super().hideEvent(event)
