from __future__ import annotations

from PySide6.QtCore import QObject, QSize, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.audio.beacon import AudioBeacon
from app.config import AppConfig
from app.lsl.eeg_receiver import EEGReceiver
from app.lsl.stream_discovery import list_lsl_streams
from app.session.session_manager import SessionManager


class LslSearchWorker(QObject):
    streams_ready = Signal(list)

    @Slot()
    def run(self) -> None:
        self.streams_ready.emit(list_lsl_streams(timeout=2.0))


class LslConnectWorker(QObject):
    connected = Signal(object, dict)
    failed = Signal(str)

    def __init__(self, stream: dict[str, object]) -> None:
        super().__init__()
        self.stream = stream

    @Slot()
    def run(self) -> None:
        try:
            receiver = EEGReceiver(self.stream)
            receiver.connect()
            receiver.start()
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.connected.emit(receiver, self.stream)


class SessionUpdateWorker(QObject):
    status_ready = Signal(dict)

    def __init__(self, session_manager: SessionManager) -> None:
        super().__init__()
        self.session_manager = session_manager

    @Slot(bool)
    def process(self, force: bool = False) -> None:
        self.status_ready.emit(self.session_manager.update(force=force))


class ControlSignalPlot(QWidget):
    def __init__(self, max_points: int = 80) -> None:
        super().__init__()
        self.max_points = max_points
        self.values: list[float] = []
        self.setFixedHeight(170)
        self.setMinimumWidth(420)
        self.setMaximumWidth(620)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def add_value(self, value: float) -> None:
        self.values.append(max(0.0, min(1.0, float(value))))
        if len(self.values) > self.max_points:
            self.values = self.values[-self.max_points :]
        self.update()

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 170)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.fillRect(rect, QColor(30, 30, 30))
        painter.setPen(QPen(QColor(85, 85, 85), 1))
        painter.drawRect(rect)
        painter.setPen(QColor(230, 230, 230))
        painter.drawText(rect.adjusted(8, 4, -8, -4), Qt.AlignmentFlag.AlignTop, "Control signal over time")

        plot_rect = rect.adjusted(44, 28, -12, -28)
        painter.setPen(QPen(QColor(65, 65, 65), 1))
        for fraction, label in ((0.0, "0"), (0.5, "0.5"), (1.0, "1.0")):
            y = plot_rect.bottom() - fraction * plot_rect.height()
            painter.drawLine(plot_rect.left(), int(y), plot_rect.right(), int(y))
            painter.setPen(QColor(175, 175, 175))
            painter.drawText(8, int(y) + 4, label)
            painter.setPen(QPen(QColor(65, 65, 65), 1))
        painter.setPen(QColor(175, 175, 175))
        painter.drawText(plot_rect.left(), rect.bottom() - 7, "time")
        painter.drawText(plot_rect.right() - 80, rect.bottom() - 7, "control 0..1")

        if len(self.values) < 2:
            painter.setPen(QColor(145, 145, 145))
            painter.drawText(plot_rect, Qt.AlignmentFlag.AlignCenter, "waiting for data")
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(95, 190, 255), 2))
        step_x = plot_rect.width() / max(1, len(self.values) - 1)
        points = []
        for index, value in enumerate(self.values):
            x = plot_rect.left() + index * step_x
            y = plot_rect.bottom() - value * plot_rect.height()
            points.append((x, y))
        for start, end in zip(points, points[1:]):
            painter.drawLine(int(start[0]), int(start[1]), int(end[0]), int(end[1]))


class BandPowerPlot(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.values = {
            "theta": 0.0,
            "alpha": 0.0,
            "beta": 0.0,
            "alpha_beta": 0.0,
        }
        self.setFixedHeight(240)
        self.setMinimumWidth(420)
        self.setMaximumWidth(620)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_values(
        self,
        theta: float,
        alpha: float,
        beta: float,
        alpha_beta: float,
    ) -> None:
        self.values = {
            "theta": max(0.0, float(theta)),
            "alpha": max(0.0, float(alpha)),
            "beta": max(0.0, float(beta)),
            "alpha_beta": max(0.0, float(alpha_beta)),
        }
        self.update()

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 240)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.fillRect(rect, QColor(30, 30, 30))
        painter.setPen(QPen(QColor(85, 85, 85), 1))
        painter.drawRect(rect)
        painter.setPen(QColor(230, 230, 230))
        painter.drawText(rect.adjusted(8, 6, -8, -4), Qt.AlignmentFlag.AlignTop, "EEG band powers + ratios")

        plot_rect = rect.adjusted(58, 54, -22, -68)
        max_value = max(self.values.values())
        max_axis = max(max_value * 1.2, 1.0)

        painter.setPen(QPen(QColor(65, 65, 65), 1))
        for fraction, label in ((0.0, "0"), (0.5, f"{max_axis / 2:.2g}"), (1.0, f"{max_axis:.2g}")):
            y = plot_rect.bottom() - fraction * plot_rect.height()
            painter.drawLine(plot_rect.left(), int(y), plot_rect.right(), int(y))
            painter.setPen(QColor(175, 175, 175))
            painter.drawText(8, int(y) + 4, label)
            painter.setPen(QPen(QColor(65, 65, 65), 1))

        painter.setPen(QColor(175, 175, 175))
        painter.drawText(8, 34, "value, µV² / ratio")
        painter.drawText(plot_rect.right() - 64, rect.bottom() - 10, "feature")

        bars = [
            ("theta\n4-7 Hz", self.values["theta"], QColor(120, 190, 255)),
            ("alpha\n8-12 Hz", self.values["alpha"], QColor(120, 225, 160)),
            ("beta\n13-30 Hz", self.values["beta"], QColor(255, 175, 105)),
            ("alpha/beta\nratio", self.values["alpha_beta"], QColor(205, 170, 255)),
        ]
        bar_width = max(22, plot_rect.width() // 11)
        gap = plot_rect.width() / len(bars)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for index, (label, value, color) in enumerate(bars):
            center_x = plot_rect.left() + gap * (index + 0.5)
            bar_height = 0 if max_axis <= 0 else value / max_axis * plot_rect.height()
            left = int(center_x - bar_width / 2)
            top = int(plot_rect.bottom() - bar_height)
            painter.fillRect(left, top, int(bar_width), int(bar_height), color)
            painter.setPen(QColor(235, 235, 235))
            painter.drawText(left - 18, top - 6, f"{value:.3g}")
            painter.setPen(QColor(210, 210, 210))
            painter.drawText(
                left - 28,
                plot_rect.bottom() + 8,
                int(bar_width) + 56,
                44,
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class MainWindow(QMainWindow):
    session_update_requested = Signal(bool)

    def __init__(self, config: AppConfig | None = None) -> None:
        super().__init__()
        self.config = config or AppConfig()
        self.streams: list[dict[str, object]] = []
        self.receiver: EEGReceiver | None = None
        self.search_thread: QThread | None = None
        self.search_worker: LslSearchWorker | None = None
        self.connect_thread: QThread | None = None
        self.connect_worker: LslConnectWorker | None = None
        self._session_update_pending = False
        self.audio_beacon = AudioBeacon(
            frequencies_hz=self.config.audio_drone_frequencies_hz,
            sample_rate=self.config.audio_sample_rate,
            default_volume=self.config.audio_default_volume,
            gain=self.config.audio_gain,
            fade_seconds=self.config.audio_fade_seconds,
        )
        self.session_manager = SessionManager(audio_beacon=self.audio_beacon, config=self.config)
        self.session_worker_thread = QThread(self)
        self.session_worker = SessionUpdateWorker(self.session_manager)
        self.session_worker.moveToThread(self.session_worker_thread)
        self.session_update_requested.connect(self.session_worker.process)
        self.session_worker.status_ready.connect(self._handle_session_status)
        self.session_worker_thread.finished.connect(self.session_worker.deleteLater)
        self.session_worker_thread.start()
        self.session_timer = QTimer(self)
        self.session_timer.setInterval(100)
        self.session_timer.timeout.connect(self.update_session)
        self.setWindowTitle(self.config.app_name)
        self.resize(self.config.window_width, self.config.window_height)
        self._build_ui()
        self._start_audio_beacon()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)

        title = QLabel("EEG Meditation Neurofeedback")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.status_label = QLabel("Готово. Нажмите кнопку поиска, чтобы найти LSL-потоки.")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.stream_combo = QComboBox()
        self.stream_combo.addItem("LSL-потоки пока не найдены")

        self.find_streams_button = QPushButton("Найти LSL-потоки")
        self.find_streams_button.clicked.connect(self.find_lsl_streams)

        self.connect_button = QPushButton("Подключиться")
        self.connect_button.setEnabled(False)
        self.connect_button.clicked.connect(self.connect_to_selected_stream)

        self.start_session_button = QPushButton("Начать калибровку/сеанс")
        self.start_session_button.setEnabled(False)
        self.start_session_button.clicked.connect(self.start_session)

        self.stop_session_button = QPushButton("Остановить")
        self.stop_session_button.setEnabled(False)
        self.stop_session_button.clicked.connect(self.stop_session)

        details_widget = QWidget()
        details_widget.setMaximumWidth(920)
        details_layout = QGridLayout(details_widget)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setHorizontalSpacing(12)
        details_layout.setVerticalSpacing(6)
        details_layout.setColumnMinimumWidth(0, 150)
        details_layout.setColumnStretch(0, 0)
        details_layout.setColumnStretch(1, 1)
        self.stream_name_label = QLabel("-")
        self.sample_rate_label = QLabel("-")
        self.channel_count_label = QLabel("-")
        self.channel_names_label = QLabel("-")
        self.audio_status_label = QLabel("-")
        self.stage_label = QLabel("IDLE")
        self.timer_label = QLabel("0.0 s")
        self.artifact_status_label = QLabel("-")
        self.baseline_ready_label = QLabel("нет")
        self.control_signal_label = QLabel("0.000")
        self.log_path_label = QLabel("-")
        self.log_path_label.setWordWrap(True)
        self.channel_names_label.setWordWrap(True)
        self.signal_quality_bar = QProgressBar()
        self.signal_quality_bar.setRange(0, 100)
        self.signal_quality_bar.setValue(0)
        self.signal_quality_bar.setTextVisible(False)
        self.signal_quality_bar.setFixedWidth(180)
        self.control_signal_bar = QProgressBar()
        self.control_signal_bar.setRange(0, 100)
        self.control_signal_bar.setValue(0)
        self.control_signal_bar.setTextVisible(False)
        self.control_signal_bar.setFixedWidth(180)
        self.control_signal_plot = ControlSignalPlot()
        self.band_power_plot = BandPowerPlot()
        self.audio_volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.audio_volume_slider.setRange(0, 100)
        self.audio_volume_slider.setValue(int(round(self.config.audio_default_volume * 100)))
        self.audio_volume_slider.setFixedWidth(180)
        self.audio_volume_slider.valueChanged.connect(self._on_master_volume_changed)
        self.audio_volume_value_label = QLabel(f"{self.audio_volume_slider.value()}%")
        details_layout.addWidget(QLabel("Stream name:"), 0, 0)
        details_layout.addWidget(self.stream_name_label, 0, 1)
        details_layout.addWidget(QLabel("Sample rate:"), 1, 0)
        details_layout.addWidget(self.sample_rate_label, 1, 1)
        details_layout.addWidget(QLabel("Channel count:"), 2, 0)
        details_layout.addWidget(self.channel_count_label, 2, 1)
        details_layout.addWidget(QLabel("Channel names:"), 3, 0)
        details_layout.addWidget(self.channel_names_label, 3, 1)
        details_layout.addWidget(QLabel("Current stage:"), 4, 0)
        details_layout.addWidget(self.stage_label, 4, 1)
        details_layout.addWidget(QLabel("Timer:"), 5, 0)
        details_layout.addWidget(self.timer_label, 5, 1)
        details_layout.addWidget(QLabel("Artifact status:"), 6, 0)
        details_layout.addWidget(self.artifact_status_label, 6, 1)
        details_layout.addWidget(QLabel("Baseline ready:"), 7, 0)
        details_layout.addWidget(self.baseline_ready_label, 7, 1)
        details_layout.addWidget(QLabel("Control signal:"), 8, 0)
        details_layout.addWidget(self.control_signal_label, 8, 1)
        details_layout.addWidget(QLabel("Log file path:"), 9, 0)
        details_layout.addWidget(self.log_path_label, 9, 1)

        indicators_widget = QWidget()
        indicators_widget.setMaximumWidth(620)
        indicators_layout = QGridLayout(indicators_widget)
        indicators_layout.setContentsMargins(0, 0, 0, 0)
        indicators_layout.setHorizontalSpacing(12)
        indicators_layout.setVerticalSpacing(6)
        indicators_layout.setColumnMinimumWidth(0, 150)
        indicators_layout.addWidget(QLabel("Signal quality:"), 0, 0)
        indicators_layout.addWidget(self.signal_quality_bar, 0, 1)
        indicators_layout.addWidget(QLabel("Control:"), 1, 0)
        indicators_layout.addWidget(self.control_signal_bar, 1, 1)
        indicators_layout.addWidget(QLabel("Volume:"), 2, 0)
        volume_layout = QHBoxLayout()
        volume_layout.setContentsMargins(0, 0, 0, 0)
        volume_layout.addWidget(self.audio_volume_slider)
        volume_layout.addWidget(self.audio_volume_value_label)
        indicators_layout.addLayout(volume_layout, 2, 1)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        left_layout.addWidget(details_widget)
        left_layout.addWidget(QLabel("Live indicators"))
        left_layout.addWidget(indicators_widget)
        left_layout.addStretch(1)

        graph_title = QLabel("Graphs")
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)
        right_layout.addWidget(graph_title)
        right_layout.addWidget(self.control_signal_plot)
        right_layout.addWidget(self.band_power_plot)
        right_layout.addStretch(1)

        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(28)
        content_layout.addWidget(left_panel, 0, Qt.AlignmentFlag.AlignTop)
        content_layout.addWidget(right_panel, 0, Qt.AlignmentFlag.AlignTop)
        content_layout.addStretch(1)

        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(self.status_label)
        layout.addWidget(self.stream_combo)
        layout.addWidget(self.find_streams_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.connect_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(content_layout)
        layout.addWidget(self.start_session_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.stop_session_button, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)

        self.setCentralWidget(root)

    def find_lsl_streams(self) -> None:
        if self.search_thread is not None and self.search_thread.isRunning():
            return

        self.status_label.setText("Идет поиск LSL-потоков...")
        self.stream_combo.clear()
        self.stream_combo.addItem("Поиск...")
        self.connect_button.setEnabled(False)
        self.find_streams_button.setEnabled(False)

        self.search_thread = QThread(self)
        self.search_worker = LslSearchWorker()
        self.search_worker.moveToThread(self.search_thread)
        self.search_thread.started.connect(self.search_worker.run)
        self.search_worker.streams_ready.connect(self._on_lsl_streams_ready)
        self.search_worker.streams_ready.connect(self.search_thread.quit)
        self.search_worker.streams_ready.connect(self.search_worker.deleteLater)
        self.search_thread.finished.connect(self.search_thread.deleteLater)
        self.search_thread.finished.connect(self._on_lsl_search_finished)
        self.search_thread.start()

    @Slot(list)
    def _on_lsl_streams_ready(self, streams: list[dict[str, object]]) -> None:
        self.stream_combo.clear()
        self.streams = streams
        if not self.streams:
            self.stream_combo.addItem("Потоки не найдены")
            self.status_label.setText("LSL-потоки не найдены. Проверьте, что источник публикует поток.")
            return

        for stream in self.streams:
            self.stream_combo.addItem(_format_stream(stream))
        self.connect_button.setEnabled(True)
        self.status_label.setText(f"Найдено LSL-потоков: {len(self.streams)}")

    def _on_lsl_search_finished(self) -> None:
        self.find_streams_button.setEnabled(True)
        self.search_thread = None
        self.search_worker = None

    def connect_to_selected_stream(self) -> None:
        if self.connect_thread is not None and self.connect_thread.isRunning():
            return

        index = self.stream_combo.currentIndex()
        if index < 0 or index >= len(self.streams):
            self.status_label.setText("Сначала найдите и выберите LSL-поток.")
            return

        if self.receiver is not None:
            self.receiver.stop()

        stream = self.streams[index]
        self.status_label.setText("Подключение к выбранному LSL-потоку...")
        self.connect_button.setEnabled(False)
        self.start_session_button.setEnabled(False)
        self.connect_thread = QThread(self)
        self.connect_worker = LslConnectWorker(stream)
        self.connect_worker.moveToThread(self.connect_thread)
        self.connect_thread.started.connect(self.connect_worker.run)
        self.connect_worker.connected.connect(self._on_lsl_connected)
        self.connect_worker.failed.connect(self._on_lsl_connect_failed)
        self.connect_worker.connected.connect(self.connect_thread.quit)
        self.connect_worker.failed.connect(self.connect_thread.quit)
        self.connect_worker.connected.connect(self.connect_worker.deleteLater)
        self.connect_worker.failed.connect(self.connect_worker.deleteLater)
        self.connect_thread.finished.connect(self.connect_thread.deleteLater)
        self.connect_thread.finished.connect(self._on_lsl_connect_finished)
        self.connect_thread.start()

    @Slot(object, dict)
    def _on_lsl_connected(self, receiver: EEGReceiver, stream: dict[str, object]) -> None:
        self.receiver = receiver

        channel_names = self.receiver.get_channel_names()
        self.stream_name_label.setText(str(stream.get("name") or "unnamed"))
        self.sample_rate_label.setText(f"{self.receiver.get_sample_rate():g} Hz")
        self.channel_count_label.setText(str(len(channel_names)))
        self.channel_names_label.setText(", ".join(channel_names))
        self.session_manager.set_receiver(self.receiver)
        self._refresh_session_status(self.session_manager.get_status())
        self.start_session_button.setEnabled(True)
        self.status_label.setText(f"Подключено: {_format_stream(stream)}")

    @Slot(str)
    def _on_lsl_connect_failed(self, message: str) -> None:
        self.receiver = None
        self.status_label.setText(f"Не удалось подключиться: {message}")

    def _on_lsl_connect_finished(self) -> None:
        self.connect_button.setEnabled(bool(self.streams))
        self.connect_thread = None
        self.connect_worker = None

    def start_session(self) -> None:
        if self.receiver is None:
            self.status_label.setText("Сначала подключитесь к LSL-потоку.")
            return
        self.session_manager.start()
        self.session_timer.start()
        self.start_session_button.setEnabled(False)
        self.stop_session_button.setEnabled(True)
        self.find_streams_button.setEnabled(False)
        self.connect_button.setEnabled(False)
        self._refresh_audio_status()
        self._request_session_update(force=True)

    def stop_session(self) -> None:
        self.session_timer.stop()
        self.session_manager.stop()
        self.start_session_button.setEnabled(self.receiver is not None)
        self.stop_session_button.setEnabled(False)
        self.find_streams_button.setEnabled(True)
        self.connect_button.setEnabled(bool(self.streams))
        self._refresh_session_status(self.session_manager.get_status())
        self._refresh_audio_status()

    def update_session(self) -> None:
        self._request_session_update(force=False)

    def _request_session_update(self, force: bool) -> None:
        if self._session_update_pending:
            return
        self._session_update_pending = True
        self.session_update_requested.emit(force)

    @Slot(dict)
    def _handle_session_status(self, status: dict[str, object]) -> None:
        self._session_update_pending = False
        self._refresh_session_status(status)
        if status["state"] in {"FINISHED", "ERROR"}:
            self.session_timer.stop()
            self.start_session_button.setEnabled(self.receiver is not None)
            self.stop_session_button.setEnabled(False)
            self.find_streams_button.setEnabled(True)
            self.connect_button.setEnabled(bool(self.streams))
            self._refresh_audio_status()

    def _refresh_session_status(self, status: dict[str, object]) -> None:
        self.stage_label.setText(str(status["state"]))
        self.timer_label.setText(f"{float(status['elapsed_sec']):.1f} s")
        self.artifact_status_label.setText(str(status["artifact_status"]))
        self.baseline_ready_label.setText("да" if bool(status.get("baseline_ready", False)) else "нет")
        control_signal = float(status["control_signal"])
        self.control_signal_label.setText(f"{control_signal:.3f}")
        self.signal_quality_bar.setValue(_signal_quality_percent(str(status["artifact_status"])))
        self.control_signal_bar.setValue(int(round(control_signal * 100)))
        self.control_signal_plot.add_value(control_signal)
        theta = float(status.get("theta", 0.0))
        alpha = float(status.get("alpha", 0.0))
        beta = float(status.get("beta", 0.0))
        alpha_beta = float(status.get("alpha_beta", 0.0))
        self.band_power_plot.set_values(theta, alpha, beta, alpha_beta)
        log_path = str(status.get("log_path", ""))
        if log_path:
            self.log_path_label.setText(log_path)
        message = str(status.get("message", ""))
        if message:
            self.status_label.setText(message)

    def _start_audio_beacon(self) -> None:
        if self.audio_beacon.start():
            self.audio_status_label.setText(
                f"активен, ambient drone {self._audio_frequency_text()} Hz"
            )
            self.audio_beacon.set_volume(0.0)
        else:
            self.audio_status_label.setText(
                f"недоступен, приложение продолжает работу без звука: {self.audio_beacon.last_error}"
            )

    def _refresh_audio_status(self) -> None:
        if self.audio_beacon.is_running():
            self.audio_status_label.setText(f"активен, ambient drone {self._audio_frequency_text()} Hz")
        elif self.audio_beacon.last_error:
            self.audio_status_label.setText(f"недоступен: {self.audio_beacon.last_error}")
        else:
            self.audio_status_label.setText("остановлен")

    def _audio_frequency_text(self) -> str:
        return "/".join(f"{frequency:g}" for frequency in self.config.audio_drone_frequencies_hz)

    def _on_master_volume_changed(self, value: int) -> None:
        self.audio_volume_value_label.setText(f"{value}%")
        self.audio_beacon.set_master_volume(value / 100.0)

    def closeEvent(self, event) -> None:
        self.session_timer.stop()
        if self.session_manager.running:
            self.session_manager.stop()
        if self.receiver is not None:
            self.receiver.stop()
        self.audio_beacon.stop()
        if self.search_thread is not None and self.search_thread.isRunning():
            self.search_thread.quit()
            self.search_thread.wait(3000)
        if self.connect_thread is not None and self.connect_thread.isRunning():
            self.connect_thread.quit()
            self.connect_thread.wait(3000)
        self.session_worker_thread.quit()
        self.session_worker_thread.wait(1000)
        event.accept()


def _format_stream(stream: dict[str, object]) -> str:
    name = stream.get("name") or "unnamed"
    stream_type = stream.get("type") or "unknown"
    channel_count = stream.get("channel_count") or 0
    nominal_srate = stream.get("nominal_srate") or 0
    return f"{name} ({stream_type}, {channel_count} ch, {nominal_srate:g} Hz)"


def _signal_quality_percent(artifact_status: str) -> int:
    if artifact_status == "clean":
        return 100
    if artifact_status in {"-", "waiting_for_data"}:
        return 50
    return 0
