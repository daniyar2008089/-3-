import random
import sys
import time
from pathlib import Path

from PySide6.QtCore import QTimer, QIODevice
from PySide6.QtUiTools import QUiLoader
from PySide6.QtSerialPort import QSerialPort
from PySide6.QtWidgets import (QApplication, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QHeaderView,
                               QMessageBox)
import db

SIMULATION = False
SERIAL_BAUD = 9600
DEFAULT_PORT = "COM3"

SPEED = 60
U_NOM = 220.0
LOG_EVERY = 3.0

ROOMS = {
    "hall": dict(title="Зал", place="в зале", power=60,
                 label="label_hall", energy="label_energy_hall", button="pushButton_hall",
                 on_text="Выключить свет в зале", off_text="Включить свет в зале"),
    "toilet": dict(title="Туалет", place="в туалете", power=25,
                   label="label_toilet", energy="label_energy_toilet", button="pushButton_toilet",
                   on_text="Выключить свет в туалете", off_text="Включить свет в туалете"),
    "kitchen": dict(title="Кухня", place="на кухне", power=90,
                    label="label_kitchen", energy="label_energy_kitchen", button="pushButton_kitchen",
                    on_text="Выключить свет на кухне", off_text="Включить свет на кухне"),
}

app = QApplication(sys.argv)
window = QUiLoader().load(str(Path(__file__).parent / "design.ui"))
if window is None:
    sys.exit("Не удалось загрузить design.ui")

db.init_db()
S = db.get_settings()
LOW, HIGH = S["threshold_low"], S["threshold_high"]

def need(cls, name):
    obj = window.findChild(cls, name)
    if obj is None:
        sys.exit(f"В design.ui не найден объект: {name}")
    return obj

for r in ROOMS.values():
    r["lbl"] = need(QLabel, r["label"])
    r["nrg"] = need(QLabel, r["energy"])
    r["btn"] = need(QPushButton, r["button"])
    r["on"] = False
    r["wh"] = 0.0
    r["dist"] = random.uniform(60, 300)
    r["last_log"] = 0.0

btn_all = need(QPushButton, "pushButton_all")
btn_mode = need(QPushButton, "pushButton_switch")
btn_stat = need(QPushButton, "pushButton_statistics")
btn_start = need(QPushButton, "pushButton_start")
line_port = need(QLineEdit, "lineEdit_start")
table = need(QTableWidget, "tableWidget_collection")

auto_mode = False
working = False
port = None
buf = b""

def send(cmd):
    if port is not None and port.isOpen():
        port.write((cmd + "\n").encode())

def handle_line(line):
    parts = line.split(";")
    if len(parts) == 2 and parts[0] == "btn" and parts[1] == "mode":
        toggle_mode()
        return
    if len(parts) == 2 and parts[0] in ROOMS:
        try:
            dist = float(parts[1])
        except ValueError:
            return
        process_room(parts[0], dist)

def on_serial():
    global buf
    buf += bytes(port.readAll())
    while b"\n" in buf:
        line, buf = buf.split(b"\n", 1)
        handle_line(line.decode("utf-8", errors="ignore").strip())

def refresh_room(key):
    r = ROOMS[key]
    status = "Включено" if r["on"] else "Выключено"
    color = "#22c55e" if r["on"] else "#ef4444"
    r["lbl"].setText(f"{r['title']}: {status}")
    r["lbl"].setStyleSheet(f"color:{color}; font-weight:bold;")
    r["btn"].setText(r["on_text"] if r["on"] else r["off_text"])

def set_room(key, on, log=True):
    r = ROOMS[key]
    if r["on"] == on:
        return
    r["on"] = on
    refresh_room(key)
    send(f"{key};{1 if on else 0}")
    if log:
        mid = db.add_measurement(key, round(r["dist"], 1), "on" if on else "off")
        db.add_event(mid, f"{r['title']}: {'Включено' if on else 'Выключено'} вручную")
    update_all_button()

def process_room(key, dist):
    r = ROOMS[key]
    r["dist"] = dist

    if auto_mode:
        target = True if dist < LOW else False if dist > HIGH else r["on"]
        if target != r["on"]:
            set_room(key, target, log=False)
            mid = db.add_measurement(key, dist, "on" if target else "off")
            db.add_event(mid, f"{r['title']}: объект {dist:.0f} см — "
                              f"свет {'включён' if target else 'выключен'}")
            r["last_log"] = time.monotonic()
            return

    now = time.monotonic()
    if now - r["last_log"] >= LOG_EVERY:
        r["last_log"] = now
        db.add_measurement(key, dist, "on" if r["on"] else "off")

def tick_simulation():
    for key, r in ROOMS.items():
        r["dist"] = max(5.0, min(400.0, r["dist"] + random.gauss(0, 35)))
        process_room(key, round(r["dist"], 1))

def toggle_room(key):
    set_room(key, not ROOMS[key]["on"])

def update_all_button():
    btn_all.setText("Выключить свет везде" if all(r["on"] for r in ROOMS.values())
                    else "Включить свет везде")

def toggle_all():
    target = not all(r["on"] for r in ROOMS.values())
    for key in ROOMS:
        set_room(key, target)
    update_all_button()

def toggle_mode():
    global auto_mode
    auto_mode = not auto_mode
    btn_mode.setText("Режим: Автономный" if auto_mode else "Режим: Ручной")
    for r in ROOMS.values():
        r["btn"].setEnabled(not auto_mode)
    btn_all.setEnabled(not auto_mode)

def toggle_work():
    """Кнопка Включение работы / Выключение работы."""
    global working, port

    if working:
        if port is not None and port.isOpen():
            port.close()
            port = None
        if SIMULATION:
            t_sim.stop()
        working = False
        btn_start.setText("Включение работы")
        line_port.setEnabled(True)
        window.statusBar().showMessage("Работа остановлена")
        return

    if SIMULATION:
        t_sim.start(3000)
        working = True
        btn_start.setText("Выключение работы")
        line_port.setEnabled(False)
        window.statusBar().showMessage("Симуляция запущена")
        return

    name = line_port.text().strip()
    if not name:
        QMessageBox.warning(window, "Пустой порт",
                            "Сначала укажите COM-порт, например COM3.")
        return

    p = QSerialPort()
    p.setPortName(name)
    p.setBaudRate(SERIAL_BAUD)
    if not p.open(QIODevice.OpenModeFlag.ReadWrite):
        QMessageBox.critical(window, "Порт не найден",
                             f"Не удалось открыть порт {name}.\n\n"
                             "Возможные причины:\n"
                             "— Arduino не подключена к компьютеру\n"
                             "— указан неверный номер порта\n"
                             "— порт занят монитором Arduino IDE, закройте его\n"
                             "— не установлен драйвер CH340 / CP2102")
        return

    port = p
    port.readyRead.connect(on_serial)
    working = True
    btn_start.setText("Выключение работы")
    line_port.setEnabled(False)
    window.statusBar().showMessage(f"Подключено: {name}")

def tick_energy():
    for r in ROOMS.values():
        volts = random.uniform(218, 235)
        if r["on"]:
            watts = r["power"] * (volts / U_NOM) ** 2
            r["wh"] += watts * SPEED / 3600
            r["nrg"].setText(f"Потребление {r['place']}: {r['wh']:.1f} Вт·ч | "
                             f"{watts:.0f} Вт | {volts:.0f} В")
        else:
            r["nrg"].setText(f"Потребление {r['place']}: {r['wh']:.1f} Вт·ч | выключено")

def show_statistics():
    rows = db.last_records(50)
    table.clear()
    table.setColumnCount(6)
    table.setHorizontalHeaderLabels(
        ["ID", "Время", "Комната", "Расстояние, см", "Состояние", "Событие"])
    table.setRowCount(len(rows))
    keys = ("id", "created_at", "room", "distance", "state", "message")
    for i, row in enumerate(rows):
        for j, k in enumerate(keys):
            val = row[k]
            if k == "room":
                val = ROOMS[val]["title"] if val in ROOMS else val
            elif k == "state":
                val = "Включён" if val == "on" else "Выключен"
            table.setItem(i, j, QTableWidgetItem(str(val)))
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    total = sum(r["wh"] for r in ROOMS.values())
    window.statusBar().showMessage(
        f"Записей: {len(rows)} | Всего: {total:.1f} Вт·ч = {total / 1000:.3f} кВт·ч")
    btn_stat.setText("Обновить статистику")

for key, r in ROOMS.items():
    r["btn"].clicked.connect(lambda checked=False, k=key: toggle_room(k))
btn_all.clicked.connect(toggle_all)
btn_mode.clicked.connect(toggle_mode)
btn_stat.clicked.connect(show_statistics)
btn_start.clicked.connect(toggle_work)

t_sim = QTimer(); t_sim.timeout.connect(tick_simulation)   # стартует по кнопке
t_energy = QTimer(); t_energy.timeout.connect(tick_energy); t_energy.start(1000)

line_port.setText(DEFAULT_PORT)
btn_start.setText("Включение работы")
if SIMULATION:
    line_port.setText("СИМУЛЯЦИЯ")
    line_port.setEnabled(False)
    source = "СИМУЛЯЦИЯ"
else:
    source = "не запущено"

for key in ROOMS:
    refresh_room(key)
update_all_button()
btn_mode.setText("Режим: Ручной")
btn_stat.setText("Статистика")
table.clear(); table.setRowCount(0); table.setColumnCount(0)
tick_energy()

window.setWindowTitle(f"Умный свет — {source}")
window.show()
sys.exit(app.exec())