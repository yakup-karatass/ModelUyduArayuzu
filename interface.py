import sys
import cv2
import matplotlib.pyplot as plt
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame,
    QLineEdit, QPushButton, QTextEdit, QSizePolicy, QGridLayout, QSpacerItem
)
from PyQt5.QtGui import QFont, QIcon, QImage, QPixmap
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtCore import pyqtSignal, QThread
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from mpl_toolkits.mplot3d import Axes3D
import matplotlib
import re
import serial  # LoRa alıcısı için pyserial
import threading  # Arka planda okuma yapmak için
import time  # Basit gecikme
import socket

matplotlib.use('Agg')


class BMPReceiver(QThread):
    data_received = pyqtSignal(float, float, float)

    def __init__(self, port=5005):
        super().__init__()
        self.port = port
        self.running = True

    def run(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind(('', self.port))
            server_socket.listen(1)
            print(f"[BMPReceiver] Dinleniyor: Port {self.port}")
            conn, addr = server_socket.accept()
            print(f"[BMPReceiver] Bağlantı alındı: {addr}")
            with conn:
                while self.running:
                    data = conn.recv(1024).decode()
                    if data:
                        try:
                            temp, press, alt = map(float, data.strip().split(','))
                            self.data_received.emit(temp, press, alt)
                        except Exception as e:
                            print(f"[Veri Hatası] {e}")

    def stop(self):
        self.running = False
        self.quit()
        self.wait()


def make_white_label(text, width=200, height=76):
    label = QLabel(text)
    label.setFrameShape(QFrame.NoFrame)
    label.setFont(QFont("Segoe UI", 8))
    label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    label.setFixedSize(width, height)
    label.setStyleSheet("""
        background-color: white;
        color: #001f3f;
        border-radius: 8px;
        padding-left: 8px;
    """)
    return label


def make_title_label(text):
    label = QLabel(text)
    label.setFont(QFont("Segoe UI", 9))
    label.setAlignment(Qt.AlignCenter)
    label.setFixedHeight(28)
    label.setStyleSheet("""
        color: #001f3f;
        background-color: white;
        border-radius: 6px;
        padding: 2px 6px;
        margin-bottom: 4px;
    """)
    return label


class TelemetryPanel(QWidget):
    def __init__(self, labels, title=""):
        super().__init__()
        layout = QVBoxLayout()
        if title:
            layout.addWidget(make_title_label(title))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.labels = {}
        for i, label in enumerate(labels):
            lbl = make_white_label(f"{label}: ---")
            row = i % (len(labels) // 2 + len(labels) % 2)
            col = i // (len(labels) // 2 + len(labels) % 2)
            grid.addWidget(lbl, row, col)
            self.labels[label] = lbl
        layout.addLayout(grid)
        self.setLayout(layout)

    def update_label(self, label_name, value):
        if label_name in self.labels:
            display_text = f"{label_name}: {value}"
            if len(display_text) > 30:
                display_text = f"{label_name[:12]}...: {value}" if len(label_name) > 15 else display_text
            self.labels[label_name].setText(display_text)


class GraphPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.layout = QVBoxLayout()
        self.layout.setSpacing(8)
        self.layout.addWidget(make_title_label("GRAFİK PANELİ"))
        grid = QGridLayout()
        grid.setSpacing(8)

        self.data_dict = {
            "BASINC1": [0] * 50,
            "SICAKLIK": [0] * 50,
            "INIŞ HIZI": [0] * 50,
            "YUKSEKLIK1": [0] * 50,
            "PIL GERILIMI": [0] * 50,
            "GPS": [(0, 0)] * 50,
            "YPR": [(0, 0, 0)],
            "3D_POS": [(0, 0, 0)] * 50
        }

        self.max_points = 50
        self.graphs = []
        self.axes = []

        for i in range(8):
            fig = plt.figure(figsize=(3.5, 2.5))
            if i in [6, 7]:
                ax = fig.add_subplot(111, projection='3d')
            else:
                ax = fig.add_subplot(111)

            canvas = FigureCanvas(fig)
            canvas.setStyleSheet("""
                background-color: white;
                border: 2px solid #003366;
                border-radius: 6px;
            """)
            grid.addWidget(canvas, i // 4, i % 4)
            self.graphs.append(canvas)
            self.axes.append(ax)

        self.layout.addLayout(grid)
        self.setLayout(self.layout)
        self.update_graphs()

    def update_graphs(self):
        keys = ["BASINC1", "SICAKLIK", "INIŞ HIZI", "YUKSEKLIK1", "PIL GERILIMI"]
        for i, key in enumerate(keys):
            self.axes[i].clear()
            self.axes[i].plot(self.data_dict[key], color='blue')
            self.axes[i].set_xlim(0, self.max_points)
            self.axes[i].set_title(key, fontsize=9)
            self.graphs[i].draw()

        self.axes[5].clear()
        coords = self.data_dict["GPS"][-self.max_points:]
        if coords:
            lats, lons = zip(*coords)
            self.axes[5].plot(lons, lats, marker='o', color='green', markersize=3)
            self.axes[5].set_title("GPS Koordinatlar", fontsize=9)
            self.graphs[5].draw()

        self.axes[6].clear()
        ypr = self.data_dict["YPR"][-1] if self.data_dict["YPR"] else (0, 0, 0)
        self.axes[6].quiver(0, 0, 0, *ypr, length=1, color='red')
        self.axes[6].set_xlim([-1, 1])
        self.axes[6].set_ylim([-1, 1])
        self.axes[6].set_zlim([-1, 1])
        self.axes[6].set_title("Uydu Yön (Yaw-Pitch-Roll)", fontsize=9)
        self.graphs[6].draw()

        self.axes[7].clear()
        pos = self.data_dict["3D_POS"][-self.max_points:]
        if pos:
            lat, lon, alt = zip(*pos)
            self.axes[7].plot3D(lon, lat, alt, color='purple', linewidth=1)
        self.axes[7].set_title("Uydu 3B Konumu", fontsize=9)
        self.graphs[7].draw()


def make_alarm_indicator(color):
    label = QLabel("0")
    label.setFixedSize(40, 40)
    label.setAlignment(Qt.AlignCenter)
    label.setFont(QFont("Segoe UI", 10, QFont.Bold))
    label.setStyleSheet(f"""
        background-color: {color};
        color: white;
        border-radius: 6px;
        border: 2px solid #fff;
    """)
    return label


class RightPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_ui = parent
        self.cap = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_camera_frame)

        self.layout = QVBoxLayout()
        self.layout.setSpacing(10)
        self.layout.addWidget(make_title_label("KAMERA VE KONUM PANELİ"))

        self.camera_label = QLabel("Kamera Görüntüsü")
        self.camera_label.setFixedSize(350, 325)
        self.camera_label.setStyleSheet("""
            background-color: black;
            color: white;
            border: 2px solid #005;
            border-radius: 8px;
        """)
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(self.camera_label)

        self.gps_label = QLabel("Canlı Konum")
        self.gps_label.setFixedSize(350, 325)
        self.gps_label.setStyleSheet("""
            background-color: black;
            color: white;
            border: 2px solid #005;
            border-radius: 8px;
        """)
        self.gps_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(self.gps_label)

        self.layout.addWidget(make_title_label("TELEKOMUT PANELİ"))

        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Telekomut girin")
        self.command_input.setStyleSheet("""
            color: white;
            background-color: #333;
            border: 1px solid #555;
            border-radius: 5px;
            padding: 4px;
        """)
        self.command_input.returnPressed.connect(self.handle_command)
        self.layout.addWidget(self.command_input)

        self.send_button = QPushButton("Gönder")
        self.send_button.setStyleSheet("""
            background-color: #0074D9;
            color: white;
            border-radius: 5px;
            height: 30px;
        """)
        self.send_button.clicked.connect(self.handle_command)
        self.layout.addWidget(self.send_button)

        self.command_output = QTextEdit()
        self.command_output.setFixedHeight(140)
        self.command_output.setReadOnly(True)
        self.command_output.setStyleSheet("""
            color: white;
            background-color: #111;
            border: 1px solid #444;
            border-radius: 5px;
        """)
        self.layout.addWidget(self.command_output)

        self.layout.addSpacerItem(QSpacerItem(10, 10, QSizePolicy.Minimum, QSizePolicy.Expanding))

        self.setLayout(self.layout)

        self.layout.addWidget(make_title_label("ALARM PANELİ"))

        self.alarm_indicators = []

        alarm_layout = QHBoxLayout()
        alarm_layout.setSpacing(10)

        for _ in range(6):
            label = make_alarm_indicator("#2ECC40")  # Başlangıçta yeşil
            self.alarm_indicators.append(label)
            alarm_layout.addWidget(label)

        self.layout.addLayout(alarm_layout)

    def update_alarms(self, telemetry_data):
        try:
            # 1) Model Uydu İniş Hızı
            hiz1 = float(telemetry_data.get("İNİŞ HIZI", "0"))
            if hiz1 < 12 or hiz1 > 14:
                self.set_alarm(0, True)
            else:
                self.set_alarm(0, False)

            # 2) Görev Yükü İniş Hızı (örnek veri adı: GY İNİŞ HIZI olabilir)
            hiz2 = float(telemetry_data.get("GY İNİŞ HIZI", "0"))
            if hiz2 < 6 or hiz2 > 8:
                self.set_alarm(1, True)
            else:
                self.set_alarm(1, False)

            # 3) Taşıyıcı Basınç Verisi
            basinc = telemetry_data.get("BASINÇ1", "")
            if not basinc or basinc == "---":
                self.set_alarm(2, True)
            else:
                self.set_alarm(2, False)

            # 4) Görev Yükü Konum Verisi (örnek veri: GPS1 LATITUDE veya LONGITUDE)
            lat = telemetry_data.get("GPS1 LATITUDE", "")
            lon = telemetry_data.get("GPS1 LONGITUDE", "")
            if not lat or not lon or lat == "---" or lon == "---":
                self.set_alarm(3, True)
            else:
                self.set_alarm(3, False)

            # 5) Ayrılma (örnek veri adı: "UYDU STATÜSÜ")
            ayrildi = telemetry_data.get("UYDU STATÜSÜ", "")
            if ayrildi.strip().upper() != "AYRILDI":
                self.set_alarm(4, True)
            else:
                self.set_alarm(4, False)

            # 6) Multi-spektral sistem (örnek veri: "IoT S1 DATA" gibi olabilir)
            ms_sistem = telemetry_data.get("IoT S1 DATA", "")
            if ms_sistem.strip().upper() != "AKTİF":
                self.set_alarm(5, True)
            else:
                self.set_alarm(5, False)

        except Exception as e:
            print(f"[Alarm Hata] {e}")

    def set_alarm(self, index, is_error):
        if 0 <= index < len(self.alarm_indicators):
            label = self.alarm_indicators[index]
            if is_error:
                label.setStyleSheet("""
                    background-color: #FF4136;
                    color: white;
                    border-radius: 6px;
                    border: 2px solid #fff;
                """)
                label.setText("1")
            else:
                label.setStyleSheet("""
                    background-color: #2ECC40;
                    color: white;
                    border-radius: 6px;
                    border: 2px solid #fff;
                """)
                label.setText("0")

    def start_camera_feed(self):
        self.cap = cv2.VideoCapture(0)
        if self.cap.isOpened():
            self.timer.start(30)
            self.command_output.append("Kamera başlatıldı.")
        else:
            self.command_output.append("Kamera açılamadı!")

    def update_camera_frame(self):
        if self.cap and self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = frame.shape
                bytes_per_line = ch * w
                qimg = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
                pixmap = QPixmap.fromImage(qimg).scaled(350, 325, Qt.KeepAspectRatio)
                self.camera_label.setPixmap(pixmap)
            else:
                self.command_output.append("Kamera görüntüsü alınamıyor.")
        else:
            self.command_output.append("Kamera bağlantısı yok.")

    def handle_command(self):
        command = self.command_input.text().strip().upper()
        if not command:
            self.command_output.append("Lütfen bir komut girin.")
            return

        # Kamera kontrolleri
        if command == "KAMERA_AC":
            self.start_camera_feed()
        elif command == "KAMERA_KAPAT":
            if self.cap:
                self.timer.stop()
                self.cap.release()
                self.cap = None
                self.camera_label.setText("Kamera Kapalı")
                self.command_output.append("Kamera durduruldu.")
        # 4‑haneli telekomut (Rakam‑Harf‑Rakam‑Harf)
        elif re.fullmatch(r"^[0-9][RGBN][0-9][RGBN]$", command):
            pos1, filt1, pos2, filt2 = int(command[0]), command[1], int(command[2]), command[3]

            # Tek renk isimleri
            base_colors = {"R": "Red", "G": "Green", "B": "Blue", "N": "Normal (Beyaz)"}

            # Çift kombinasyon -> (kod, açıklama)
            combo_colors = {
                frozenset({"G", "G"}): ("F", "Forest / Dark Green"),
                frozenset({"B", "B"}): ("N", "Navy Blue"),
                frozenset({"R", "R"}): ("M", "Light Red"),
                frozenset({"G", "N"}): ("G", "Light Green"),
                frozenset({"B", "N"}): ("B", "Light Blue"),
                frozenset({"R", "B"}): ("P", "Purple / Pink"),
                frozenset({"R", "G"}): ("Y", "Yellow / Brown"),
                frozenset({"B", "G"}): ("C", "Cyan / Turquoise"),
            }

            self.command_output.append(f"Motor 1 → Pozisyon {pos1} | Filtre: {filt1} ({base_colors[filt1]})")
            self.command_output.append(f"Motor 2 → Pozisyon {pos2} | Filtre: {filt2} ({base_colors[filt2]})")

            combo_key = frozenset({filt1, filt2})
            if combo_key in combo_colors:
                code, desc = combo_colors[combo_key]
                self.command_output.append(f"Birleşik Spektrum ({filt1}+{filt2}) → Kod: {code} → Renk: {desc}")
            else:
                self.command_output.append("Bu iki filtrenin kombinasyonu tanımlı değil.")

            # ➡️ Servo/step motor sinyallerinizi burada gönderin
            # example_serial.write(f"{command}\n".encode())
        else:
            self.command_output.append(f"Geçersiz komut: {command}")

        self.command_input.clear()


class TelemetryUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon("Simurg_Logo.PNG"))
        self.setWindowTitle("Alkar Simurg - Telemetri Arayüzü")
        self.resize(1400, 800)
        self.setMinimumSize(1300, 700)
        self.setStyleSheet("background-color: #001f3f;")
        self.bmp_receiver = BMPReceiver()
        self.bmp_receiver.data_received.connect(self.update_bmp_data)
        self.bmp_receiver.start()

        main_layout = QHBoxLayout()

        telemetry_labels = [
            "PAKET NO", "UYDU STATUSU", "HATA KODU", "GONDERME SAATI",
            "BASINC1", "BASINC2", "YUKSEKLIK1", "YUKSEKLIK2", "IRTIFA FARKI",
            "INIŞ HIZI", "SICAKLIK", "PIL GERILIMI", "GPS1 LATITUDE", "GPS1 LONGITUDE",
            "GPS1 ALTITUDE", "PITCH", "ROLL", "YAW", "RHRH", "IoT S1 DATA", "IoT S2 DATA", "TAKIM NO"
        ]

        self.telemetry_panel = TelemetryPanel(telemetry_labels, "TELEMETRİ VERİLERİ")
        self.graph_panel = GraphPanel()
        self.right_panel = RightPanel(self)

        main_layout.addWidget(self.telemetry_panel)
        main_layout.addWidget(self.graph_panel)
        main_layout.addWidget(self.right_panel)
        self.setLayout(main_layout)

    def update_bmp_data(self, temp, press, alt):
        self.telemetry_panel.update_label("SICAKLIK", f"{temp:.2f}")
        self.telemetry_panel.update_label("BASINC1", f"{press:.2f}")
        self.telemetry_panel.update_label("YUKSEKLIK1", f"{alt:.2f}")
        self.graph_panel.data_dict["SICAKLIK"].append(temp)
        self.graph_panel.data_dict["SICAKLIK"] = self.graph_panel.data_dict["SICAKLIK"][-50:]
        self.graph_panel.data_dict["BASINC1"].append(press)
        self.graph_panel.data_dict["BASINC1"] = self.graph_panel.data_dict["BASINC1"][-50:]
        self.graph_panel.data_dict["YUKSEKLIK1"].append(alt)
        self.graph_panel.data_dict["YUKSEKLIK1"] = self.graph_panel.data_dict["YUKSEKLIK1"][-50:]
        self.graph_panel.update_graphs()
        self.right_panel.update_alarms({
            "SICAKLIK": f"{temp:.2f}",
            "BASINÇ1": f"{press:.2f}",
            "INIŞ HIZI": "0",
            "GPS1 LATITUDE": "---",
            "GPS1 LONGITUDE": "---",
            "UYDU STATÜSÜ": "AYRILDI",
            "IoT S1 DATA": "AKTİF"
        })

    #  self.initialize_sample_data()

    """def initialize_sample_data(self):
        sample_data = {
            "PAKET NO": "1",
            "UYDU STATUSU": "TAŞIYICIYA BAĞLI",
            "HATA KODU": "000000",
            "GONDERME SAATI": "12:34:56.789",
            "BASINC1": "1013.25",
            "BASINC2": "1012.50",
            "YUKSEKLIK1": "500.00",
            "YUKSEKLIK2": "499.50",
            "IRTIFA FARKI": "0.50",
            "INIŞ HIZI": "0.00",
            "SICAKLIK": "25.50",
            "PIL GERILIMI": "12.30",
            "GPS1 LATITUDE": "39.925533",
            "GPS1 LONGITUDE": "32.866287",
            "GPS1 ALTITUDE": "500.00",
            "PITCH": "0.50",
            "ROLL": "-0.30",
            "YAW": "45.00",
            "RHRH": "0.00",
            "IoT S1 DATA": "AKTİF",
            "IoT S2 DATA": "PASİF",
            "TAKIM NO": "ALKR-2024"
        }

        for key, value in sample_data.items():
            self.telemetry_panel.update_label(key, value)

        self.right_panel.gps_label.setText(
            f"Enlem: {sample_data['GPS1 LATITUDE']}\n"
            f"Boylam: {sample_data['GPS1 LONGITUDE']}\n"
            f"Yükseklik: {sample_data['GPS1 ALTITUDE']}m"
        )
        self.right_panel.update_alarms(sample_data)

        self.graph_panel.update_graphs()"""


def main():
    app = QApplication(sys.argv)
    window = TelemetryUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()