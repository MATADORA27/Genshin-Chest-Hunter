import csv
import os
import sqlite3
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime

APP_NAME = "Genshin Chest Hunter"
DB_NAME = "chest_hunter.db"

def app_dir():
    # Keep the database beside the executable (or source file).
    return os.path.dirname(os.path.abspath(__file__))

class ChestHunter:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME + " — Mondstadt")
        self.root.geometry("1040x680")
        self.root.minsize(850, 560)
        self.db_path = os.path.join(app_dir(), DB_NAME)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS chests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                area TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Не проверен',
                updated TEXT DEFAULT ''
            )
        """)
        self.conn.commit()
        self.style()
        self.build_ui()
        self.refresh()

    def style(self):
        self.root.configure(bg="#111827")
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Treeview", background="#1f2937", foreground="#f9fafb",
                        fieldbackground="#1f2937", rowheight=30, borderwidth=0)
        style.configure("Treeview.Heading", background="#374151", foreground="#ffffff",
                        font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", "#2563eb")])
        style.configure("TButton", font=("Segoe UI", 10), padding=7)
        style.configure("TLabel", background="#111827", foreground="#f9fafb",
                        font=("Segoe UI", 10))
        style.configure("Header.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Sub.TLabel", foreground="#9ca3af")

    def build_ui(self):
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="GENSHIN CHEST HUNTER", style="Header.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Мондштадт • персональный трекер сундуков",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 14))

        stats = ttk.Frame(outer)
        stats.pack(fill="x", pady=(0, 12))
        self.total_var = tk.StringVar(value="Всего: 0")
        self.done_var = tk.StringVar(value="Собрано: 0")
        self.progress_var = tk.StringVar(value="Прогресс: 0%")
        for var in (self.total_var, self.done_var, self.progress_var):
            ttk.Label(stats, textvariable=var, font=("Segoe UI", 11, "bold")).pack(side="left", padx=(0, 24))

        toolbar = ttk.Frame(outer)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Button(toolbar, text="＋ Добавить сундук", command=self.add_chest).pack(side="left")
        ttk.Button(toolbar, text="Изменить", command=self.edit_chest).pack(side="left", padx=6)
        ttk.Button(toolbar, text="Отметить собранным", command=self.mark_done).pack(side="left")
        ttk.Button(toolbar, text="Удалить", command=self.delete_chest).pack(side="left", padx=6)
        ttk.Button(toolbar, text="Импорт CSV", command=self.import_csv).pack(side="right")
        ttk.Button(toolbar, text="Экспорт CSV", command=self.export_csv).pack(side="right", padx=6)

        columns = ("name", "area", "status", "notes")
        self.tree = ttk.Treeview(outer, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("name", text="Сундук / ориентир")
        self.tree.heading("area", text="Район")
        self.tree.heading("status", text="Статус")
        self.tree.heading("notes", text="Заметки")
        self.tree.column("name", width=260)
        self.tree.column("area", width=180)
        self.tree.column("status", width=140, anchor="center")
        self.tree.column("notes", width=360)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.edit_chest())

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(12, 0))
        ttk.Label(bottom, text="Подсказка: добавляй найденные точки вручную или загружай свой CSV.",
                  style="Sub.TLabel").pack(side="left")
        ttk.Button(bottom, text="Очистить фильтр / обновить", command=self.refresh).pack(side="right")

    def refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        rows = self.conn.execute("SELECT id,name,area,status,notes FROM chests ORDER BY id DESC").fetchall()
        for row in rows:
            self.tree.insert("", "end", iid=str(row[0]), values=row[1:])
        total = len(rows)
        done = sum(1 for r in rows if r[3] == "Собран")
        pct = round(done / total * 100) if total else 0
        self.total_var.set(f"Всего: {total}")
        self.done_var.set(f"Собрано: {done}")
        self.progress_var.set(f"Прогресс: {pct}%")

    def selected_id(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def chest_dialog(self, title, values=None):
        values = values or ("", "", "", "Не проверен", "")
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg="#111827")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        frame = ttk.Frame(win, padding=16)
        frame.pack(fill="both", expand=True)
        fields = [("Название / ориентир", values[0]), ("Район", values[1]),
                  ("Заметки", values[2])]
        vars_ = []
        for label, value in fields:
            ttk.Label(frame, text=label).pack(anchor="w", pady=(7, 2))
            v = tk.StringVar(value=value)
            ttk.Entry(frame, textvariable=v, width=48).pack()
            vars_.append(v)
        ttk.Label(frame, text="Статус").pack(anchor="w", pady=(7, 2))
        status = tk.StringVar(value=values[3])
        ttk.Combobox(frame, textvariable=status, state="readonly",
                     values=["Не проверен", "Найден", "Собран"], width=45).pack()
        result = {}
        def save():
            name = vars_[0].get().strip()
            if not name:
                messagebox.showwarning(APP_NAME, "Укажи название или ориентир.", parent=win)
                return
            result["data"] = (name, vars_[1].get().strip(), vars_[2].get().strip(),
                              status.get(), datetime.now().isoformat(timespec="seconds"))
            win.destroy()
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Сохранить", command=save).pack(side="right")
        ttk.Button(buttons, text="Отмена", command=win.destroy).pack(side="right", padx=6)
        self.root.wait_window(win)
        return result.get("data")

    def add_chest(self):
        data = self.chest_dialog("Добавить сундук")
        if data:
            self.conn.execute("INSERT INTO chests(name,area,notes,status,updated) VALUES(?,?,?,?,?)", data)
            self.conn.commit()
            self.refresh()

    def edit_chest(self):
        cid = self.selected_id()
        if cid is None:
            messagebox.showinfo(APP_NAME, "Сначала выбери сундук.")
            return
        row = self.conn.execute("SELECT name,area,notes,status,updated FROM chests WHERE id=?", (cid,)).fetchone()
        data = self.chest_dialog("Изменить сундук", row)
        if data:
            self.conn.execute("UPDATE chests SET name=?,area=?,notes=?,status=?,updated=? WHERE id=?", (*data, cid))
            self.conn.commit()
            self.refresh()

    def mark_done(self):
        cid = self.selected_id()
        if cid is None:
            messagebox.showinfo(APP_NAME, "Сначала выбери сундук.")
            return
        self.conn.execute("UPDATE chests SET status='Собран', updated=? WHERE id=?",
                          (datetime.now().isoformat(timespec="seconds"), cid))
        self.conn.commit()
        self.refresh()

    def delete_chest(self):
        cid = self.selected_id()
        if cid is None:
            messagebox.showinfo(APP_NAME, "Сначала выбери сундук.")
            return
        if messagebox.askyesno(APP_NAME, "Удалить выбранную запись?"):
            self.conn.execute("DELETE FROM chests WHERE id=?", (cid,))
            self.conn.commit()
            self.refresh()

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        count = 0
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                for r in reader:
                    name = (r.get("name") or r.get("Название") or "").strip()
                    if not name:
                        continue
                    area = (r.get("area") or r.get("Район") or "").strip()
                    notes = (r.get("notes") or r.get("Заметки") or "").strip()
                    status = (r.get("status") or r.get("Статус") or "Не проверен").strip()
                    if status not in ("Не проверен", "Найден", "Собран"):
                        status = "Не проверен"
                    self.conn.execute("INSERT INTO chests(name,area,notes,status,updated) VALUES(?,?,?,?,?)",
                                      (name, area, notes, status, datetime.now().isoformat(timespec="seconds")))
                    count += 1
            self.conn.commit()
            self.refresh()
            messagebox.showinfo(APP_NAME, f"Импортировано записей: {count}")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Не удалось импортировать CSV:\n{e}")

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                    filetypes=[("CSV", "*.csv")], initialfile="mondstadt_chests.csv")
        if not path:
            return
        rows = self.conn.execute("SELECT name,area,notes,status,updated FROM chests ORDER BY id").fetchall()
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["name", "area", "notes", "status", "updated"])
                w.writerows(rows)
            messagebox.showinfo(APP_NAME, "Экспорт завершён.")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Не удалось сохранить CSV:\n{e}")

    def close(self):
        self.conn.close()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = ChestHunter(root)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()
