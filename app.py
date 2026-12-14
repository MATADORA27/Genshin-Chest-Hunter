import csv
import json
import math
import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser
import threading
import time
import urllib.request

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None
    ImageTk = None

APP_NAME = "Genshin Chest Hunter"
DB_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "GenshinChestHunter")
DB_PATH = os.path.join(DB_DIR, "chests.sqlite3")

# Regions are separated from the chest database so new regions can be added later.
REGIONS = {
    "Мондштадт": ["Город Мондштадт", "Долина Рассвета и Вольфендом", "Горы Светлой Короны", "Озеро Сидра", "Шепчущий лес", "Озеро Звездопадов", "Утёс Звездолова", "Горы Буревестника", "Мыс Веры", "Храм Тысячи ветров", "Спрингвейл", "Винокурня «Рассвет»", "Вольфендом", "Долина ветров", "Ущелье Дадаупа", "Мыс Клятв", "Пляж Сокола", "Риф Маска", "Логово Ужаса Бури", "Утёс Светлой Короны", "Драконий хребет", "Не распределён"],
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
MAP_LOCATIONS_URL = "https://raw.githubusercontent.com/kxxoling/genshin-map-data/main/data/teyvat/locations.json"

# Russian names for Mondstadt map locations in the public map snapshot.
MONDSTADT_LOCATION_NAMES = {
    "坠星山谷": "Долина Звёздопадов", "蒙德城": "Город Мондштадт",
    "果酒湖": "Озеро Сидра", "低语森林": "Шепчущий лес",
    "星落湖": "Озеро Звездопадов", "摘星崖": "Утёс Звездолова",
    "望风山地": "Горы Буревестника", "望风角": "Мыс Веры",
    "千风神殿": "Храм Тысячи ветров", "苍风高地": "Долина Рассвета и Вольфендом",
    "清泉镇": "Спрингвейл", "晨曦酒庄": "Винокурня «Рассвет»",
    "奔狼领": "Вольфендом", "风啸山坡": "Нагорье ревущих ветров",
    "风起地": "Долина ветров", "达达乌帕谷": "Ущелье Дадаупа",
    "誓言岬": "Мыс Клятв", "鹰翔海滩": "Пляж Сокола",
    "马斯克礁": "Риф Маска", "明冠山地": "Горы Светлой Короны",
    "风龙废墟": "Логово Ужаса Бури", "明冠峡": "Утёс Светлой Короны",
    "龙脊雪山": "Драконий хребет",
}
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
    con.execute("""
        CREATE TABLE IF NOT EXISTS player_position (
            region TEXT PRIMARY KEY,
            x REAL NOT NULL,
            y REAL NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.commit()
    con.close()

def build_location_index(location_rows):
    """Return Mondstadt map rectangles, including nested named subareas."""
    entries = []
    def visit(node, inherited_area=None, parent_name=None, depth=0):
        area_id = node.get("areaId", inherited_area)
        bounds = node.get("bounds")
        if area_id == 1 and isinstance(bounds, list) and len(bounds) == 4:
            entries.append({
                "bounds": tuple(float(v) for v in bounds),
                "name": MONDSTADT_LOCATION_NAMES.get(node.get("name", "")),
                "parent": parent_name,
                "depth": depth,
                "area": abs((float(bounds[2])-float(bounds[0])) * (float(bounds[3])-float(bounds[1]))),
            })
        next_parent = node.get("name", parent_name) if node.get("areaId") == 1 else parent_name
        for child in node.get("children", []) or []:
            visit(child, area_id, next_parent, depth + 1)
    for row in location_rows:
        visit(row)
    return entries

def find_mondstadt_subregion(x, y, location_index):
    """Pick the smallest official map rectangle containing the chest point."""
    matches = []
    for item in location_index:
        left, top, right, bottom = item["bounds"]
        if left <= x <= right and top <= y <= bottom:
            matches.append(item)
    if not matches:
        return "Не распределён"
    # The smallest rectangle is the most specific named place.
    matches.sort(key=lambda item: (item["area"], -item["depth"]))
    for item in matches:
        if item["name"]:
            return item["name"]
    return "Не распределён"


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
        self.on_region()  # Initialize the area dropdown on first launch.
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

        s.configure(".", font=("Segoe UI", 10), background=bg, foreground=text)
        s.configure("TFrame", background=bg)
        s.configure("TLabelframe", background=bg, foreground=green, bordercolor=border)
        s.configure("TLabelframe.Label", background=bg, foreground=green, font=("Segoe UI", 10, "bold"))
        s.configure("TLabel", background=bg, foreground=text)
        s.configure("Header.TLabel", font=("Segoe UI", 21, "bold"), foreground=green, background=bg)
        s.configure("Muted.TLabel", font=("Segoe UI", 10), foreground=muted, background=bg)
        s.configure("Stat.TLabel", font=("Segoe UI", 13, "bold"), foreground=green, background=panel, padding=10)

        s.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8,
                    background=panel2, foreground=text, bordercolor=border)
        s.map("TButton",
              background=[("active", green_dark), ("pressed", green_dark)],
              foreground=[("active", "#ffffff"), ("pressed", "#ffffff")])

        s.configure("TEntry", fieldbackground=panel, foreground=text,
                    insertcolor=green, bordercolor=border)
        s.configure("TCombobox", fieldbackground=panel, background=panel2,
                    foreground=text, arrowcolor=green, bordercolor=border)
        s.map("TCombobox", fieldbackground=[("readonly", panel)],
              foreground=[("readonly", text)], background=[("active", green_dark)])

        s.configure("Treeview", rowheight=30, font=("Segoe UI", 10),
                    background=panel, fieldbackground=panel, foreground=text,
                    bordercolor=border)
        s.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"),
                    background=green_dark, foreground="#ffffff", relief="flat")
        s.map("Treeview", background=[("selected", "#205c3e")],
              foreground=[("selected", "#ffffff")])
    def _build(self):
        top = ttk.Frame(self, padding=(18, 14))
        top.pack(fill="x")
        ttk.Label(top, text="GENSHIN CHEST HUNTER", style="Header.TLabel").pack(anchor="w")
        ttk.Label(top, text="Единая база сундуков Тейвата • отдельный прогресс каждого региона", style="Muted.TLabel").pack(anchor="w", pady=(2, 10))

        selector = ttk.LabelFrame(self, text="Регион и участок", padding=10)
        selector.pack(fill="x", padx=18, pady=(0, 10))
        ttk.Label(selector, text="Регион:").pack(side="left")
        self.region_box = ttk.Combobox(selector, textvariable=self.region, values=list(REGIONS), state="readonly", width=18)
        self.region_box.pack(side="left", padx=(6, 18))
        self.region_box.bind("<<ComboboxSelected>>", self.on_region)
        ttk.Label(selector, text="Участок:").pack(side="left")
        self.sub_box = ttk.Combobox(selector, textvariable=self.subregion, state="readonly", width=28)
        self.sub_box.pack(side="left", padx=6)
        self.sub_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(selector, text="Открыть интерактивную карту", command=self.open_map).pack(side="right")
        ttk.Button(selector, text="Загрузить базу карты", command=self.import_official_data).pack(side="right", padx=8)

        stats = ttk.Frame(self)
        stats.pack(fill="x", padx=18, pady=(0, 10))
        self.stat_total = ttk.Label(stats, text="Всего: 0", style="Stat.TLabel")
        self.stat_done = ttk.Label(stats, text="Собрано: 0", style="Stat.TLabel")
        self.stat_left = ttk.Label(stats, text="Осталось: 0", style="Stat.TLabel")
        self.stat_pct = ttk.Label(stats, text="Прогресс: 0%", style="Stat.TLabel")
        for w in (self.stat_total, self.stat_done, self.stat_left, self.stat_pct):
            w.pack(side="left", padx=(0, 8), fill="x", expand=True)

        filters = ttk.Frame(self, padding=(18, 0, 18, 8))
        filters.pack(fill="x")
        ttk.Label(filters, text="Статус:").pack(side="left")
        status_box = ttk.Combobox(filters, textvariable=self.filter_status, values=["Все статусы"] + STATUSES, state="readonly", width=15)
        status_box.pack(side="left", padx=5)
        status_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(filters, text="Тип:").pack(side="left", padx=(12, 0))
        type_box = ttk.Combobox(filters, textvariable=self.filter_type, values=["Все типы"] + CHEST_TYPES, state="readonly", width=15)
        type_box.pack(side="left", padx=5)
        type_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(filters, text="Поиск:").pack(side="left", padx=(12, 0))
        search_entry = ttk.Entry(filters, textvariable=self.search, width=24)
        search_entry.pack(side="left", padx=5)
        search_entry.bind("<KeyRelease>", lambda e: self.refresh())

        table_frame = ttk.Frame(self, padding=(18, 0, 18, 8))
        table_frame.pack(fill="both", expand=True)
        cols = ("id", "name", "subregion", "type", "status", "coords", "notes")
        self.table = ttk.Treeview(table_frame, columns=cols, show="headings", selectmode="browse")
        headings = {"id":"ID", "name":"Сундук / ориентир", "subregion":"Участок", "type":"Тип", "status":"Статус", "coords":"Координаты карты", "notes":"Заметки"}
        widths = {"id":55, "name":250, "subregion":180, "type":130, "status":130, "coords":140, "notes":250}
        for c in cols:
            self.table.heading(c, text=headings[c])
            self.table.column(c, width=widths[c], anchor="w")
        self.table.column("id", anchor="center")
        self.table.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.tag_configure("done", foreground="#55e69a")
        self.table.tag_configure("left", foreground="#f2bd62")
        self.table.tag_configure("check", foreground="#79b8ff")

        # Two action rows prevent controls from being clipped on narrower screens.
        actions = ttk.Frame(self, padding=(18, 4, 18, 8))
        actions.pack(fill="x")
        actions_top = ttk.Frame(actions)
        actions_top.pack(fill="x", pady=(0, 5))
        actions_bottom = ttk.Frame(actions)
        actions_bottom.pack(fill="x")

        ttk.Button(actions_top, text="+ Добавить точку", command=self.add_chest).pack(side="left", padx=(0, 6))
        ttk.Button(actions_top, text="Изменить", command=self.edit_chest).pack(side="left", padx=6)
        ttk.Button(actions_top, text="Отметить собранным", command=self.mark_done).pack(side="left", padx=6)
        ttk.Button(actions_top, text="Удалить", command=self.delete_chest).pack(side="left", padx=6)
        ttk.Button(actions_top, text="Карта сундуков", command=self.open_chest_map).pack(side="left", padx=6)
        ttk.Button(actions_top, text="Проверка экрана", command=self.open_screen_check).pack(side="left", padx=6)

        ttk.Button(actions_bottom, text="Построить порядок обхода", command=self.route_order).pack(side="left", padx=(0, 6))
        ttk.Button(actions_bottom, text="Экспорт CSV", command=self.export_csv).pack(side="right", padx=6)
        ttk.Button(actions_bottom, text="Импорт CSV", command=self.import_csv).pack(side="right", padx=6)

        footer = ttk.Label(self, text="Источник координат: снимок официальной интерактивной карты HoYoverse. Импортируй базу кнопкой «Загрузить базу карты».", style="Muted.TLabel")
        footer.pack(anchor="w", padx=20, pady=(0, 10))

    def db(self):
        return sqlite3.connect(DB_PATH)

    def on_region(self, _=None):
        opts = ["Все участки"] + REGIONS.get(self.region.get(), [])
        self.sub_box["values"] = opts
        self.subregion.set("Все участки")
        self.refresh()

    def open_map(self):
        webbrowser.open("https://act.hoyolab.com/ys/app/interactive-map/index.html")

    def import_official_data(self):
        """Download official interactive-map snapshots and import chest markers.

        Existing statuses are preserved when the same upstream point ID is seen again.
        This imports chest markers from the main Teyvat map; separate underground maps
        are intentionally not mixed into the same coordinate space.
        """
        if not messagebox.askyesno(
            "Загрузка базы сундуков",
            "Загрузить актуальные данные сундуков из открытого снимка официальной интерактивной карты?\n\n"
            "Повторный импорт обновит координаты, но сохранит твои статусы «Собран».\n"
            "Для загрузки требуется подключение к интернету."
        ):
            return
        self.import_button_state = []
        for child in self.winfo_children():
            pass
        messagebox.showinfo("Загрузка", "Загрузка началась. Это может занять некоторое время.")
        threading.Thread(target=self._download_and_import, daemon=True).start()

    def _download_json(self, url):
        request = urllib.request.Request(url, headers={"User-Agent": "GenshinChestHunter/1.0"})
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))

    def _download_and_import(self):
        try:
            labels = self._download_json(MAP_DATA_BASE + "labels.json")
            areas = self._download_json(MAP_AREAS_URL)
            locations = self._download_json(MAP_LOCATIONS_URL)
            mondstadt_locations = build_location_index(locations)
            area_names = {int(a["id"]): a.get("name", "") for a in areas}
            chest_names = {}
            def walk(nodes):
                for node in nodes:
                    node_id = int(node.get("id", -1))
                    if node_id in CHEST_LABEL_TYPES:
                        chest_names[node_id] = CHEST_LABEL_TYPES[node_id]
                    for child in node.get("children", []) or []:
                        walk([child])
            walk(labels)

            points_url = MAP_DATA_BASE + "points.json"
            request = urllib.request.Request(points_url, headers={"User-Agent": "GenshinChestHunter/1.0"})
            with urllib.request.urlopen(request, timeout=90) as response:
                raw = response.read().decode("utf-8")
            # points.json is JSON Lines in the upstream snapshot; accept a JSON array too.
            stripped = raw.strip()
            if stripped.startswith("["):
                point_rows = json.loads(stripped)
            else:
                point_rows = [json.loads(line) for line in raw.splitlines() if line.strip()]

            imported = 0
            skipped = 0
            con = self.db()
            try:
                for point in point_rows:
                    label_id = int(point.get("labelId", -1))
                    area_id = int(point.get("areaId", 0) or 0)
                    region_name = AREA_TO_REGION.get(area_id)
                    if label_id not in chest_names or not region_name:
                        skipped += 1
                        continue
                    if point.get("x") is None or point.get("y") is None or point.get("id") is None:
                        skipped += 1
                        continue
                    external_id = str(point["id"])
                    area_name = area_names.get(area_id, "")
                    subregion = find_mondstadt_subregion(float(point["x"]), float(point["y"]), mondstadt_locations) if region_name == "Мондштадт" else "Не распределён"
                    display_name = f"Сундук #{external_id}"
                    note = "Точка из снимка официальной интерактивной карты"
                    con.execute("""
                        INSERT INTO chests
                            (region, subregion, name, chest_type, status, x, y, notes, source, external_id, area_id)
                        VALUES (?, ?, ?, ?, 'Не собран', ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(external_id) DO UPDATE SET
                            region=excluded.region,
                            subregion=excluded.subregion,
                            name=excluded.name,
                            chest_type=excluded.chest_type,
                            x=excluded.x,
                            y=excluded.y,
                            notes=excluded.notes,
                            source=excluded.source,
                            area_id=excluded.area_id
                    """, (region_name, subregion, display_name, chest_names[label_id],
                          float(point["x"]), float(point["y"]), note,
                          "kxxoling/genshin-map-data (official map snapshot)", external_id, area_id))
                    imported += 1
                con.commit()
            finally:
                con.close()
            self.after(0, lambda: self._import_finished(imported, skipped, None))
        except Exception as exc:
            self.after(0, lambda error=str(exc): self._import_finished(0, 0, error))

    def _import_finished(self, imported, skipped, error):
        self.refresh()
        if error:
            messagebox.showerror("Ошибка загрузки базы", "Не удалось загрузить данные карты:\n" + error)
        else:
            messagebox.showinfo(
                "Импорт завершён",
                f"Обработано и добавлено/обновлено сундуков: {imported}\n"
                f"Пропущено точек других типов или без региона: {skipped}\n\n"
                "Для Мондштадта участки определяются по официальным прямоугольникам карты. Статусы ранее импортированных сундуков сохранены."
            )

    def rows(self):
        con = self.db()
        q = "SELECT id,name,subregion,chest_type,status,x,y,notes FROM chests WHERE region=?"
        args = [self.region.get()]
        if self.subregion.get() != "Все участки":
            q += " AND subregion=?"; args.append(self.subregion.get())
        if self.filter_status.get() != "Все статусы":
            q += " AND status=?"; args.append(self.filter_status.get())
        if self.filter_type.get() != "Все типы":
            q += " AND chest_type=?"; args.append(self.filter_type.get())
        if self.search.get().strip():
            q += " AND (name LIKE ? OR notes LIKE ?)"; term = "%" + self.search.get().strip() + "%"
            args.extend([term, term])
        q += " ORDER BY subregion,name"
        result = con.execute(q, args).fetchall()
        con.close()
        return result

    def refresh(self):
        if not hasattr(self, "table"): return
        for item in self.table.get_children(): self.table.delete(item)
        rows = self.rows()
        for r in rows:
            x, y = r[5], r[6]
            coords = f"{x:g}, {y:g}" if x is not None and y is not None else "не заданы"
            tag = "done" if r[4] == "Собран" else ("check" if r[4] == "Проверить" else "left")
            self.table.insert("", "end", values=(r[0],r[1],r[2],r[3],r[4],coords,r[7]), tags=(tag,))
        con = self.db()
        total, done = con.execute("SELECT COUNT(*), SUM(CASE WHEN status='Собран' THEN 1 ELSE 0 END) FROM chests WHERE region=?", (self.region.get(),)).fetchone()
        con.close()
        done = done or 0
        left = total - done
        pct = round(done * 100 / total) if total else 0
        self.stat_total.config(text=f"Всего: {total}")
        self.stat_done.config(text=f"Собрано: {done}")
        self.stat_left.config(text=f"Не собрано/не проверено: {left}")
        self.stat_pct.config(text=f"Прогресс: {pct}%")

    def selected_id(self):
        sel = self.table.selection()
        if not sel:
            messagebox.showinfo("Выбор сундука", "Сначала выбери сундук в списке.")
            return None
        return int(self.table.item(sel[0], "values")[0])

    def chest_dialog(self, title, initial=None):
        win = tk.Toplevel(self)
        win.title(title); win.transient(self); win.grab_set(); win.resizable(False, False)
        fields = {}
        labels = [("Название / ориентир","name"),("Участок","subregion"),("Тип сундука","chest_type"),("Статус","status"),("Координата X","x"),("Координата Y","y"),("Заметки","notes"),("Источник данных","source")]
        for i,(label,key) in enumerate(labels):
            ttk.Label(win,text=label).grid(row=i,column=0,sticky="w",padx=10,pady=5)
            if key == "subregion":
                w=ttk.Combobox(win,values=REGIONS[self.region.get()],state="readonly",width=34)
            elif key == "chest_type":
                w=ttk.Combobox(win,values=CHEST_TYPES,state="readonly",width=34)
            elif key == "status":
                w=ttk.Combobox(win,values=STATUSES,state="readonly",width=34)
            else:
                w=ttk.Entry(win,width=37)
            w.grid(row=i,column=1,padx=10,pady=5)
            default = {"name":"","subregion":self.subregion.get() if self.subregion.get()!="Все участки" else REGIONS[self.region.get()][0],"chest_type":"Обычный","status":"Не проверен","x":"","y":"","notes":"","source":""}
            val = initial.get(key) if initial else default[key]
            if isinstance(w, ttk.Combobox): w.set(val or default[key])
            else: w.insert(0, "" if val is None else str(val))
            fields[key]=w
        result={}
        def save():
            for key,w in fields.items():
                result[key]=w.get().strip()
            if not result["name"]:
                messagebox.showerror("Ошибка","Укажи название или ориентир.",parent=win); return
            for key in ("x","y"):
                if result[key]:
                    try: result[key]=float(result[key].replace(",","."))
                    except ValueError:
                        messagebox.showerror("Ошибка",f"Координата {key.upper()} должна быть числом.",parent=win); return
                else: result[key]=None
            win.destroy()
        btn=ttk.Button(win,text="Сохранить",command=save)
        btn.grid(row=len(labels),column=1,sticky="e",padx=10,pady=12)
        self.wait_window(win)
        return result if result else None

    def add_chest(self):
        data=self.chest_dialog("Добавить точку")
        if not data: return
        con=self.db()
        con.execute("INSERT INTO chests(region,subregion,name,chest_type,status,x,y,notes,source) VALUES(?,?,?,?,?,?,?,?,?)",
                    (self.region.get(),data["subregion"],data["name"],data["chest_type"],data["status"],data["x"],data["y"],data["notes"],data["source"]))
        con.commit(); con.close(); self.refresh()

    def edit_chest(self):
        cid=self.selected_id()
        if cid is None: return
        con=self.db(); row=con.execute("SELECT name,subregion,chest_type,status,x,y,notes,source FROM chests WHERE id=?",(cid,)).fetchone(); con.close()
        keys=["name","subregion","chest_type","status","x","y","notes","source"]
        data=self.chest_dialog("Изменить точку",dict(zip(keys,row)))
        if not data:return
        con=self.db(); con.execute("UPDATE chests SET subregion=?,name=?,chest_type=?,status=?,x=?,y=?,notes=?,source=? WHERE id=?",
            (data["subregion"],data["name"],data["chest_type"],data["status"],data["x"],data["y"],data["notes"],data["source"],cid))
        con.commit(); con.close(); self.refresh()

    def mark_done(self):
        cid=self.selected_id()
        if cid is None:return
        con=self.db(); con.execute("UPDATE chests SET status='Собран' WHERE id=?",(cid,)); con.commit(); con.close(); self.refresh()

    def delete_chest(self):
        cid=self.selected_id()
        if cid is None:return
        if messagebox.askyesno("Удалить точку","Удалить выбранную запись?"):
            con=self.db(); con.execute("DELETE FROM chests WHERE id=?",(cid,)); con.commit(); con.close(); self.refresh()

    def import_csv(self):
        path=filedialog.askopenfilename(filetypes=[("CSV","*.csv")])
        if not path:return
        count=0
        try:
            with open(path,"r",encoding="utf-8-sig",newline="") as f:
                reader=csv.DictReader(f)
                required={"region","subregion","name","chest_type","status"}
                if not required.issubset(set(reader.fieldnames or [])):
                    raise ValueError("В CSV не хватает обязательных колонок: "+", ".join(sorted(required)))
                con=self.db()
                for r in reader:
                    region=r.get("region","").strip()
                    if region not in REGIONS: continue
                    x=float(r["x"]) if r.get("x","").strip() else None
                    y=float(r["y"]) if r.get("y","").strip() else None
                    con.execute("INSERT INTO chests(region,subregion,name,chest_type,status,x,y,notes,source) VALUES(?,?,?,?,?,?,?,?,?)",
                        (region,r.get("subregion",""),r.get("name",""),r.get("chest_type","Обычный"),r.get("status","Не проверен"),x,y,r.get("notes",""),r.get("source","")))
                    count+=1
                con.commit();con.close()
            self.refresh();messagebox.showinfo("Импорт завершён",f"Добавлено записей: {count}")
        except Exception as e: messagebox.showerror("Ошибка импорта",str(e))

    def export_csv(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile=f"{self.region.get()}_chests.csv")
        if not path:return
        con=self.db()
        rows=con.execute("SELECT region,subregion,name,chest_type,status,x,y,notes,source FROM chests WHERE region=?",(self.region.get(),)).fetchall()
        con.close()
        headers=["region","subregion","name","chest_type","status","x","y","notes","source"]
        with open(path,"w",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f);w.writerow(headers);w.writerows(rows)
        messagebox.showinfo("Экспорт",f"Сохранено записей: {len(rows)}")


    def open_chest_map(self):
        """Show chest markers over official Teyvat map tiles (Mondstadt supported)."""
        if Image is None:
            messagebox.showerror(
                "Не найден Pillow",
                "Для отображения настоящей карты нужен пакет Pillow.\n"
                "Добавь Pillow из requirements.txt в сборку и пересобери приложение."
            )
            return

        con = self.db()
        query = """SELECT id, name, subregion, chest_type, status, x, y
                   FROM chests WHERE region=? AND x IS NOT NULL AND y IS NOT NULL"""
        args = [self.region.get()]
        if self.subregion.get() != "Все участки":
            query += " AND subregion=?"
            args.append(self.subregion.get())
        query += " ORDER BY id"
        rows = con.execute(query, args).fetchall()
        con.close()
        if not rows:
            messagebox.showinfo("Карта сундуков", "Для выбранного региона или участка пока нет точек с координатами.")
            return
        if self.region.get() != "Мондштадт":
            messagebox.showinfo(
                "Карта региона",
                "Подложка настоящей карты сейчас подключается для Мондштадта. "
                "Для остальных регионов пока доступна координатная схема."
            )
            return

        win = tk.Toplevel(self)
        win.title("Карта сундуков — " + self.region.get())
        win.geometry("1120x780")
        win.minsize(760, 560)
        win.configure(bg="#07110d")

        header = ttk.Frame(win, padding=(12, 9))
        header.pack(fill="x")
        ttk.Label(header, text="Карта сундуков — Мондштадт", font=("Segoe UI", 15, "bold")).pack(side="left")
        ttk.Label(header, text=f"Точек: {len(rows)}  •  Участок: {self.subregion.get()}").pack(side="right")
        note = ttk.Label(
            win,
            text="Настоящая подложка официальной интерактивной карты. Перетаскивай карту мышью; колёсико меняет масштаб.",
            wraplength=1050
        )
        note.pack(anchor="w", padx=14, pady=(0, 6))

        canvas_frame = tk.Frame(win, bg="#07110d", padx=8, pady=4)
        canvas_frame.pack(fill="both", expand=True)
        canvas = tk.Canvas(canvas_frame, bg="#0b1812", highlightthickness=1, highlightbackground="#294536")
        canvas.pack(fill="both", expand=True)
        details = ttk.Label(win, text="Нажми на точку, чтобы посмотреть сведения о сундуке.", padding=(12, 7))
        details.pack(fill="x")
        controls = ttk.Frame(win, padding=(10, 4, 10, 10))
        controls.pack(fill="x")
        ttk.Label(controls, text="● Несобранный", foreground="#f06b62").pack(side="left", padx=8)
        ttk.Label(controls, text="● Собран", foreground="#39d98a").pack(side="left", padx=8)
        ttk.Label(controls, text="● Проверить", foreground="#79b8ff").pack(side="left", padx=8)
        ttk.Button(controls, text="Построить маршрут", command=lambda: build_map_route()).pack(side="right", padx=(6, 0))
        ttk.Button(controls, text="Отметить выбранный собранным", command=lambda: mark_selected_done()).pack(side="right")
        ttk.Button(controls, text="Указать положение персонажа", command=lambda: toggle_player_placement()).pack(side="left", padx=(8, 0))
        ttk.Button(controls, text="Живое отслеживание", command=lambda: open_live_tracking()).pack(side="left", padx=(6, 0))
        ttk.Button(controls, text="Сбросить положение", command=lambda: clear_player_position()).pack(side="left", padx=(6, 0))

        con = self.db()
        saved_position = con.execute(
            "SELECT x, y FROM player_position WHERE region=?", (self.region.get(),)
        ).fetchone()
        con.close()

        state = {"selected": None, "photo": None, "base": None, "map_origin": None,
                 "zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0, "drag": None, "ready": False,
                 "route": [], "route_visible": False,
                 "player_position": tuple(saved_position) if saved_position else None,
                 "placing_player": False, "transform": None,
                 "live_tracking": False, "live_after_id": None}
        point_items = {}
        tile_cache_dir = os.path.join(DB_DIR, "map_tiles")
        os.makedirs(tile_cache_dir, exist_ok=True)
        meta_url = "https://raw.githubusercontent.com/kxxoling/genshin-map-data/main/data/teyvat/meta.json"

        def load_map_tiles():
            """Load a bounded, cached set of official Teyvat tiles; keep chest map usable offline."""
            import concurrent.futures
            import io
            import json
            import math
            import urllib.request
            from PIL import Image, ImageDraw

            def ui_status(message):
                try:
                    win.after(0, lambda msg=message: note.configure(text=msg))
                except Exception:
                    pass

            cache_meta = os.path.join(tile_cache_dir, "meta.json")
            meta = None
            try:
                request = urllib.request.Request(
                    meta_url,
                    headers={"User-Agent": "Mozilla/5.0", "Referer": "https://act.mihoyo.com/"}
                )
                with urllib.request.urlopen(request, timeout=12) as response:
                    meta = json.loads(response.read().decode("utf-8"))
                with open(cache_meta, "w", encoding="utf-8") as f:
                    json.dump(meta, f)
            except Exception:
                try:
                    with open(cache_meta, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                except Exception:
                    meta = None

            # If metadata is unavailable, still show all chest markers on a local
            # coordinate canvas instead of leaving the map window completely blank.
            if not meta:
                xs = [float(r[5]) for r in rows]
                ys = [float(r[6]) for r in rows]
                scale = 0.25
                origin_x = origin_y = 0.0
                margin = 500.0
                tx0 = math.floor((min(xs) - margin) * scale / 256)
                ty0 = math.floor((min(ys) - margin) * scale / 256)
                tx1 = math.floor((max(xs) + margin) * scale / 256)
                ty1 = math.floor((max(ys) + margin) * scale / 256)
                fallback = Image.new("RGB", ((tx1-tx0+1)*256, (ty1-ty0+1)*256), "#14251d")
                d = ImageDraw.Draw(fallback)
                for x in range(0, fallback.width, 256):
                    d.line((x, 0, x, fallback.height), fill="#294536")
                for y in range(0, fallback.height, 256):
                    d.line((0, y, fallback.width, y), fill="#294536")
                def apply_fallback():
                    if not win.winfo_exists():
                        return
                    state["base"] = fallback
                    state["map_origin"] = (origin_x, origin_y, scale, tx0, ty0)
                    state["ready"] = True
                    draw_map()
                    note.configure(
                        text="Не удалось получить метаданные карты. Показана локальная координатная схема; "
                             "маркеры и прогресс доступны. Проверь интернет и перезапусти карту."
                    )
                win.after(0, apply_fallback)
                return

            try:
                origin_x, origin_y = map(float, meta["origin"])
                # z=-2 is a useful balance between detail and download size.
                zoom_level = -2
                map_scale = 2 ** zoom_level
                xs = [float(r[5]) for r in rows]
                ys = [float(r[6]) for r in rows]
                # Add a generous border so the user can pan around the edge points.
                margin_world = 650.0
                px0 = (min(xs) + origin_x - margin_world) * map_scale
                py0 = (min(ys) + origin_y - margin_world) * map_scale
                px1 = (max(xs) + origin_x + margin_world) * map_scale
                py1 = (max(ys) + origin_y + margin_world) * map_scale
                tx0, ty0 = math.floor(px0 / 256), math.floor(py0 / 256)
                tx1, ty1 = math.floor(px1 / 256), math.floor(py1 / 256)

                # Clamp to the official map tile pyramid bounds.
                total_w, total_h = map(int, meta["totalSize"])
                cols = max(1, int(total_w * map_scale / 256))
                tile_rows = max(1, int(total_h * map_scale / 256))
                tx0, ty0 = max(0, tx0), max(0, ty0)
                tx1, ty1 = min(cols - 1, tx1), min(tile_rows - 1, ty1)
                if tx1 < tx0 or ty1 < ty0:
                    raise ValueError("Координаты сундуков вне границ официальной карты.")

                suffix = f"{'N' if zoom_level < 0 else 'P'}{abs(zoom_level)}"
                version = str(meta.get("mapVersion", "current"))
                url_template = meta.get("cdnTileUrlTemplate") or (
                    "https://act-webstatic.mihoyo.com/ys-map-op/map/{mapId}/{mapVersion}/"
                    "{x}_{y}_{suffix}.webp"
                )
                tile_jobs = [
                    (x, y, os.path.join(tile_cache_dir, f"{version}_{x}_{y}_{suffix}.webp"))
                    for y in range(ty0, ty1 + 1)
                    for x in range(tx0, tx1 + 1)
                ]
                ui_status(f"Загружаю подложку: {len(tile_jobs)} тайлов. Уже сохранённые тайлы будут взяты из кэша.")

                def get_tile(job):
                    x, y, path = job
                    if os.path.isfile(path):
                        try:
                            with Image.open(path) as cached:
                                return x, y, cached.convert("RGB"), None
                        except Exception:
                            try:
                                os.remove(path)
                            except OSError:
                                pass
                    url = url_template.format(
                        mapId=meta.get("mapId", 2),
                        mapVersion=version, x=x, y=y, suffix=suffix
                    )
                    last_error = None
                    for attempt in range(3):
                        try:
                            req = urllib.request.Request(
                                url,
                                headers={
                                    "User-Agent": "Mozilla/5.0",
                                    "Referer": "https://act.mihoyo.com/"
                                }
                            )
                            with urllib.request.urlopen(req, timeout=15) as response:
                                data = response.read()
                            with Image.open(io.BytesIO(data)) as tile:
                                tile = tile.convert("RGB")
                            try:
                                tile.save(path, format="WEBP", quality=92)
                            except Exception:
                                pass
                            return x, y, tile, None
                        except Exception as exc:
                            last_error = exc
                            time.sleep(0.6 * (attempt + 1))
                    return x, y, None, str(last_error)

                tiles = {}
                errors = []
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                    futures = [pool.submit(get_tile, job) for job in tile_jobs]
                    for completed, future in enumerate(concurrent.futures.as_completed(futures), 1):
                        x, y, tile, error = future.result()
                        if tile is not None:
                            tiles[(x, y)] = tile
                        elif error:
                            errors.append(f"{x}_{y}: {error}")
                        if completed % 8 == 0 or completed == len(futures):
                            ui_status(
                                f"Загрузка карты: {completed}/{len(futures)} тайлов; "
                                f"из кэша и сети получено {len(tiles)}."
                            )

                mosaic = Image.new(
                    "RGB", ((tx1-tx0+1)*256, (ty1-ty0+1)*256), "#14251d"
                )
                for (x, y), tile in tiles.items():
                    if tile.size != (256, 256):
                        tile = tile.resize((256, 256), Image.Resampling.LANCZOS)
                    mosaic.paste(tile, ((x-tx0)*256, (y-ty0)*256))

                def apply_map():
                    if not win.winfo_exists():
                        return
                    state["base"] = mosaic
                    state["map_origin"] = (origin_x, origin_y, map_scale, tx0, ty0)
                    state["ready"] = True
                    draw_map()
                    if errors:
                        note.configure(
                            text=f"Карта загружена частично: {len(tiles)}/{len(tile_jobs)} тайлов. "
                                 "Недостающие области показаны тёмным фоном; повторный запуск попробует "
                                 "докачать их. Маркеры и статусы сохранены."
                        )
                    else:
                        note.configure(
                            text=f"Карта загружена: {len(tiles)} тайлов. Перетаскивай карту мышью; "
                                 "колёсико меняет масштаб."
                        )
                win.after(0, apply_map)

            except Exception as exc:
                # A failed online basemap must never make the chest map unusable.
                xs = [float(r[5]) for r in rows]
                ys = [float(r[6]) for r in rows]
                scale = 0.25
                margin = 500.0
                tx0 = math.floor((min(xs)-margin)*scale/256)
                ty0 = math.floor((min(ys)-margin)*scale/256)
                tx1 = math.floor((max(xs)+margin)*scale/256)
                ty1 = math.floor((max(ys)+margin)*scale/256)
                fallback = Image.new("RGB", ((tx1-tx0+1)*256, (ty1-ty0+1)*256), "#14251d")
                d = ImageDraw.Draw(fallback)
                for x in range(0, fallback.width, 256):
                    d.line((x, 0, x, fallback.height), fill="#294536")
                for y in range(0, fallback.height, 256):
                    d.line((0, y, fallback.width, y), fill="#294536")
                def apply_error_fallback():
                    if not win.winfo_exists():
                        return
                    state["base"] = fallback
                    state["map_origin"] = (0.0, 0.0, scale, tx0, ty0)
                    state["ready"] = True
                    draw_map()
                    note.configure(
                        text=f"Подложка не загрузилась ({type(exc).__name__}: {exc}). "
                             "Показана локальная схема с сундуками; проверь интернет и повтори запуск."
                    )
                win.after(0, apply_error_fallback)

        def set_player_position_from_click(event):
            if not state["placing_player"]:
                return "break"
            tr = state.get("transform")
            if not tr:
                note.configure(text="Карта ещё загружается. Подожди появления подложки и попробуй снова.")
                return "break"

            # Tk canvas events are in widget coordinates. Convert to canvas
            # coordinates, then test against the exact displayed map image bounds.
            click_x = canvas.canvasx(event.x)
            click_y = canvas.canvasy(event.y)
            left, top = tr["ox"], tr["oy"]
            right = left + tr["rendered_width"]
            bottom = top + tr["rendered_height"]

            if not (left <= click_x <= right and top <= click_y <= bottom):
                note.configure(
                    text=f"Клик вне изображения карты (клик {click_x:.0f},{click_y:.0f}; "
                         f"карта {left:.0f},{top:.0f}–{right:.0f},{bottom:.0f}). "
                         "Нажми внутри изображения."
                )
                return "break"

            # Invert the same transform used to draw the map. Include tile-origin
            # offsets (tx0/ty0), which are essential for world-coordinate mapping.
            local_x = (click_x - left) / tr["display_scale"]
            local_y = (click_y - top) / tr["display_scale"]
            world_x = (local_x + tr["tx0"] * 256) / tr["map_scale"] - tr["origin_x"]
            world_y = (local_y + tr["ty0"] * 256) / tr["map_scale"] - tr["origin_y"]

            state["player_position"] = (world_x, world_y)
            state["placing_player"] = False
            con = self.db()
            con.execute(
                "INSERT INTO player_position(region, x, y, updated_at) VALUES(?,?,?,CURRENT_TIMESTAMP) "
                "ON CONFLICT(region) DO UPDATE SET x=excluded.x, y=excluded.y, updated_at=CURRENT_TIMESTAMP",
                (self.region.get(), world_x, world_y)
            )
            con.commit()
            con.close()
            note.configure(
                text=f"ЗЕЛЁНЫЙ МАРКЕР УСТАНОВЛЕН: X={world_x:.1f}, Y={world_y:.1f}. "
                     "Координаты сохранены для региона {self.region.get()}."
            )
            canvas.configure(cursor="")
            draw_map()
            return "break"

        def draw_map(_event=None):
            if not state["ready"] or state["base"] is None:
                return
            canvas.delete("all")
            point_items.clear()
            width = max(canvas.winfo_width(), 500)
            height = max(canvas.winfo_height(), 350)
            base = state["base"]
            fit = min((width-30)/base.width, (height-30)/base.height)
            display_scale = fit * state["zoom"]
            image = base.resize((max(1, int(base.width*display_scale)), max(1, int(base.height*display_scale))), Image.Resampling.LANCZOS)
            state["photo"] = ImageTk.PhotoImage(image)
            ox = (width-image.width)/2 + state["pan_x"]
            oy = (height-image.height)/2 + state["pan_y"]
            map_image_item = canvas.create_image(ox, oy, image=state["photo"], anchor="nw", tags=("map_image",))
            origin_x, origin_y, map_scale, tx0, ty0 = state["map_origin"]
            state["transform"] = {
                "display_scale": display_scale, "ox": ox, "oy": oy,
                "origin_x": origin_x, "origin_y": origin_y,
                "map_scale": map_scale, "tx0": tx0, "ty0": ty0,
                "base_width": base.width, "base_height": base.height,
                "rendered_width": image.width, "rendered_height": image.height,
                "map_image_item": map_image_item,
            }

            def to_canvas(point):
                return (
                    ((float(point[5]) + origin_x) * map_scale - tx0 * 256) * display_scale + ox,
                    ((float(point[6]) + origin_y) * map_scale - ty0 * 256) * display_scale + oy,
                )

            # Draw a suggested route beneath the chest markers.
            if state["route_visible"] and len(state["route"]) > 1:
                route_coords = []
                for route_row in state["route"]:
                    route_coords.extend(to_canvas(route_row))
                canvas.create_line(*route_coords, fill="#39d98a", width=2, dash=(7, 4),
                                   smooth=False, tags=("route_line",))
                for number, route_row in enumerate(state["route"][:60], 1):
                    rx, ry = to_canvas(route_row)
                    canvas.create_oval(rx-8, ry-8, rx+8, ry+8, fill="#123d2a",
                                       outline="#b5ffd6", width=1, tags=("route_number",))
                    canvas.create_text(rx, ry, text=str(number), fill="#ffffff",
                                       font=("Segoe UI", 7, "bold"), tags=("route_number",))

            # Persistent manual player marker. This is a world-map anchor supplied
            # by the user, not an automatic estimate from the minimap.
            if state["player_position"] is not None:
                player_x, player_y = state["player_position"]
                px = ((float(player_x) + origin_x) * map_scale - tx0 * 256) * display_scale + ox
                py = ((float(player_y) + origin_y) * map_scale - ty0 * 256) * display_scale + oy
                canvas.create_oval(px-12, py-12, px+12, py+12,
                                   fill="#0b2418", outline="#39d98a", width=3,
                                   tags=("player_marker",))
                canvas.create_oval(px-4, py-4, px+4, py+4,
                                   fill="#39d98a", outline="#e5f5eb", width=1,
                                   tags=("player_marker",))
                canvas.create_text(px+16, py-14, text="МОЙ ПЕРСОНАЖ",
                                   fill="#39d98a", anchor="w",
                                   font=("Segoe UI", 9, "bold"), tags=("player_marker",))

            for row in rows:
                cid, name, subregion, chest_type, status, x, y = row
                mx = ((float(x)+origin_x)*map_scale - tx0*256) * display_scale + ox
                my = ((float(y)+origin_y)*map_scale - ty0*256) * display_scale + oy
                color = "#39d98a" if status == "Собран" else ("#79b8ff" if status == "Проверить" else "#f06b62")
                radius = max(3, min(7, 4*state["zoom"]))
                if state["selected"] == cid:
                    canvas.create_oval(mx-9, my-9, mx+9, my+9, outline="#ffffff", width=2)
                item = canvas.create_oval(mx-radius, my-radius, mx+radius, my+radius,
                                          fill=color, outline="#07110d", width=1,
                                          tags=(f"chest_{cid}",))
                # Route clicks through one handler. In placement mode, clicking a
                # chest marker must place the player anchor rather than selecting
                # the chest and redrawing the canvas before the canvas-level event.
                canvas.tag_bind(
                    item, "<Button-1>",
                    lambda event, chest_id=cid: handle_map_click(event, chest_id)
                )
                point_items[cid] = item


        def open_live_tracking():
            if state["player_position"] is None:
                messagebox.showinfo(
                    "Живое отслеживание",
                    "Сначала установи зелёный маркер кнопкой «Указать положение персонажа».",
                    parent=win
                )
                return
            panel = tk.Toplevel(win)
            panel.title("Живое отслеживание персонажа")
            panel.geometry("520x310")
            panel.configure(bg="#07110d")
            panel.transient(win)

            ttk.Label(
                panel,
                text="Отслеживание движения по мини-карте",
                font=("Segoe UI", 12, "bold"), padding=10
            ).pack(anchor="w")
            ttk.Label(
                panel,
                text=("Live Tracking 2.0 сопоставляет ориентиры местности между кадрами мини-карты "
                      "и оценивает сдвиг с компенсацией поворота. Это экспериментальная "
                      "оценка, не точная GPS-навигация: масштаб требует калибровки, "
                      "а телепорты и резкие повороты камеры отбрасываются."),
                wraplength=480, padding=(10, 2)
            ).pack(anchor="w")

            row = ttk.Frame(panel, padding=10)
            row.pack(fill="x")
            ttk.Label(row, text="Монитор:").pack(side="left")
            monitor = tk.StringVar(value="Правый монитор (игра)")
            ttk.Combobox(
                row, textvariable=monitor, state="readonly", width=25,
                values=["Правый монитор (игра)", "Левый монитор", "Весь рабочий стол"]
            ).pack(side="left", padx=8)

            scale_row = ttk.Frame(panel, padding=(10, 0, 10, 6))
            scale_row.pack(fill="x")
            ttk.Label(scale_row, text="Мировых единиц на пиксель мини-карты:").pack(side="left")
            scale_var = tk.StringVar(value="1.0")
            ttk.Entry(scale_row, textvariable=scale_var, width=9).pack(side="left", padx=8)

            status_var = tk.StringVar(value="Готово. Персонаж должен стоять на месте для первого кадра.")
            ttk.Label(panel, textvariable=status_var, wraplength=480, padding=10).pack(fill="x")

            runtime = {"active": False, "previous": None, "good": 0, "bad": 0,
                       "last_shift": (0.0, 0.0), "accum_x": 0.0, "accum_y": 0.0}

            def grab_minimap():
                from PIL import ImageGrab
                shot = ImageGrab.grab(all_screens=True)
                mode = monitor.get()
                if mode in ("Правый монитор (игра)", "Левый монитор"):
                    mid = shot.width // 2
                    shot = shot.crop((mid, 0, shot.width, shot.height)) if mode == "Правый монитор (игра)" else shot.crop((0, 0, mid, shot.height))
                if shot.width >= 1600 and shot.height >= 900:
                    left, top = int(shot.width*.015), int(shot.height*.035)
                    right, bottom = int(shot.width*.155), int(shot.height*.285)
                    crop = shot.crop((left, top, right, bottom))
                else:
                    cw = min(360, max(220, int(shot.width*.19)))
                    ch = min(360, max(220, int(shot.height*.30)))
                    crop = shot.crop((0, 0, min(cw, shot.width), min(ch, shot.height)))
                return crop

            def make_track_frame(image):
                import cv2
                import numpy as np
                rgb = np.asarray(image.convert("RGB"))
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                h, w = gray.shape

                # The selected crop contains the minimap. Keep a broad circular
                # terrain region, excluding the fixed player arrow and UI.
                center = (int(w * 0.50), int(h * 0.38))
                radius = int(min(w, h) * 0.39)
                mask = np.zeros((h, w), dtype=np.uint8)
                cv2.circle(mask, center, radius, 255, -1)
                cv2.circle(mask, center, max(9, int(min(w, h) * 0.075)), 0, -1)

                # Keep the original crop resolution: ORB keypoints are matched
                # in the actual minimap pixel coordinate system.
                gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
                return gray, mask, center

            def tracking_tick():
                if not runtime["active"] or not panel.winfo_exists():
                    return
                try:
                    import cv2
                    import numpy as np

                    gray, mask, center = make_track_frame(grab_minimap())
                    orb = cv2.ORB_create(
                        nfeatures=700, scaleFactor=1.2, nlevels=8,
                        edgeThreshold=15, patchSize=31, fastThreshold=9
                    )
                    keypoints, descriptors = orb.detectAndCompute(gray, mask)

                    if descriptors is None or len(keypoints) < 12:
                        runtime["bad"] += 1
                        status_var.set(
                            f"Мало ориентиров на мини-карте. Найдено: {len(keypoints)}; "
                            f"успешно: {runtime['good']}; пропущено: {runtime['bad']}. "
                            "Убедись, что игра видна и мини-карта не закрыта."
                        )
                    elif runtime["previous"] is None:
                        runtime["previous"] = (keypoints, descriptors, gray.shape, center)
                        status_var.set(
                            f"Первый кадр принят: ориентиров {len(keypoints)}. "
                            "Теперь иди прямо по земле, не открывая меню."
                        )
                    else:
                        prev_kp, prev_desc, prev_shape, prev_center = runtime["previous"]
                        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
                        pairs = matcher.knnMatch(prev_desc, descriptors, k=2)
                        good_matches = [
                            m for pair in pairs if len(pair) == 2
                            for m, n in [pair] if m.distance < 0.72 * n.distance
                        ]

                        if len(good_matches) >= 10:
                            old_pts = np.float32(
                                [prev_kp[m.queryIdx].pt for m in good_matches]
                            ).reshape(-1, 1, 2)
                            new_pts = np.float32(
                                [keypoints[m.trainIdx].pt for m in good_matches]
                            ).reshape(-1, 1, 2)
                            affine, inlier_mask = cv2.estimateAffinePartial2D(
                                old_pts, new_pts, method=cv2.RANSAC,
                                ransacReprojThreshold=3.0,
                                maxIters=2000, confidence=0.98, refineIters=10
                            )
                        else:
                            affine, inlier_mask = None, None

                        inliers = int(inlier_mask.sum()) if inlier_mask is not None else 0
                        inlier_ratio = inliers / max(1, len(good_matches))

                        # Always advance the reference frame to avoid accumulating
                        # a stale comparison after a camera turn or rejected frame.
                        runtime["previous"] = (keypoints, descriptors, gray.shape, center)

                        if affine is not None and inliers >= 8 and inlier_ratio >= 0.35:
                            a, b, tx = affine[0]
                            c, d, ty = affine[1]
                            cx, cy = center
                            # Estimate terrain displacement at the fixed player-arrow
                            # anchor, compensating for minimap rotation/scale.
                            mapped_x = a * cx + b * cy + tx
                            mapped_y = c * cx + d * cy + ty
                            terrain_dx = mapped_x - cx
                            terrain_dy = mapped_y - cy

                            # Reject teleports, large camera jumps, and poor matches.
                            if abs(terrain_dx) <= 14 and abs(terrain_dy) <= 14:
                                scale = float(scale_var.get().replace(",", "."))
                                dx = -terrain_dx * scale
                                dy = -terrain_dy * scale
                                px, py = state["player_position"]
                                next_x, next_y = px + dx, py + dy

                                runtime["good"] += 1
                                runtime["last_shift"] = (dx, dy)
                                runtime["accum_x"] += dx
                                runtime["accum_y"] += dy
                                state["player_position"] = (next_x, next_y)

                                con = self.db()
                                con.execute(
                                    "INSERT INTO player_position(region, x, y, updated_at) "
                                    "VALUES(?,?,?,CURRENT_TIMESTAMP) "
                                    "ON CONFLICT(region) DO UPDATE SET "
                                    "x=excluded.x, y=excluded.y, updated_at=CURRENT_TIMESTAMP",
                                    (self.region.get(), next_x, next_y)
                                )
                                con.commit()
                                con.close()
                                draw_map()
                                status_var.set(
                                    f"Live 2.0: принято {runtime['good']} кадров; "
                                    f"ориентиров {len(good_matches)}, совпадений RANSAC {inliers} "
                                    f"({inlier_ratio:.0%}); последнее смещение "
                                    f"{dx:+.2f}, {dy:+.2f}; накоплено "
                                    f"{runtime['accum_x']:+.1f}, {runtime['accum_y']:+.1f}. "
                                    "Масштаб требует калибровки."
                                )
                            else:
                                runtime["bad"] += 1
                                status_var.set(
                                    f"Скачок отфильтрован ({terrain_dx:+.1f}, {terrain_dy:+.1f} px). "
                                    f"Успешно: {runtime['good']}; пропущено: {runtime['bad']}. "
                                    "Иди прямо и держи камеру спокойно."
                                )
                        else:
                            runtime["bad"] += 1
                            status_var.set(
                                f"Недостаточно надёжных ориентиров: совпадений {len(good_matches)}, "
                                f"RANSAC {inliers} ({inlier_ratio:.0%}). "
                                f"Успешно: {runtime['good']}; пропущено: {runtime['bad']}."
                            )
                except Exception as exc:
                    runtime["active"] = False
                    state["live_tracking"] = False
                    detail = f"{type(exc).__name__}: {exc}"
                    status_var.set("Ошибка отслеживания: " + detail)
                    start_button.configure(text="Начать отслеживание")
                    messagebox.showerror("Ошибка Live Tracking 2.0", detail, parent=panel)
                    return
                state["live_after_id"] = panel.after(700, tracking_tick)

            def toggle_tracking():
                if not runtime["active"]:
                    try:
                        scale = float(scale_var.get().replace(",", "."))
                        if not (0.05 <= scale <= 20):
                            raise ValueError
                    except ValueError:
                        messagebox.showerror("Масштаб", "Введи число от 0,05 до 20.", parent=panel)
                        return
                    runtime["active"] = True
                    state["live_tracking"] = True
                    runtime["previous"] = None
                    start_button.configure(text="Остановить отслеживание")
                    tracking_tick()
                else:
                    runtime["active"] = False
                    state["live_tracking"] = False
                    if state.get("live_after_id"):
                        try:
                            panel.after_cancel(state["live_after_id"])
                        except Exception:
                            pass
                    start_button.configure(text="Начать отслеживание")
                    status_var.set("Отслеживание остановлено. Последняя позиция сохранена.")

            start_button = ttk.Button(panel, text="Начать отслеживание", command=toggle_tracking)
            start_button.pack(side="left", padx=10, pady=10)
            ttk.Button(panel, text="Закрыть", command=lambda: (toggle_tracking() if runtime["active"] else None, panel.destroy())).pack(side="right", padx=10, pady=10)

        def toggle_player_placement():
            state["placing_player"] = not state["placing_player"]
            if state["placing_player"]:
                canvas.configure(cursor="crosshair")
                note.configure(
                    text="РЕЖИМ УСТАНОВКИ: щёлкни ЛЕВОЙ кнопкой по самой карте в месте персонажа. "
                         "После клика появится зелёная точка и координаты."
                )
            else:
                canvas.configure(cursor="")
                note.configure(
                    text="Настоящая подложка официальной интерактивной карты. Перетаскивай карту мышью; колёсико меняет масштаб."
                )

        def clear_player_position():
            con = self.db()
            con.execute("DELETE FROM player_position WHERE region=?", (self.region.get(),))
            con.commit()
            con.close()
            state["player_position"] = None
            state["placing_player"] = False
            note.configure(text="Положение персонажа сброшено. Чтобы установить его, нажми «Указать положение персонажа».")
            draw_map()

        def set_player_position_from_click(event):
            if not state["placing_player"]:
                return "break"
            tr = state.get("transform")
            if not tr:
                note.configure(text="Карта ещё загружается. Подожди появления подложки и попробуй снова.")
                return "break"

            # Tk canvas events are in widget coordinates. Convert to canvas
            # coordinates, then test against the exact displayed map image bounds.
            click_x = canvas.canvasx(event.x)
            click_y = canvas.canvasy(event.y)
            left, top = tr["ox"], tr["oy"]
            right = left + tr["rendered_width"]
            bottom = top + tr["rendered_height"]

            if not (left <= click_x <= right and top <= click_y <= bottom):
                note.configure(
                    text=f"Клик вне изображения карты (клик {click_x:.0f},{click_y:.0f}; "
                         f"карта {left:.0f},{top:.0f}–{right:.0f},{bottom:.0f}). "
                         "Нажми внутри изображения."
                )
                return "break"

            # Invert the same transform used to draw the map. Include tile-origin
            # offsets (tx0/ty0), which are essential for world-coordinate mapping.
            local_x = (click_x - left) / tr["display_scale"]
            local_y = (click_y - top) / tr["display_scale"]
            world_x = (local_x + tr["tx0"] * 256) / tr["map_scale"] - tr["origin_x"]
            world_y = (local_y + tr["ty0"] * 256) / tr["map_scale"] - tr["origin_y"]

            state["player_position"] = (world_x, world_y)
            state["placing_player"] = False
            con = self.db()
            con.execute(
                "INSERT INTO player_position(region, x, y, updated_at) VALUES(?,?,?,CURRENT_TIMESTAMP) "
                "ON CONFLICT(region) DO UPDATE SET x=excluded.x, y=excluded.y, updated_at=CURRENT_TIMESTAMP",
                (self.region.get(), world_x, world_y)
            )
            con.commit()
            con.close()
            note.configure(
                text=f"ЗЕЛЁНЫЙ МАРКЕР УСТАНОВЛЕН: X={world_x:.1f}, Y={world_y:.1f}. "
                     f"Координаты сохранены для региона {self.region.get()}."
            )
            canvas.configure(cursor="")
            draw_map()
            return "break"

        def build_map_route():
            # This is a geometric draft only; it does not account for cliffs, paths,
            # elevation, combat, teleporters, or the player's current position.
            remaining = [r for r in rows if r[4] != "Собран" and r[5] is not None and r[6] is not None]
            if not remaining:
                messagebox.showinfo("Маршрут", "В выбранном регионе/участке нет несобранных точек с координатами.", parent=win)
                return
            if state["player_position"] is not None:
                start_x, start_y = state["player_position"]
            else:
                center_x = sum(float(r[5]) for r in remaining) / len(remaining)
                center_y = sum(float(r[6]) for r in remaining) / len(remaining)
                start_x, start_y = center_x, center_y
            start_index = min(range(len(remaining)), key=lambda i:
                               (float(remaining[i][5])-start_x)**2 + (float(remaining[i][6])-start_y)**2)
            current = remaining.pop(start_index)
            ordered = [current]
            while remaining:
                cx, cy = float(current[5]), float(current[6])
                next_index = min(range(len(remaining)), key=lambda i:
                                  (float(remaining[i][5])-cx)**2 + (float(remaining[i][6])-cy)**2)
                current = remaining.pop(next_index)
                ordered.append(current)
            state["route"] = ordered
            state["route_visible"] = True
            draw_map()

            route_win = tk.Toplevel(win)
            route_win.title("Черновой маршрут — " + self.region.get())
            route_win.geometry("720x560")
            route_win.configure(bg="#07110d")
            route_start_label = "от сохранённого положения персонажа" if state["player_position"] is not None else "от центра скопления точек (позиция персонажа не задана)"
            ttk.Label(route_win, text=f"Точек в маршруте: {len(ordered)}", padding=10).pack(anchor="w")
            ttk.Label(route_win,
                      text=f"Начало маршрута: {route_start_label}. Порядок рассчитан по близости координат. Это черновой геометрический маршрут: он не учитывает рельеф, дороги, высоту, препятствия, телепорты и не управляет персонажем.",
                      wraplength=680, padding=(10, 0, 10, 8)).pack(anchor="w")
            route_box = tk.Listbox(route_win, bg="#101d17", fg="#e5f5eb",
                                   selectbackground="#16734a", font=("Segoe UI", 9))
            route_box.pack(fill="both", expand=True, padx=10, pady=6)
            for index, item in enumerate(ordered, 1):
                route_box.insert("end", f"{index}. {item[1]} — {item[2]} — {item[3]} [{float(item[5]):g}, {float(item[6]):g}]")
            bottom = ttk.Frame(route_win, padding=10)
            bottom.pack(fill="x")
            ttk.Button(bottom, text="Скрыть линию маршрута",
                       command=lambda: (state.update(route_visible=False), draw_map())).pack(side="left")
            ttk.Button(bottom, text="Закрыть", command=route_win.destroy).pack(side="right")

        def select_point(chest_id):
            row = next((r for r in rows if r[0] == chest_id), None)
            if row is None:
                return
            state["selected"] = chest_id
            details.config(text=f"{row[1]}  |  Участок: {row[2]}  |  Тип: {row[3]}  |  Статус: {row[4]}  |  Координаты: {row[5]:g}, {row[6]:g}")
            draw_map()

        def handle_map_click(event, chest_id=None):
            # Handle both blank-map clicks and clicks directly on a chest marker.
            # Item-level bindings fire before the canvas widget binding in Tk.
            if state["placing_player"]:
                return set_player_position_from_click(event)
            if chest_id is not None:
                select_point(chest_id)
                return "break"

        canvas.bind("<Button-1>", handle_map_click)

        def mark_selected_done():
            chest_id = state["selected"]
            if chest_id is None:
                messagebox.showinfo("Карта сундуков", "Сначала выбери точку на карте.", parent=win)
                return
            con = self.db()
            con.execute("UPDATE chests SET status='Собран' WHERE id=?", (chest_id,))
            con.commit()
            con.close()
            for i, row in enumerate(rows):
                if row[0] == chest_id:
                    rows[i] = row[:4] + ("Собран",) + row[5:]
                    break
            self.refresh()
            select_point(chest_id)

        def zoom_map(event):
            factor = 1.15 if event.delta > 0 else 1/1.15
            state["zoom"] = max(0.65, min(5.0, state["zoom"]*factor))
            draw_map()

        def start_pan(event):
            state["drag"] = (event.x, event.y, state["pan_x"], state["pan_y"])
        def move_pan(event):
            if state["drag"]:
                sx, sy, px, py = state["drag"]
                state["pan_x"] = px + event.x - sx
                state["pan_y"] = py + event.y - sy
                draw_map()
        def stop_pan(_event):
            state["drag"] = None

        canvas.bind("<Configure>", draw_map)
        canvas.bind("<MouseWheel>", zoom_map)
        canvas.bind("<Button-4>", lambda e: zoom_map(type("Wheel", (), {"delta": 120})()))
        canvas.bind("<Button-5>", lambda e: zoom_map(type("Wheel", (), {"delta": -120})()))
        canvas.bind("<ButtonPress-3>", start_pan)
        canvas.bind("<B3-Motion>", move_pan)
        canvas.bind("<ButtonRelease-3>", stop_pan)
        ttk.Label(win, text="Подложка: официальные тайлы HoYoverse; маркеры и статусы — локальная база программы.", padding=(12, 2)).pack(anchor="w")
        ttk.Label(win, text="ЛКМ — выбрать сундук • режим «Указать положение персонажа» — ЛКМ по карте • ПКМ + перетаскивание — двигать карту • колёсико — масштаб", padding=(12, 2)).pack(anchor="w")
        ttk.Label(win, text="", padding=(0, 1)).pack()
        ttk.Label(win, text="Загрузка карты и тайлов… при первом запуске потребуется интернет.", padding=(12, 4)).pack(anchor="w")
        threading.Thread(target=load_map_tiles, daemon=True).start()

    def open_screen_check(self):
        """Capture the selected game monitor, isolate the minimap, and locate the player arrow."""
        if Image is None or ImageTk is None:
            messagebox.showerror(
                "Не найден Pillow",
                "Для захвата и просмотра экрана нужен Pillow. "
                "Добавь pillow в команду установки зависимостей и пересобери приложение."
            )
            return

        win = tk.Toplevel(self)
        win.title("Проверка экрана игры")
        win.geometry("980x680")
        win.minsize(720, 520)
        win.configure(bg="#07110d")

        status = ttk.Label(
            win,
            text="Выбери монитор с игрой. Нажми «Сделать снимок» и переключись в Genshin Impact.",
            wraplength=920,
            padding=12
        )
        status.pack(fill="x")

        monitor_bar = ttk.Frame(win, padding=(12, 0, 12, 4))
        monitor_bar.pack(fill="x")
        ttk.Label(monitor_bar, text="Что захватывать:").pack(side="left")
        capture_mode = tk.StringVar(value="Правый монитор (игра)")
        monitor_box = ttk.Combobox(
            monitor_bar, textvariable=capture_mode, state="readonly", width=30,
            values=["Правый монитор (игра)", "Левый монитор", "Весь рабочий стол"]
        )
        monitor_box.pack(side="left", padx=8)

        preview = tk.Label(
            win, bg="#101d17", fg="#e5f5eb",
            text="Здесь появится снимок экрана"
        )
        preview.pack(fill="both", expand=True, padx=12, pady=8)

        image_ref = {"photo": None}
        captured = {"screen": None, "minimap": None}
        closed = {"value": False}

        def capture():
            if closed["value"]:
                return
            try:
                from PIL import ImageGrab
                shot = ImageGrab.grab(all_screens=True)
                desktop_size = shot.size
                mode = capture_mode.get()
                if mode in ("Правый монитор (игра)", "Левый монитор"):
                    if shot.width < 2 or shot.width % 2:
                        raise RuntimeError(
                            "Не удалось разделить рабочий стол на два одинаковых монитора. "
                            "Выбери «Весь рабочий стол» или проверь расположение экранов."
                        )
                    mid = shot.width // 2
                    if mode == "Правый монитор (игра)":
                        shot = shot.crop((mid, 0, shot.width, shot.height))
                    else:
                        shot = shot.crop((0, 0, mid, shot.height))

                original_size = shot.size

                # For the confirmed 1920x1080 game capture, the minimap sits in
                # the upper-left corner. Use a compact square around the map
                # circle, excluding most of the quest banner and party UI.
                if shot.width >= 1600 and shot.height >= 900:
                    left = int(shot.width * 0.015)
                    top = int(shot.height * 0.035)
                    right = int(shot.width * 0.155)
                    bottom = int(shot.height * 0.285)
                    minimap_crop = shot.crop((left, top, right, bottom))
                else:
                    crop_width = min(360, max(220, int(shot.width * 0.19)))
                    crop_height = min(360, max(220, int(shot.height * 0.30)))
                    minimap_crop = shot.crop((0, 0, min(crop_width, shot.width),
                                              min(crop_height, shot.height)))

                captured["screen"] = shot.copy()
                captured["minimap"] = minimap_crop.copy()

                display = shot.copy()
                display.thumbnail((940, 500), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(display)
                image_ref["photo"] = photo
                preview.configure(image=photo, text="")
                status.configure(
                    text=f"Снимок получен: {original_size[0]}×{original_size[1]} "
                         f"(весь рабочий стол: {desktop_size[0]}×{desktop_size[1]}). "
                         f"Область мини-карты выделена: {minimap_crop.width}×{minimap_crop.height} px. "
                         "Нажми «Показать мини-карту»."
                )
                minimap_button.configure(state="normal")
            except Exception as exc:
                status.configure(text="Не удалось захватить экран: " + str(exc))

        def find_player_arrow(image):
            """Find a compact connected cyan component near the expected player-marker area."""
            rgb = image.convert("RGB")
            w, h = rgb.size
            x0, x1 = int(w * 0.20), int(w * 0.80)
            y0, y1 = int(h * 0.18), int(h * 0.82)

            # Build a small binary mask for saturated cyan/blue pixels.
            mask = set()
            for yy in range(y0, y1):
                for xx in range(x0, x1):
                    r, g, b = rgb.getpixel((xx, yy))
                    if r < 115 and g > 135 and b > 155 and (g - r) > 45 and (b - r) > 55:
                        mask.add((xx, yy))

            if len(mask) < 5:
                return None, len(mask), None

            # Connected-component grouping prevents unrelated cyan pixels elsewhere
            # in the crop from pulling the marker estimate away from the arrow.
            components = []
            remaining = set(mask)
            while remaining:
                seed = remaining.pop()
                stack = [seed]
                component = [seed]
                while stack:
                    px, py = stack.pop()
                    for ny in range(py - 1, py + 2):
                        for nx in range(px - 1, px + 2):
                            point = (nx, ny)
                            if point in remaining:
                                remaining.remove(point)
                                stack.append(point)
                                component.append(point)
                if len(component) >= 5:
                    cx = sum(p[0] for p in component) / len(component)
                    cy = sum(p[1] for p in component) / len(component)
                    components.append((component, cx, cy))

            if not components:
                return None, len(mask), None

            # Prefer a compact component close to the center of the minimap crop.
            # This is still a visual candidate, not a world-coordinate estimate.
            expected_x, expected_y = w * 0.50, h * 0.38
            components.sort(
                key=lambda item: (
                    ((item[1] - expected_x) / max(1, w)) ** 2
                    + ((item[2] - expected_y) / max(1, h)) ** 2
                    + max(0, len(item[0]) - 90) / 9000
                )
            )
            component, cx, cy = components[0]
            return (cx, cy), len(component), (min(p[0] for p in component),
                                               min(p[1] for p in component),
                                               max(p[0] for p in component),
                                               max(p[1] for p in component))

        def show_minimap():
            crop = captured.get("minimap")
            if crop is None:
                messagebox.showinfo(
                    "Мини-карта", "Сначала сделай снимок игрового экрана.", parent=win
                )
                return

            crop_win = tk.Toplevel(win)
            crop_win.title("Мини-карта и положение персонажа")
            crop_win.geometry("620x560")
            crop_win.configure(bg="#07110d")

            ttk.Label(
                crop_win,
                text="Выделенная область мини-карты. Нажми кнопку ниже для поиска голубой стрелки персонажа.",
                wraplength=580,
                padding=12
            ).pack(fill="x")

            shown = crop.copy()
            shown.thumbnail((580, 420), Image.Resampling.LANCZOS)
            display_scale_x = shown.width / crop.width
            display_scale_y = shown.height / crop.height
            marker, hits, bounds = find_player_arrow(crop)
            if marker:
                from PIL import ImageDraw
                draw = ImageDraw.Draw(shown)
                mx, my = marker[0] * display_scale_x, marker[1] * display_scale_y
                radius = max(6, int(9 * display_scale_x))
                if bounds:
                    bx0, by0, bx1, by1 = bounds
                    draw.rectangle(
                        (bx0 * display_scale_x, by0 * display_scale_y,
                         bx1 * display_scale_x, by1 * display_scale_y),
                        outline="#39d98a", width=3
                    )
                draw.ellipse((mx-radius, my-radius, mx+radius, my+radius),
                             outline="#39d98a", width=3)
                draw.line((mx-14, my, mx+14, my), fill="#39d98a", width=2)
                draw.line((mx, my-14, mx, my+14), fill="#39d98a", width=2)

            photo = ImageTk.PhotoImage(shown)
            image_label = tk.Label(crop_win, image=photo, bg="#101d17")
            image_label.image = photo
            image_label.pack(fill="both", expand=True, padx=12, pady=8)

            if marker:
                result_text = (
                    f"Стрелка найдена предварительно: X={marker[0]:.1f}, Y={marker[1]:.1f} "
                    f"в области мини-карты. Пикселей-кандидатов: {hits}. "
                    "Это координаты внутри изображения, не координаты Тейвата."
                )
            else:
                result_text = (
                    "Стрелка пока не распознана уверенно. Проверь, что мини-карта видна "
                    "и персонаж не закрывает её значками интерфейса."
                )
            ttk.Label(
                crop_win, text=result_text, wraplength=580, padding=8
            ).pack(anchor="w")
            ttk.Button(
                crop_win, text="Закрыть", command=crop_win.destroy
            ).pack(anchor="e", padx=12, pady=10)

        live_state = {"running": False, "after_id": None, "samples": 0, "found": 0}

        def live_tick():
            if closed["value"] or not live_state["running"]:
                return
            capture()
            minimap = captured.get("minimap")
            if minimap is not None:
                marker, pixels, bounds = find_player_arrow(minimap)
                live_state["samples"] += 1
                if marker:
                    live_state["found"] += 1
                    status.configure(
                        text=f"ЖИВОЕ СЧИТЫВАНИЕ: стрелка обнаружена "
                             f"({marker[0]:.1f}, {marker[1]:.1f} px внутри мини-карты); "
                             f"успешно {live_state['found']} из {live_state['samples']} кадров. "
                             "Это пока пиксели мини-карты, не мировые координаты."
                    )
                else:
                    status.configure(
                        text=f"ЖИВОЕ СЧИТЫВАНИЕ: стрелка не распознана в этом кадре. "
                             f"Успешно {live_state['found']} из {live_state['samples']} кадров. "
                             "Проверь выбранный монитор и видимость мини-карты."
                    )
            live_state["after_id"] = win.after(1400, live_tick)

        def toggle_live_tracking():
            if not live_state["running"]:
                live_state.update({"running": True, "samples": 0, "found": 0})
                live_button.configure(text="Остановить отслеживание")
                status.configure(
                    text="Живое считывание включено. Переключись в игру; программа будет "
                         "проверять мини-карту примерно раз в 1,4 секунды."
                )
                live_tick()
            else:
                live_state["running"] = False
                if live_state["after_id"] is not None:
                    try:
                        win.after_cancel(live_state["after_id"])
                    except Exception:
                        pass
                    live_state["after_id"] = None
                live_button.configure(text="Включить живое считывание")
                status.configure(
                    text=f"Живое считывание остановлено. Стрелка найдена в "
                         f"{live_state['found']} из {live_state['samples']} кадров."
                )

        def countdown(seconds=3):
            if closed["value"]:
                return
            if seconds > 0:
                status.configure(
                    text=f"Переключись в Genshin Impact — снимок через {seconds}…"
                )
                win.after(1000, lambda: countdown(seconds - 1))
            else:
                capture()

        def close_window():
            closed["value"] = True
            live_state["running"] = False
            if live_state["after_id"] is not None:
                try:
                    win.after_cancel(live_state["after_id"])
                except Exception:
                    pass
            win.destroy()

        bottom = ttk.Frame(win, padding=10)
        bottom.pack(fill="x")
        ttk.Button(
            bottom, text="Сделать снимок (3 секунды)",
            command=lambda: countdown(3)
        ).pack(side="left")
        minimap_button = ttk.Button(
            bottom, text="Показать мини-карту",
            command=show_minimap, state="disabled"
        )
        minimap_button.pack(side="left", padx=8)
        live_button = ttk.Button(
            bottom, text="Включить живое считывание",
            command=toggle_live_tracking
        )
        live_button.pack(side="left", padx=8)
        ttk.Button(bottom, text="Закрыть", command=close_window).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", close_window)

    def route_order(self):
        con=self.db()
        query = "SELECT id,name,subregion,x,y FROM chests WHERE region=? AND status!='Собран' AND x IS NOT NULL AND y IS NOT NULL"
        args = [self.region.get()]
        if self.subregion.get() != "Все участки":
            query += " AND subregion=?"
            args.append(self.subregion.get())
        rows=con.execute(query,args).fetchall()
        con.close()
        if not rows:
            messagebox.showinfo("Маршрут","Пока нет непроверенных точек с координатами X/Y. Сначала импортируй проверенный CSV с координатами.")
            return
        # Simple nearest-neighbour ordering in the supplied map coordinate system.
        remaining=list(rows); current=(0.0,0.0); ordered=[]
        while remaining:
            idx=min(range(len(remaining)),key=lambda i:(remaining[i][3]-current[0])**2+(remaining[i][4]-current[1])**2)
            item=remaining.pop(idx);ordered.append(item);current=(item[3],item[4])
        win=tk.Toplevel(self);win.title("Порядок обхода — "+self.region.get());win.geometry("650x500")
        ttk.Label(win,text="Черновой порядок по близости координат (не учитывает дороги, рельеф, высоту, препятствия, телепорты и положение персонажа).",wraplength=610).pack(anchor="w",padx=12,pady=10)
        box=tk.Listbox(win,font=("Segoe UI",10));box.pack(fill="both",expand=True,padx=12,pady=8)
        for i,r in enumerate(ordered,1):box.insert("end",f"{i}. {r[1]} — {r[2]}  [{r[3]:g}, {r[4]:g}]")
        ttk.Button(win,text="Закрыть",command=win.destroy).pack(anchor="e",padx=12,pady=10)

if __name__ == "__main__":
    ensure_db()
    ChestHunter().mainloop()
