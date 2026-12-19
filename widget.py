"""
Desktop Widget v6
- Two-column layout: Notes left | Calendar top-right, Tasks bottom-right
- Light/clear color scheme, solid text
- No clock header
- Translucent window background only (content is fully readable)
"""

import tkinter as tk
import calendar
import datetime
import json
import os
import re
import ctypes

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")

# ── Size ──────────────────────────────────────────────────────────────────────
WIDGET_W = 1100
WIDGET_H = 780

# ── Light color scheme ────────────────────────────────────────────────────────
BG        = "#0D1F1F"   # very dark teal — blends with your wallpaper
PANEL     = "#0D1F1F"
BORDER    = "#1A3A3A"
FG        = "#FFFFFF"   # pure white text — maximum contrast
FG2       = "#7ABFBF"   # muted teal
ACCENT    = "#00E5CC"   # bright teal accent
TODAY_BG  = "#00E5CC"
TODAY_FG  = "#0D1F1F"
SEL_BG    = "#1A3A3A"
SEL_FG    = "#FFFFFF"
WKND_FG   = "#F38BA8"
RED       = "#F38BA8"
GREEN     = "#A6E3A1"
ALPHA     = 0.82        # slight translucency for the window frame only

CATEGORIES = {
    "Appointment": "#0EA5E9",
    "Work":        "#16A34A",
    "School":      "#EA580C",
    "Personal":    "#7C3AED",
    "Urgent":      "#DC2626",
    "General":     "#6B7280",
}

_H_RANGE  = list(range(6, 22))
HOUR_KEYS = [f"{h:02d}:00" for h in _H_RANGE]
HOURS     = []
for h in _H_RANGE:
    if h == 12:  HOURS.append("12 PM")
    elif h < 12: HOURS.append(f"{h} AM")
    else:        HOURS.append(f"{h-12} PM")

SLOT_H = 32

# ── Helpers ───────────────────────────────────────────────────────────────────
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE) as f:
                d = json.load(f)
                if "notes" not in d: d["notes"] = ""
                return d
        except Exception:
            pass
    return {"events": {}, "todos": [], "notes": ""}

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

def date_key(y, m, d):   return f"{y}-{m:02d}-{d:02d}"
def fmt_short(dt):        return dt.strftime("%A, %B %d").replace(" 0"," ")

def parse_time(raw):
    raw = raw.strip().upper()
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", raw)
    if not m: return None
    h, mins, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if not (0 <= mins <= 59): return None
    if ap == "PM" and h != 12: h += 12
    elif ap == "AM" and h == 12: h = 0
    if not (0 <= h <= 23): return None
    return f"{h:02d}:{mins:02d}"

def fmt_t(t):
    if not t: return ""
    h, m = int(t[:2]), int(t[3:5])
    ap = "AM" if h < 12 else "PM"
    h12 = h if 1<=h<=12 else (12 if h==0 else h-12)
    return f"{h12}:{m:02d}{ap}"

def t_to_min(t):
    if not t: return None
    return int(t[:2])*60 + int(t[3:5])

# ── Desktop background ────────────────────────────────────────────────────────
def send_to_desktop(hwnd):
    try:
        u = ctypes.windll.user32
        pm = u.FindWindowW("Progman", None)
        u.SendMessageTimeoutW(pm, 0x052C, 0, 0, 0, 0x03E8, None)
        ww = None
        def cb(h, _):
            nonlocal ww
            s = u.FindWindowExW(h, None, "SHELLDLL_DefView", None)
            if s: ww = u.FindWindowExW(None, h, "WorkerW", None)
            return True
        CB = ctypes.WINFUNCTYPE(ctypes.c_bool,
                                ctypes.POINTER(ctypes.c_int),
                                ctypes.POINTER(ctypes.c_int))
        u.EnumWindows(CB(cb), None)
        if ww: u.SetParent(hwnd, ww)
    except Exception:
        pass

# ═════════════════════════════════════════════════════════════════════════════
class DesktopWidget:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Desktop Widget")
        self.root.overrideredirect(True)
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.root.attributes("-alpha", ALPHA)

        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x  = max(0, sw - WIDGET_W - 20)
        y  = max(0, (sh - WIDGET_H) // 2)
        self.root.geometry(f"{WIDGET_W}x{WIDGET_H}+{x}+{y}")
        self.root.update()
        hwnd = ctypes.windll.user32.FindWindowW(None, "Desktop Widget")
        send_to_desktop(hwnd)

        self.data       = load_data()
        self.today      = datetime.date.today()
        self.cal_year   = self.today.year
        self.cal_mon    = self.today.month
        self.selected   = self.today
        self.week_start = self.today - datetime.timedelta(days=self.today.weekday())
        self.view       = tk.StringVar(value="Month")
        self._drag_x = self._drag_y = 0
        self._notes_save_id = None

        self._build_ui()
        self.root.after(60_000, self._tick)

    # ── Root layout: two columns ──────────────────────────────────────────────
    def _build_ui(self):
        # Thin drag strip at top
        drag_bar = tk.Frame(self.root, bg=BORDER, height=24)
        drag_bar.pack(fill=tk.X)
        drag_bar.pack_propagate(False)
        self._bind_drag(drag_bar)

        lbl = tk.Label(drag_bar, text="⠿ drag", bg=BORDER, fg=FG2,
                       font=("Segoe UI", 8), cursor="fleur")
        lbl.pack(side=tk.LEFT, padx=8)
        self._bind_drag(lbl)

        x_btn = tk.Label(drag_bar, text="×", bg=BORDER, fg=FG2,
                         font=("Segoe UI", 13), cursor="hand2", padx=8)
        x_btn.pack(side=tk.RIGHT)
        x_btn.bind("<Button-1>", lambda e: self.root.destroy())
        x_btn.bind("<Enter>",    lambda e: x_btn.config(fg=RED))
        x_btn.bind("<Leave>",    lambda e: x_btn.config(fg=FG2))

        # Main two-column area
        body = tk.Frame(self.root, bg=BG, padx=8, pady=8)
        body.pack(fill=tk.BOTH, expand=True)

        # Left column — Notes (40% width)
        left = tk.Frame(body, bg=BG)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0,6))
        self._build_notes(left)

        # Right column — Calendar + Tasks stacked (60% width)
        right = tk.Frame(body, bg=BG, width=int(WIDGET_W * 0.50))
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right.pack_propagate(False)

        self._build_calendar_panel(right)
        tk.Frame(right, bg=BORDER, height=1).pack(fill=tk.X, pady=4)
        self._build_tasks_panel(right)

    # ─────────────────────────────────────────────────────────────────────────
    # NOTES  (left column, full height)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_notes(self, parent):
        hdr = tk.Frame(parent, bg=PANEL, padx=10, pady=6)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Notes", bg=PANEL, fg=FG,
                 font=("Segoe UI", 12, "bold")).pack(side=tk.LEFT)
        tk.Label(hdr, text="auto-saved", bg=PANEL, fg=FG2,
                 font=("Segoe UI", 8)).pack(side=tk.RIGHT)

        notes_frame = tk.Frame(parent, bg=PANEL, padx=6, pady=6)
        notes_frame.pack(fill=tk.BOTH, expand=True)

        self.notes_text = tk.Text(notes_frame, bg=PANEL, fg=FG,
                                  insertbackground=FG,
                                  relief=tk.FLAT, font=("Segoe UI", 10),
                                  wrap=tk.WORD, padx=4, pady=4,
                                  selectbackground=SEL_BG,
                                  selectforeground=SEL_FG,
                                  undo=True,
                                  highlightthickness=0)
        nsb = tk.Scrollbar(notes_frame, orient="vertical",
                           command=self.notes_text.yview)
        self.notes_text.configure(yscrollcommand=nsb.set)
        self.notes_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        nsb.pack(side=tk.RIGHT, fill=tk.Y)

        saved = self.data.get("notes", "")
        if saved: self.notes_text.insert("1.0", saved)
        self.notes_text.bind("<KeyRelease>", self._notes_changed)

    def _notes_changed(self, e=None):
        if self._notes_save_id: self.root.after_cancel(self._notes_save_id)
        self._notes_save_id = self.root.after(1500, self._save_notes)

    def _save_notes(self):
        self.data["notes"] = self.notes_text.get("1.0", tk.END).rstrip("\n")
        save_data(self.data)

    # ─────────────────────────────────────────────────────────────────────────
    # CALENDAR PANEL  (right column, top half)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_calendar_panel(self, parent):
        cal_outer = tk.Frame(parent, bg=PANEL)
        cal_outer.pack(fill=tk.BOTH, expand=True)

        # Tabs
        tab_bar = tk.Frame(cal_outer, bg=PANEL, padx=6, pady=4)
        tab_bar.pack(fill=tk.X)
        self.tab_btns = {}
        for label in ("Month","Week","Day"):
            btn = tk.Label(tab_bar, text=label, bg=PANEL, fg=FG2,
                           font=("Segoe UI",9), cursor="hand2", padx=10, pady=3)
            btn.pack(side=tk.LEFT, padx=2)
            btn.bind("<Button-1>", lambda e, l=label: self._switch_view(l))
            self.tab_btns[label] = btn

        # View container
        self.view_container = tk.Frame(cal_outer, bg=PANEL)
        self.view_container.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0,4))

        self._build_month_view()
        self._build_week_view()
        self._build_day_view()

        # Event adder (below calendar)
        self._build_event_adder(cal_outer)

        self._switch_view("Month")

    def _switch_view(self, name):
        self.view.set(name)
        for lbl, btn in self.tab_btns.items():
            if lbl == name:
                btn.config(bg=ACCENT, fg="#FFFFFF")
            else:
                btn.config(bg=PANEL, fg=FG2)
        self.month_frame.pack_forget()
        self.week_frame.pack_forget()
        self.day_frame.pack_forget()
        if name == "Month":
            self.month_frame.pack(fill=tk.BOTH, expand=True)
            self._render_month()
        elif name == "Week":
            self.week_frame.pack(fill=tk.BOTH, expand=True)
            self._render_week()
        else:
            self.day_frame.pack(fill=tk.BOTH, expand=True)
            self._render_day()
        self._refresh_adder_label()

    # ── Month view ────────────────────────────────────────────────────────────
    def _build_month_view(self):
        self.month_frame = tk.Frame(self.view_container, bg=PANEL)

        nav = tk.Frame(self.month_frame, bg=PANEL)
        nav.pack(fill=tk.X, pady=(0,3))
        tk.Button(nav, text="◀", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._month_nav(-1)).pack(side=tk.LEFT)
        self.lbl_month = tk.Label(nav, text="", bg=PANEL, fg=FG,
                                  font=("Segoe UI",11,"bold"))
        self.lbl_month.pack(side=tk.LEFT, expand=True)
        tk.Button(nav, text="▶", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._month_nav(1)).pack(side=tk.RIGHT)

        # Legend
        leg = tk.Frame(self.month_frame, bg=PANEL)
        leg.pack(anchor="center", pady=(0,3))
        for name, color in CATEGORIES.items():
            tk.Label(leg, text="⬤", bg=PANEL, fg=color,
                     font=("Segoe UI",7)).pack(side=tk.LEFT, padx=(2,0))
            tk.Label(leg, text=name, bg=PANEL, fg=FG2,
                     font=("Segoe UI",7)).pack(side=tk.LEFT, padx=(1,4))

        grid = tk.Frame(self.month_frame, bg=PANEL)
        grid.pack(anchor="center")
        for c, d in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]):
            clr = WKND_FG if c >= 5 else FG2
            tk.Label(grid, text=d, bg=PANEL, fg=clr,
                     font=("Segoe UI",8), width=4, anchor="center").grid(
                row=0, column=c, padx=1, pady=(0,2))

        self.month_cells = []
        for r in range(6):
            row_cells = []
            for c in range(7):
                cell = tk.Frame(grid, bg=PANEL, width=48, height=40, cursor="hand2")
                cell.grid(row=r+1, column=c, padx=1, pady=1)
                cell.grid_propagate(False)
                num  = tk.Label(cell, text="", bg=PANEL, fg=FG,
                                font=("Segoe UI",9), anchor="center")
                num.place(relx=0.5, rely=0.28, anchor="center")
                dots = tk.Frame(cell, bg=PANEL)
                dots.place(relx=0.5, rely=0.74, anchor="center")
                row_cells.append((cell, num, dots))
                for w in (cell, num, dots):
                    w.bind("<Button-1>", lambda e, rr=r, cc=c: self._month_click(rr, cc))
            self.month_cells.append(row_cells)

    def _render_month(self):
        self.lbl_month.config(
            text=datetime.date(self.cal_year, self.cal_mon, 1).strftime("%B %Y"))
        for row in self.month_cells:
            for cell, num, dots in row:
                cell.config(bg=PANEL); num.config(bg=PANEL, text="")
                dots.config(bg=PANEL)
                for w in dots.winfo_children(): w.destroy()

        for r, week in enumerate(calendar.monthcalendar(self.cal_year, self.cal_mon)):
            for c, day in enumerate(week):
                if day == 0: continue
                cell, num, dots = self.month_cells[r][c]
                dk     = date_key(self.cal_year, self.cal_mon, day)
                events = self.data["events"].get(dk, [])
                is_today = (day==self.today.day and self.cal_mon==self.today.month
                            and self.cal_year==self.today.year)
                is_sel  = self.selected==datetime.date(self.cal_year, self.cal_mon, day)
                is_wknd = c >= 5

                if is_today:   bg, fg = TODAY_BG, TODAY_FG
                elif is_sel:   bg, fg = SEL_BG, SEL_FG
                else:          bg, fg = PANEL, (WKND_FG if is_wknd else FG)

                cell.config(bg=bg); num.config(bg=bg, fg=fg, text=str(day))
                dots.config(bg=bg)
                for ev in events[:5]:
                    col = CATEGORIES.get(ev.get("category","General"), FG2)
                    tk.Label(dots, text="⬤", bg=bg, fg=col,
                             font=("Segoe UI",5)).pack(side=tk.LEFT, padx=1)

    def _month_nav(self, d):
        self.cal_mon += d
        if self.cal_mon > 12: self.cal_mon=1;  self.cal_year+=1
        elif self.cal_mon < 1: self.cal_mon=12; self.cal_year-=1
        self._render_month()

    def _month_click(self, r, c):
        cal = calendar.monthcalendar(self.cal_year, self.cal_mon)
        if r >= len(cal): return
        day = cal[r][c]
        if day == 0: return
        self.selected = datetime.date(self.cal_year, self.cal_mon, day)
        self._render_month(); self._refresh_adder_label()

    # ── Week view ─────────────────────────────────────────────────────────────
    def _build_week_view(self):
        self.week_frame = tk.Frame(self.view_container, bg=PANEL)
        nav = tk.Frame(self.week_frame, bg=PANEL)
        nav.pack(fill=tk.X, pady=(0,3))
        tk.Button(nav, text="◀", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._week_nav(-1)).pack(side=tk.LEFT)
        self.lbl_week = tk.Label(nav, text="", bg=PANEL, fg=FG,
                                 font=("Segoe UI",10,"bold"))
        self.lbl_week.pack(side=tk.LEFT, expand=True)
        tk.Button(nav, text="▶", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._week_nav(1)).pack(side=tk.RIGHT)
        self.week_grid = tk.Frame(self.week_frame, bg=PANEL)
        self.week_grid.pack(fill=tk.BOTH)
        self.week_day_frames = []
        for c in range(7):
            cf = tk.Frame(self.week_grid, bg=PANEL, cursor="hand2",
                          relief=tk.FLAT, bd=1)
            cf.grid(row=0, column=c, padx=1, sticky="nsew")
            self.week_grid.columnconfigure(c, weight=1)
            self.week_day_frames.append(cf)
            cf.bind("<Button-1>", lambda e, cc=c: self._week_click(cc))

    def _render_week(self):
        ws = self.week_start
        we = ws + datetime.timedelta(days=6)
        self.lbl_week.config(text=f"{ws.strftime('%b %d')} – {we.strftime('%b %d, %Y')}")
        for c, frame in enumerate(self.week_day_frames):
            for w in frame.winfo_children(): w.destroy()
            day    = ws + datetime.timedelta(days=c)
            dk     = date_key(day.year, day.month, day.day)
            evs    = self.data["events"].get(dk, [])
            is_today = day == self.today
            is_sel   = day == self.selected
            is_wknd  = c >= 5
            if is_today:  hbg, hfg = TODAY_BG, TODAY_FG
            elif is_sel:  hbg, hfg = SEL_BG, SEL_FG
            else:         hbg, hfg = PANEL, (WKND_FG if is_wknd else FG)
            hdr = tk.Label(frame, text=day.strftime("%a\n%d"), bg=hbg, fg=hfg,
                           font=("Segoe UI",8,"bold"), justify="center", pady=3)
            hdr.pack(fill=tk.X)
            hdr.bind("<Button-1>", lambda e, cc=c: self._week_click(cc))
            for ev in evs[:3]:
                col = CATEGORIES.get(ev.get("category","General"), FG2)
                el = tk.Label(frame, text=ev["title"][:9], bg=col, fg=PANEL,
                              font=("Segoe UI",6), wraplength=50, justify="center", pady=1)
                el.pack(fill=tk.X, pady=1, padx=1)
                el.bind("<Button-1>", lambda e, cc=c: self._week_click(cc))
            if len(evs)>3:
                tk.Label(frame, text=f"+{len(evs)-3}", bg=PANEL, fg=FG2,
                         font=("Segoe UI",6)).pack()

    def _week_nav(self, d):
        self.week_start += datetime.timedelta(weeks=d)
        self._render_week()

    def _week_click(self, col):
        self.selected = self.week_start + datetime.timedelta(days=col)
        self._render_week(); self._refresh_adder_label()

    # ── Day view ──────────────────────────────────────────────────────────────
    def _build_day_view(self):
        self.day_frame = tk.Frame(self.view_container, bg=PANEL)
        nav = tk.Frame(self.day_frame, bg=PANEL)
        nav.pack(fill=tk.X, pady=(0,3))
        tk.Button(nav, text="◀", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._day_nav(-1)).pack(side=tk.LEFT)
        self.lbl_day_hdr = tk.Label(nav, text="", bg=PANEL, fg=FG,
                                    font=("Segoe UI",10,"bold"))
        self.lbl_day_hdr.pack(side=tk.LEFT, expand=True)
        tk.Button(nav, text="▶", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",10), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=lambda: self._day_nav(1)).pack(side=tk.RIGHT)
        outer = tk.Frame(self.day_frame, bg=PANEL)
        outer.pack(fill=tk.BOTH, expand=True)
        self.day_canvas = tk.Canvas(outer, bg=PANEL, highlightthickness=0, height=180)
        sb = tk.Scrollbar(outer, orient="vertical", command=self.day_canvas.yview)
        self.day_canvas.configure(yscrollcommand=sb.set)
        self.day_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.day_canvas.bind("<MouseWheel>",
            lambda e: self.day_canvas.yview_scroll(-1*(e.delta//120),"units"))

    def _render_day(self):
        self.lbl_day_hdr.config(text=fmt_short(self.selected))
        self.day_canvas.delete("all")
        dk  = date_key(self.selected.year, self.selected.month, self.selected.day)
        evs = self.data["events"].get(dk, [])

        # Build bucketed map
        timed, untimed = {}, []
        for ev in evs:
            hk = ev.get("hour")
            if hk and hk in HOUR_KEYS: timed.setdefault(hk, []).append(ev)
            else: untimed.append(ev)

        total_h  = len(HOUR_KEYS) * SLOT_H
        time_col = 48
        ev_x0    = time_col + 4
        # canvas width determined at render time
        self.day_canvas.update_idletasks()
        cw = self.day_canvas.winfo_width() or 320
        ev_x1 = cw - 6

        self.day_canvas.configure(scrollregion=(0,0,cw, total_h+8))

        now_min = None
        if self.selected == self.today:
            n = datetime.datetime.now()
            now_min = n.hour*60 + n.minute

        day_start = _H_RANGE[0]*60

        for i, (hk, hlabel) in enumerate(zip(HOUR_KEYS, HOURS)):
            y0, y1 = i*SLOT_H, (i+1)*SLOT_H
            h_val = int(hk[:2])
            is_now = now_min is not None and h_val*60 <= now_min < h_val*60+60
            row_fill = "#EEF0FF" if is_now else PANEL
            self.day_canvas.create_rectangle(0, y0, cw, y1, fill=row_fill, outline="")
            self.day_canvas.create_line(0, y0, cw, y0, fill=BORDER)
            self.day_canvas.create_line(time_col, y0, time_col, y1, fill=BORDER)
            self.day_canvas.create_text(time_col-4, y0+SLOT_H//2, text=hlabel,
                                        anchor="e", fill=ACCENT if is_now else FG2,
                                        font=("Segoe UI",7))
            # empty slot click hint
            self.day_canvas.create_rectangle(ev_x0, y0+2, ev_x1, y1-2,
                                             fill="", outline="", tags=(f"s{i}",))

        # Current time line
        if now_min is not None:
            ny = (now_min - day_start)*SLOT_H/60
            self.day_canvas.create_line(time_col, ny, ev_x1, ny,
                                        fill=ACCENT, width=2, dash=(4,3))

        # Draw events as full colored blocks
        for ev in evs:
            s24, e24 = ev.get("start"), ev.get("end")
            cat  = ev.get("category","General")
            col  = CATEGORIES.get(cat, FG2)
            title = ev.get("title","")
            s_min = t_to_min(s24)
            e_min = t_to_min(e24)
            if s_min is not None:
                sc = max(s_min, day_start)
                ec = min(e_min if (e_min and e_min>s_min) else s_min+60,
                         day_start + len(HOUR_KEYS)*60)
                y0_ev = (sc-day_start)*SLOT_H/60
                y1_ev = (ec-day_start)*SLOT_H/60
                # Block
                self.day_canvas.create_rectangle(ev_x0, y0_ev+2, ev_x1, y1_ev-2,
                                                 fill=col, outline="")
                # Text
                bh = y1_ev-y0_ev-4
                if bh >= 12:
                    ts = (f" {fmt_t(s24)}–{fmt_t(e24)}" if s24 and e24
                          else (f" {fmt_t(s24)}" if s24 else ""))
                    self.day_canvas.create_text(ev_x0+5, y0_ev+bh//2+2,
                                               text=title+ts, anchor="w",
                                               fill=PANEL if col not in ("#FFFFFF","#F0F2F8") else FG,
                                               font=("Segoe UI",8,"bold"),
                                               width=ev_x1-ev_x0-8)
            else:
                hk_b = ev.get("hour")
                if hk_b and hk_b in HOUR_KEYS:
                    i_b = HOUR_KEYS.index(hk_b)
                    y0_b = i_b*SLOT_H
                    self.day_canvas.create_rectangle(ev_x0, y0_b+2, ev_x1, y0_b+16,
                                                     fill=col, outline="")
                    self.day_canvas.create_text(ev_x0+5, y0_b+9, text=title,
                                               anchor="w", fill=PANEL,
                                               font=("Segoe UI",7,"bold"))

        def _click(event):
            y = self.day_canvas.canvasy(event.y)
            idx = int(y // SLOT_H)
            if 0 <= idx < len(HOUR_KEYS): self._quick_add_hour(HOUR_KEYS[idx])
        self.day_canvas.bind("<Button-1>", _click)

        if now_min is not None:
            self.day_canvas.yview_moveto(max(0,(now_min-day_start-60)/(len(HOUR_KEYS)*60)))

    def _day_nav(self, d):
        self.selected += datetime.timedelta(days=d)
        self.week_start = self.selected-datetime.timedelta(days=self.selected.weekday())
        self.cal_year=self.selected.year; self.cal_mon=self.selected.month
        self._render_day(); self._refresh_adder_label()

    def _quick_add_hour(self, hk):
        try:
            h, mi = int(hk[:2]), int(hk[3:5])
            ap="AM" if h<12 else "PM"; h12=h if 1<=h<=12 else (12 if h==0 else h-12)
            eh=h+1; eap="AM" if eh<12 else "PM"; eh12=eh if 1<=eh<=12 else (12 if eh==0 else eh-12)
            ss, es = f"{h12}:{mi:02d} {ap}", f"{eh12}:{mi:02d} {eap}"
        except: ss, es = "9:00 AM","10:00 AM"
        self.start_entry.delete(0,tk.END); self.start_entry.insert(0,ss); self.start_entry.config(fg=FG)
        self.end_entry.delete(0,tk.END);   self.end_entry.insert(0,es);   self.end_entry.config(fg=FG)
        self.ev_entry_widget.focus_set()
        if self.ev_entry_widget.get()=="New event…":
            self.ev_entry_widget.delete(0,tk.END); self.ev_entry_widget.config(fg=FG)

    # ── Event adder ───────────────────────────────────────────────────────────
    def _build_event_adder(self, parent):
        self.adder_frame = tk.Frame(parent, bg=PANEL, padx=6, pady=4)
        self.adder_frame.pack(fill=tk.X)

        self.lbl_adder = tk.Label(self.adder_frame, text="", bg=PANEL, fg=FG,
                                  font=("Segoe UI",9,"bold"), anchor="w")
        self.lbl_adder.pack(fill=tk.X, pady=(0,3))

        inp = tk.Frame(self.adder_frame, bg=BG, padx=6, pady=4)
        inp.pack(fill=tk.X, pady=(0,3))
        self.ev_entry_var = tk.StringVar()
        self.ev_entry_widget = tk.Entry(inp, textvariable=self.ev_entry_var,
                                        bg=BG, fg=FG, insertbackground=FG,
                                        relief=tk.FLAT, font=("Segoe UI",10))
        self.ev_entry_widget.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.ev_entry_widget.insert(0,"New event…"); self.ev_entry_widget.config(fg=FG2)
        self.ev_entry_widget.bind("<FocusIn>",
            lambda e: (self.ev_entry_widget.delete(0,tk.END),self.ev_entry_widget.config(fg=FG))
            if self.ev_entry_widget.get()=="New event…" else None)
        self.ev_entry_widget.bind("<FocusOut>",
            lambda e: (self.ev_entry_widget.insert(0,"New event…"),self.ev_entry_widget.config(fg=FG2))
            if not self.ev_entry_widget.get() else None)
        self.ev_entry_widget.bind("<Return>", lambda e: self._add_event())
        add_lbl = tk.Label(inp, text="+", bg=BG, fg=ACCENT,
                           font=("Segoe UI",16,"bold"), cursor="hand2")
        add_lbl.pack(side=tk.RIGHT)
        add_lbl.bind("<Button-1>", lambda e: self._add_event())

        # Categories
        cat_row = tk.Frame(self.adder_frame, bg=PANEL)
        cat_row.pack(fill=tk.X, pady=(0,3))
        self.ev_cat_var = tk.StringVar(value="General")
        self.ev_cat_btns = {}
        for name, color in CATEGORIES.items():
            btn = tk.Label(cat_row, text=name, bg=BG, fg=color,
                           font=("Segoe UI",7), cursor="hand2", padx=4, pady=2)
            btn.pack(side=tk.LEFT, padx=2)
            btn.bind("<Button-1>", lambda e, n=name: self._sel_ev_cat(n))
            self.ev_cat_btns[name] = btn
        self._sel_ev_cat("General")

        # Time fields
        self.hour_row = tk.Frame(self.adder_frame, bg=BG, padx=6, pady=4)
        tk.Label(self.hour_row, text="Start", bg=BG, fg=FG2,
                 font=("Segoe UI",9)).pack(side=tk.LEFT, padx=(0,4))
        self.start_time_var = tk.StringVar()
        self.start_entry = tk.Entry(self.hour_row, textvariable=self.start_time_var,
                                    bg=BG, fg=FG, insertbackground=FG,
                                    relief=tk.FLAT, font=("Segoe UI",9), width=8)
        self.start_entry.pack(side=tk.LEFT)
        self.start_entry.insert(0,"9:00 AM"); self.start_entry.config(fg=FG2)
        self.start_entry.bind("<FocusIn>",
            lambda e:(self.start_entry.select_range(0,tk.END),self.start_entry.config(fg=FG)))
        self.start_entry.bind("<FocusOut>", lambda e: self.start_entry.config(fg=FG2))
        tk.Label(self.hour_row, text="to", bg=BG, fg=FG2,
                 font=("Segoe UI",9)).pack(side=tk.LEFT, padx=6)
        tk.Label(self.hour_row, text="End", bg=BG, fg=FG2,
                 font=("Segoe UI",9)).pack(side=tk.LEFT, padx=(0,4))
        self.end_time_var = tk.StringVar()
        self.end_entry = tk.Entry(self.hour_row, textvariable=self.end_time_var,
                                  bg=BG, fg=FG, insertbackground=FG,
                                  relief=tk.FLAT, font=("Segoe UI",9), width=8)
        self.end_entry.pack(side=tk.LEFT)
        self.end_entry.insert(0,"10:00 AM"); self.end_entry.config(fg=FG2)
        self.end_entry.bind("<FocusIn>",
            lambda e:(self.end_entry.select_range(0,tk.END),self.end_entry.config(fg=FG)))
        self.end_entry.bind("<FocusOut>", lambda e: self.end_entry.config(fg=FG2))
        self.time_err = tk.Label(self.adder_frame, text="", bg=PANEL, fg=RED,
                                 font=("Segoe UI",8))
        self._refresh_adder_label()

    def _refresh_adder_label(self):
    	self.lbl_adder.config(text=f"Add event · {fmt_short(self.selected)}")
    	self.hour_row.pack(fill=tk.X, pady=(0,2))
    	self.time_err.pack(fill=tk.X)

    def _sel_ev_cat(self, name):
        self.ev_cat_var.set(name)
        for n, btn in self.ev_cat_btns.items():
            btn.config(bg=ACCENT if n==name else BG,
                       fg=PANEL if n==name else CATEGORIES[n])

    def _add_event(self):
        title = self.ev_entry_var.get().strip()
        if not title or title=="New event…": return
        s24=e24=None
        sr,er = self.start_time_var.get(), self.end_time_var.get()
        if sr not in ("","9:00 AM") or er not in ("","10:00 AM"):
            s24=parse_time(sr); e24=parse_time(er)
            if s24 is None or e24 is None:
                self.time_err.config(text="Invalid time — try '9:30 AM' or '14:00'"); return
            self.time_err.config(text="")
        dk = date_key(self.selected.year,self.selected.month,self.selected.day)
        self.data["events"].setdefault(dk,[]).append({
            "title":title,"category":self.ev_cat_var.get(),
            "hour":(s24[:3]+"00") if s24 else None,"start":s24,"end":e24})
        save_data(self.data)
        self.ev_entry_var.set("")
        self.ev_entry_widget.config(fg=FG2); self.ev_entry_widget.insert(0,"New event…")
        self.start_entry.delete(0,tk.END); self.start_entry.insert(0,"9:00 AM"); self.start_entry.config(fg=FG2)
        self.end_entry.delete(0,tk.END);   self.end_entry.insert(0,"10:00 AM"); self.end_entry.config(fg=FG2)
        v=self.view.get()
        if v=="Month": self._render_month()
        elif v=="Week": self._render_week()
        else: self._render_day()

    # ─────────────────────────────────────────────────────────────────────────
    # TASKS  (right column, bottom half)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_tasks_panel(self, parent):
        hdr = tk.Frame(parent, bg=PANEL, padx=6, pady=4)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Tasks", bg=PANEL, fg=FG,
                 font=("Segoe UI",11,"bold")).pack(side=tk.LEFT)
        self.lbl_count = tk.Label(hdr, text="", bg=PANEL, fg=FG2, font=("Segoe UI",8))
        self.lbl_count.pack(side=tk.LEFT, padx=6)
        tk.Button(hdr, text="Clear done", bg=PANEL, fg=FG2, relief=tk.FLAT, bd=0,
                  font=("Segoe UI",8), cursor="hand2",
                  activebackground=PANEL, activeforeground=FG,
                  command=self._clear_done).pack(side=tk.RIGHT)

        list_outer = tk.Frame(parent, bg=PANEL, padx=4, pady=2)
        list_outer.pack(fill=tk.BOTH, expand=True)
        canvas = tk.Canvas(list_outer, bg=PANEL, highlightthickness=0, height=120)
        sb = tk.Scrollbar(list_outer, orient="vertical", command=canvas.yview)
        self.todo_frame = tk.Frame(canvas, bg=PANEL)
        self.todo_frame.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=self.todo_frame, anchor="nw",
                             width=int(WIDGET_W*0.50)-20)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.bind("<MouseWheel>",
            lambda e: canvas.yview_scroll(-1*(e.delta//120),"units"))

        # Input row — always visible, packed after the scrollable list
        inp = tk.Frame(parent, bg=BORDER, padx=8, pady=8)
        inp.pack(fill=tk.X, side=tk.BOTTOM)
        self.todo_entry_var = tk.StringVar()
        self.todo_entry = tk.Entry(inp, textvariable=self.todo_entry_var,
                                   bg=PANEL, fg=FG, insertbackground=FG,
                                   relief=tk.FLAT, font=("Segoe UI",11))
        self.todo_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0,6))
        self.todo_entry.insert(0,"Add a task…"); self.todo_entry.config(fg=FG2)
        self.todo_entry.bind("<FocusIn>",  self._task_focus_in)
        self.todo_entry.bind("<FocusOut>", self._task_focus_out)
        self.todo_entry.bind("<Return>",   self._add_task)
        add = tk.Label(inp, text="+", bg=BORDER, fg=ACCENT,
                       font=("Segoe UI",18,"bold"), cursor="hand2")
        add.pack(side=tk.RIGHT)
        add.bind("<Button-1>", self._add_task)
        self._render_tasks()

    def _render_tasks(self):
        for w in self.todo_frame.winfo_children(): w.destroy()
        todos = self.data["todos"]
        done  = sum(1 for t in todos if t.get("done"))
        self.lbl_count.config(text=f"{done}/{len(todos)} done" if todos else "")
        if not todos:
            tk.Label(self.todo_frame, text="No tasks yet!", bg=PANEL, fg=FG2,
                     font=("Segoe UI",9), anchor="w").pack(fill=tk.X, padx=6, pady=4)
            return
        for i, todo in enumerate(todos):
            is_done = todo.get("done",False)
            row = tk.Frame(self.todo_frame, bg=PANEL, pady=2)
            row.pack(fill=tk.X, padx=4)
            chk = tk.Label(row, text="☑" if is_done else "☐", bg=PANEL,
                           fg=GREEN if is_done else FG2,
                           font=("Segoe UI",11), cursor="hand2")
            chk.pack(side=tk.LEFT, padx=(0,4))
            chk.bind("<Button-1>", lambda e, ii=i: self._toggle_task(ii))
            lbl = tk.Label(row, text=todo["text"], bg=PANEL,
                           fg=FG2 if is_done else FG,
                           font=("Segoe UI",10,"overstrike" if is_done else ""),
                           anchor="w", wraplength=int(WIDGET_W*0.45), justify="left")
            lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            lbl.bind("<Button-1>", lambda e, ii=i: self._toggle_task(ii))
            del_btn = tk.Label(row, text="×", bg=PANEL, fg=PANEL,
                               font=("Segoe UI",11), cursor="hand2")
            del_btn.pack(side=tk.RIGHT)
            del_btn.bind("<Button-1>", lambda e, ii=i: self._delete_task(ii))
            for w in (row, lbl, chk):
                w.bind("<Enter>", lambda e, d=del_btn: d.config(fg=RED))
                w.bind("<Leave>", lambda e, d=del_btn: d.config(fg=PANEL))

    def _task_focus_in(self, e):
        if self.todo_entry.get()=="Add a task…":
            self.todo_entry.delete(0,tk.END); self.todo_entry.config(fg=FG)

    def _task_focus_out(self, e):
        if not self.todo_entry.get():
            self.todo_entry.insert(0,"Add a task…"); self.todo_entry.config(fg=FG2)

    def _add_task(self, e=None):
        text = self.todo_entry_var.get().strip()
        if text and text!="Add a task…":
            self.data["todos"].append({"text":text,"done":False})
            save_data(self.data)
            self.todo_entry_var.set(""); self.todo_entry.config(fg=FG)
            self._render_tasks()

    def _toggle_task(self, idx):
        self.data["todos"][idx]["done"] = not self.data["todos"][idx].get("done")
        save_data(self.data); self._render_tasks()

    def _delete_task(self, idx):
        self.data["todos"].pop(idx); save_data(self.data); self._render_tasks()

    def _clear_done(self):
        self.data["todos"]=[t for t in self.data["todos"] if not t.get("done")]
        save_data(self.data); self._render_tasks()

    # ── Drag ──────────────────────────────────────────────────────────────────
    def _bind_drag(self, w):
        w.bind("<ButtonPress-1>", self._drag_start)
        w.bind("<B1-Motion>",     self._drag_motion)

    def _drag_start(self, e):
        self._drag_x = e.x_root-self.root.winfo_x()
        self._drag_y = e.y_root-self.root.winfo_y()

    def _drag_motion(self, e):
        self.root.geometry(f"+{e.x_root-self._drag_x}+{e.y_root-self._drag_y}")

    # ── Clock (no display, just keeps today current) ──────────────────────────
    def _tick(self):
        now = datetime.date.today()
        if now != self.today:
            self.today = now
            if self.view.get()=="Month": self._render_month()
            elif self.view.get()=="Week": self._render_week()
            else: self._render_day()
        self.root.after(60_000, self._tick)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    DesktopWidget().run()
