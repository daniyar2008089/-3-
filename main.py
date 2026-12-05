import random
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QHeaderView)
import db

BASE = Path(__file__).parent
SPEED = 60          # 1 сек программы = 1 мин работы лампы
U_NOM = 220.0

ROOMS = {
    "hall": dict(title="Зал", place="в зале", power=60, base=350,
                 label="label_hall", energy="label_energy_hall", button="pushButton_hall",
                 on_text="Выключить свет в зале", off_text="Включить свет в зале"),
    "toilet": dict(title="Туалет", place="в туалете", power=25, base=170,
                   label="label_toilet", energy="label_energy_toilet", button="pushButton_toilet",
                   on_text="Выключить свет в туалете", off_text="Включить свет в туалете"),
    "kitchen": dict(title="Кухня", place="на кухне", power=90, base=720,
                    label="label_kitchen", energy="label_energy_kitchen", button="pushButton_kitchen",
                    on_text="Выключить свет на кухне", off_text="Включить свет на кухне"),
}

app = QApplication(sys.argv)
window = QUiLoader().load(str(BASE / "design.ui"))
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
    r["lux"] = float(r["base"])
    r["angle"] = 90

btn_all = need(QPushButton, "pushButton_all")
btn_mode = need(QPushButton, "pushButton_switch")
btn_stat = need(QPushButton, "pushButton_statistics")
table = need(QTableWidget, "tableWidget_collection")

auto_mode = False

def state_of(lux):
    return "low" if lux < LOW else "high" if lux > HIGH else "normal"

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
    if log:
        lux = round(r["lux"], 1)
        mid = db.add_measurement(key, lux, r["angle"], state_of(lux))
        db.add_event(mid, f"{r['title']}: {'Включено' if on else 'Выключено'} "
                          f"(датчик {lux:.0f} лк)")
    update_all_button()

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
    window.statusBar().showMessage(
        "Автономный режим — каждая комната слушает свой датчик" if auto_mode else "Ручной режим")

def tick_sensors():
    for key, r in ROOMS.items():
        r["lux"] += (r["base"] - r["lux"]) * 0.2 + random.gauss(0, 90)
        r["lux"] = max(0.0, min(1200.0, r["lux"]))
        r["angle"] = random.randint(0, 180)

        lux = round(r["lux"], 1)
        st = state_of(lux)
        mid = db.add_measurement(key, lux, r["angle"], st)

        if auto_mode:
            if st == "low" and not r["on"]:
                db.add_event(mid, f"{r['title']}: датчик {lux:.0f} лк < {LOW} — свет включён")
                set_room(key, True, log=False)
            elif st == "high" and r["on"]:
                db.add_event(mid, f"{r['title']}: датчик {lux:.0f} лк > {HIGH} — свет выключен")
                set_room(key, False, log=False)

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
    table.setColumnCount(7)
    table.setHorizontalHeaderLabels(
        ["ID", "Время", "Комната", "Освещённость, лк", "Угол, °", "Состояние", "Событие"])
    table.setRowCount(len(rows))
    keys = ("id", "created_at", "room", "light_level", "angle", "state", "message")
    for i, row in enumerate(rows):
        for j, k in enumerate(keys):
            val = row[k]
            if k == "room":
                val = ROOMS[val]["title"] if val in ROOMS else val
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

t_sensors = QTimer(); t_sensors.timeout.connect(tick_sensors); t_sensors.start(3000)
t_energy = QTimer(); t_energy.timeout.connect(tick_energy); t_energy.start(1000)

for key in ROOMS:
    refresh_room(key)
update_all_button()
btn_mode.setText("Режим: Ручной")
btn_stat.setText("Статистика")

table.clear()
table.setRowCount(0)
table.setColumnCount(0)

tick_energy()

window.show()
sys.exit(app.exec())