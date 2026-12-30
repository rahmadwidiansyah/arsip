"""Banner pembaruan di bagian atas jendela utama.

Banner tetap terlihat sampai user menanggapi (bukan toast yang hilang
sendiri). Teks: ``Versi {x.y.z} tersedia.`` dengan tiga aksi:
``Update sekarang``, ``Nanti``, ``Lihat perubahan``.

Kebijakan penundaan mengikuti ketentuan rilis:
- Ada job berjalan  → tunggukan, beri tahu user; job antre tidak hilang.
- Ada review belum disimpan → minta simpan atau batalkan.
- ``Nanti`` → banner hilang sampai aplikasi dibuka lagi.
- Unduh gagal → pesan jelas + tombol ``Coba lagi``; versi lama tetap jalan.
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.updater import UpdateCheckResult


class UpdateBanner(QFrame):
    """Baris permanen di atas konten; tersembunyi kecuali ada pembaruan."""

    # Sinyal menuju host (MainWindow) agar guardrail job/review ditangani di sana.
    update_requested = Signal()
    defer_requested = Signal()
    notes_requested = Signal()
    retry_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("updateBanner")
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(12)

        self.info_label = QLabel("")
        self.info_label.setObjectName("updateBannerText")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFixedWidth(140)
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)
        layout.addWidget(self.progress, 0, Qt.AlignmentFlag.AlignVCenter)

        self.update_btn = QPushButton("Update sekarang")
        self.update_btn.setProperty("role", "primary")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.clicked.connect(self.update_requested.emit)
        layout.addWidget(self.update_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.notes_btn = QPushButton("Lihat perubahan")
        self.notes_btn.setProperty("role", "secondary")
        self.notes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notes_btn.clicked.connect(self.notes_requested.emit)
        layout.addWidget(self.notes_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.defer_btn = QPushButton("Nanti")
        self.defer_btn.setProperty("role", "ghost")
        self.defer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.defer_btn.clicked.connect(self.defer_requested.emit)
        layout.addWidget(self.defer_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        # Keadaan khusus: sedang menunggu job / unduh gagal.
        self.blocking_btn = QPushButton("")
        self.blocking_btn.setProperty("role", "secondary")
        self.blocking_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.blocking_btn.setVisible(False)
        self.blocking_btn.clicked.connect(self._blocking_clicked)
        layout.addWidget(self.blocking_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._mode: str = "idle"
        self._result: Optional[UpdateCheckResult] = None

    # ---------- Pengendali ----------
    def show_update(self, result: UpdateCheckResult) -> None:
        """Tampilkan banner untuk versi baru (mode default)."""
        self._result = result
        self._mode = "idle"
        version = result.latest_version or "terbaru"
        self.info_label.setText(
            f"Versi {version} tersedia. (versi Anda {result.current_version or '…'})"
        )
        self._set_controls(mode="idle")
        self.setVisible(True)

    def show_download_progress(self, percent: int) -> None:
        self._mode = "downloading"
        self.progress.setVisible(True)
        self.progress.setValue(int(percent))
        self.info_label.setText(f"Mengunduh pembaruan… {int(percent)}%")
        self._set_controls(mode="downloading")

    def show_blocked_by_jobs(self, job_hint: str = "") -> None:
        """Job sedang berjalan: tunggukan, beri tahu user (job antre tidak hilang)."""
        self._mode = "blocked_jobs"
        text = job_hint or "Menunggu pekerjaan yang sedang berjalan selesai."
        self.info_label.setText(f"{text} Pembaruan akan dilanjutkan otomatis setelah selesai.")
        self.progress.setVisible(False)
        self._set_controls(mode="blocked_jobs")
        self.setVisible(True)

    def show_download_failed(self, message: str) -> None:
        """Unduh gagal: pesan jelas + tombol coba lagi; versi lama tetap jalan."""
        self._mode = "download_failed"
        self.progress.setVisible(False)
        self.info_label.setText(f"Pembaruan gagal diunduh: {message}")
        self._set_controls(mode="download_failed")
        self.setVisible(True)

    def dismiss(self) -> None:
        """User memilih 'Nanti': banner hilang sampai aplikasi dibuka lagi."""
        self._mode = "idle"
        self._result = None
        self.setVisible(False)

    def current_result(self) -> Optional[UpdateCheckResult]:
        return self._result

    def release_notes(self) -> str:
        return str(self._result.release_notes) if self._result else ""

    def is_active(self) -> bool:
        return self.isVisible() and self._mode != "idle"

    def _blocking_clicked(self) -> None:
        if self._mode == "download_failed":
            self.retry_requested.emit()
        elif self._mode == "blocked_jobs":
            # Tidak ada aksi langsung; host memantau selesai-nya job.
            pass

    def _set_controls(self, mode: str) -> None:
        downloading = mode in {"downloading"}
        failed = mode == "download_failed"
        blocked = mode == "blocked_jobs"
        idle = mode == "idle"

        self.update_btn.setVisible(not downloading and not failed)
        self.notes_btn.setVisible(not downloading and not failed)
        self.defer_btn.setVisible(not downloading and not failed and not blocked)

        if failed:
            self.blocking_btn.setText("Coba lagi")
            self.blocking_btn.setVisible(True)
        elif blocked:
            self.blocking_btn.setText("Tunggu selesai")
            self.blocking_btn.setVisible(True)
        else:
            self.blocking_btn.setVisible(False)
