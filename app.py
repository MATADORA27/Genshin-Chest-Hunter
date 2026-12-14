import csv
import json
import math
import os
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser

APP_NAME = "Genshin Chest Hunter"
DB_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "GenshinChestHunter")
DB_PATH = os.path.join(DB_DIR, "chests.sqlite3")

# Regions are separated from the chest database so new regions can be added later.
REGIONS = {
    "Мондштадт": ["Город Мондштадт", "Долина Звёздопадов", "Вольфендом", "Винокурня «Рассвет»", "Нагорье ревущих ветров", "Драконий хребет"],
    "Ли Юэ": ["Гавань Ли Юэ", "Долина Бишуй", "Устье реки Цюнцзи", "Облачное море", "Предместье Лиша", "Разлом"],
    "Инадзума": ["Остров Наруками", "Каннадзука", "Ясиори", "Ватацуми", "Сэйрай", "Цуруми", "Энканомия"],
    "Сумеру": ["Лес Авидья", "Долина Ардрави", "Земля Ашаван", "Джунгли Локапал", "Пустыня Колоннад", "Пустыня Хадрамавет", "Гавирех Ладжавард", "Царство Фарахкерт"],
    "Фонтейн": ["Судебный округ Фонтейна", "Берега Белло", "Район Берилл", "Район Кур-де-Фонтейн", "Море древности"],
    "Натлан": ["Долина Теквемекан", "Потомки Крон", "Народ Родников", "Клан Цветочного Пера", "Священная гора Теночциток", "Атокпан"],
    "Нод-Край": ["Нод-Край"],
}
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
        ttk.Button(selector, text="Открыть карту сообщества", command=self.open_map).pack(side="right")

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

        actions = ttk.Frame(self, padding=(18, 4, 18, 14))
        actions.pack(fill="x")
        ttk.Button(actions, text="+ Добавить точку", command=self.add_chest).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="Изменить", command=self.edit_chest).pack(side="left", padx=6)
        ttk.Button(actions, text="Отметить собранным", command=self.mark_done).pack(side="left", padx=6)
        ttk.Button(actions, text="Удалить", command=self.delete_chest).pack(side="left", padx=6)
        ttk.Button(actions, text="Построить порядок обхода", command=self.route_order).pack(side="left", padx=6)
        ttk.Button(actions, text="Импорт CSV", command=self.import_csv).pack(side="right", padx=6)
        ttk.Button(actions, text="Экспорт CSV", command=self.export_csv).pack(side="right", padx=6)

        footer = ttk.Label(self, text="Подсказка: координаты X/Y пока заполняются из проверенного набора данных карты. Не добавляй случайные значения.", style="Muted.TLabel")
        footer.pack(anchor="w", padx=20, pady=(0, 10))

    def db(self):
        return sqlite3.connect(DB_PATH)

    def on_region(self, _=None):
        opts = ["Все участки"] + REGIONS.get(self.region.get(), [])
        self.sub_box["values"] = opts
        self.subregion.set("Все участки")
        self.refresh()

    def open_map(self):
        # Community map landing page; coordinate ingestion is a separate integration stage.
        webbrowser.open("https://genshin-impact-map.appsample.com/")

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

    def route_order(self):
        con=self.db()
        rows=con.execute("SELECT id,name,subregion,x,y FROM chests WHERE region=? AND status!='Собран' AND x IS NOT NULL AND y IS NOT NULL",(self.region.get(),)).fetchall()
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
        ttk.Label(win,text="Черновой порядок по близости точек (не учитывает рельеф и вертикальность мира).",wraplength=610).pack(anchor="w",padx=12,pady=10)
        box=tk.Listbox(win,font=("Segoe UI",10));box.pack(fill="both",expand=True,padx=12,pady=8)
        for i,r in enumerate(ordered,1):box.insert("end",f"{i}. {r[1]} — {r[2]}  [{r[3]:g}, {r[4]:g}]")
        ttk.Button(win,text="Закрыть",command=win.destroy).pack(anchor="e",padx=12,pady=10)

if __name__ == "__main__":
    ensure_db()
    ChestHunter().mainloop()
