import csv
import json
import math
import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser
import threading
import urllib.request

APP_NAME = "Genshin Chest Hunter"
DB_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "GenshinChestHunter")
DB_PATH = os.path.join(DB_DIR, "chests.sqlite3")

# Regions are separated from the chest database so new regions can be added later.
REGIONS = {
    "Мондштадт": ["Город Мондштадт", "Долина Звёздопадов", "Вольфендом", "Винокурня «Рассвет»", "Нагорье ревущих ветров", "Драконий хребет", "Не распределён"],
    "Ли Юэ": ["Гавань Ли Юэ", "Долина Бишуй", "Устье реки Цюнцзи", "Облачное море", "Предместье Лиша", "Разлом", "Не распределён"],
    "Инадзума": ["Остров Наруками", "Каннадзука", "Ясиори", "Ватацуми", "Сэйрай", "Цуруми", "Энканомия", "Не распределён"],
    "Сумеру": ["Лес Авидья", "Долина Ардрави", "Земля Ашаван", "Джунгли Локапал", "Пустыня Колоннад", "Пустыня Хадрамавет", "Гавирех Ладжавард", "Царство Фарахкерт", "Не распределён"],
    "Фонтейн": ["Судебный округ Фонтейна", "Берега Белло", "Район Берилл", "Район Кур-де-Фонтейн", "Море древности", "Не распределён"],
    "Натлан": ["Долина Теквемекан", "Потомки Крон", "Народ Родников", "Клан Цветочного Пера", "Священная гора Теночциток", "Атокпан", "Не распределён"],
    "Нод-Край": ["Нод-Край", "Не распределён"],
    "Снежная": ["Снежная", "Не распределён"],
}

# Area IDs from the map-data repository's data/areas.json.
AREA_TO_REGION = {1: "Мондштадт", 2: "Ли Юэ", 3: "Инадзума", 4: "Сумеру",
                  8: "Фонтейн", 11: "Натлан", 13: "Нод-Край", 16: "Снежная"}
MAP_DATA_BASE = "https://raw.githubusercontent.com/kxxoling/genshin-map-data/main/data/teyvat/"
MAP_AREAS_URL = "https://raw.githubusercontent.com/kxxoling/genshin-map-data/main/data/areas.json"
CHEST_LABEL_TYPES = {17: "Обычный", 44: "Богатый", 45: "Драгоценный", 46: "Роскошный", 269: "Удивительный"}

CHEST_TYPES = ["Обычный", "Богатый", "Драгоценный", "Роскошный", "Удивительный"]
STATUSES = ["Не проверен", "Не собран", "Собран", "Проверить"]

def ensure_db():
    os.makedirs(DB_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS chests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            region TEXT NOT NULL,
            subregion TEXT NOT NULL DEFAULT '',
            name TEXT NOT NULL,
            chest_type TEXT NOT NULL DEFAULT 'Обычный',
            status TEXT NOT NULL DEFAULT 'Не проверен',
            x REAL,
            y REAL,
            notes TEXT DEFAULT '',
            source TEXT DEFAULT ''
        )
    """)
    # Migration: external_id keeps imported map points unique across repeated updates.
    columns = {row[1] for row in con.execute("PRAGMA table_info(chests)")}
    if "external_id" not in columns:
        con.execute("ALTER TABLE chests ADD COLUMN external_id TEXT")
    if "area_id" not in columns:
        con.execute("ALTER TABLE chests ADD COLUMN area_id INTEGER")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_chests_external_id ON chests(external_id)")
    con.commit()
    con.close()

class ChestHunter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Genshin Chest Hunter — Тейват")
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.configure(bg="#07110d")
        self.region = tk.StringVar(value="Мондштадт")
        self.subregion = tk.StringVar(value="Все участки")
        self.filter_status = tk.StringVar(value="Все статусы")
        self.filter_type = tk.StringVar(value="Все типы")
        self.search = tk.StringVar()
        self._style()
        self._build()
        self.refresh()

    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass

        # Dark graphite + emerald palette
        bg = "#07110d"
        panel = "#101d17"
        panel2 = "#16271e"
        green = "#39d98a"
        green_dark = "#16734a"
        text = "#e5f5eb"
        muted = "#91aa9a"
        border = "#294536"
