import random
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QHeaderView)
import db

BASE = Path(__file__).parent
SPEED = 60          # 1 сек программы = 1 мин работы лампы (чтобы цифры росли на глазах)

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

btn_all = need(QPushButton, "pushButton_all")
btn_mode = need(QPushButton, "pushButton_switch")
btn_stat = need(QPushButton, "pushButton_statistics")
table = need(QTableWidget, "tableWidget_collection")

auto_mode = False

def state_of(lux):
    return "low" if lux < LOW else "high" if lux > HIGH else "normal"

def refresh_room(key):
    r = ROOMS[key]
    if r["on"]:
        r["lbl"].setText(f"{r['title']}: Включено")
        r["lbl"].setStyleSheet("color:#22c55e; font-weight:bold;")
        r["btn"].setText(r["on_text"])
    else:
        r["lbl"].setText(f"{r['title']}: Выключено")
        r["lbl"].setStyleSheet("color:#ef4444; font-weight:bold;")
        r["btn"].setText(r["off_text"])

def set_room(key, on, log=True):
    r = ROOMS[key]
    if r["on"] == on:
        return
    r["on"] = on
    refresh_room(key)
    if log:
        lux = round(random.uniform(320, 900) if on else random.uniform(0, 110), 1)
        mid = db.add_measurement(lux, random.randint(0, 180), state_of(lux))
        db.add_event(mid, f"{r['title']}: {'Включено' if on else 'Выключено'}")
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
        "Автономный режим — светом управляет датчик" if auto_mode else "Ручной режим")

def tick_energy():
    for r in ROOMS.values():
        if r["on"]:
            watts = r["power"] * random.uniform(0.92, 1.08)
            volts = random.uniform(218, 235)
            r["wh"] += watts * SPEED / 3600
            r["nrg"].setText(f"Потребление {r['place']}: {r['wh']:.1f} Вт·ч | "
                             f"{watts:.0f} Вт | {volts:.0f} В")
        else:
            r["nrg"].setText(f"Потребление {r['place']}: {r['wh']:.1f} Вт·ч | выключено")

def tick_auto():
    if not auto_mode:
        return
    lux = round(random.uniform(0, 1000), 1)
    st = state_of(lux)
    mid = db.add_measurement(lux, random.randint(0, 180), st)
    window.statusBar().showMessage(f"Датчик: {lux} лк — {st}")
    if st == "low":
        db.add_event(mid, f"Датчик: {lux} лк ниже порога {LOW} — свет включён")
        for k in ROOMS:
            set_room(k, True, log=False)
    elif st == "high":
        db.add_event(mid, f"Датчик: {lux} лк выше порога {HIGH} — свет выключен")
        for k in ROOMS:
            set_room(k, False, log=False)

def show_statistics():
    rows = db.last_records(50)
    table.clear()
    table.setColumnCount(6)
    table.setHorizontalHeaderLabels(
        ["ID", "Время", "Освещённость, лк", "Угол, °", "Состояние", "Событие"])
    table.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, key in enumerate(("id", "created_at", "light_level", "angle", "state", "message")):
            table.setItem(i, j, QTableWidgetItem(str(row[key])))
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    total = sum(r["wh"] for r in ROOMS.values())
    window.statusBar().showMessage(f"Записей: {len(rows)} | Всего израсходовано: {total:.1f} Вт·ч")

for key, r in ROOMS.items():
    r["btn"].clicked.connect(lambda checked=False, k=key: toggle_room(k))
btn_all.clicked.connect(toggle_all)
btn_mode.clicked.connect(toggle_mode)
btn_stat.clicked.connect(show_statistics)

t_energy = QTimer(); t_energy.timeout.connect(tick_energy); t_energy.start(1000)
t_auto = QTimer(); t_auto.timeout.connect(tick_auto); t_auto.start(3000)

for key in ROOMS:
    refresh_room(key)
update_all_button()
btn_mode.setText("Режим: Ручной")
tick_energy()
show_statistics()

window.show()
sys.exit(app.exec())