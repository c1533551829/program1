"""
Desktop Pomodoro Timer
A beautiful, modern Pomodoro timer built with tkinter.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import json
import os
import subprocess
from pathlib import Path
import math

# ── Configuration ──────────────────────────────────────────────────────────
CONFIG_FILE = Path.home() / ".pomodoro_config.json"
DEFAULT_CONFIG = {
    "pomodoro": 25,
    "short_break": 5,
    "long_break": 15,
    "long_break_interval": 4,  # every N pomodoros
    "volume": 0.5,
    "always_on_top": True,
}

THEME = {
    "bg": "#1a1a2e",
    "fg": "#e0e0e0",
    "accent": "#e94560",
    "accent2": "#0f3460",
    "accent3": "#16213e",
    "success": "#4ecca3",
    "warning": "#ffc107",
    "font_display": ("Segoe UI", 64, "bold"),
    "font_title": ("Segoe UI", 16, "normal"),
    "font_label": ("Segoe UI", 12),
    "font_button": ("Segoe UI", 14, "bold"),
    "font_small": ("Segoe UI", 10),
}


class PomodoroTimer:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("番茄钟 Pomodoro Timer")
        self.root.configure(bg=THEME["bg"])
        self.root.minsize(400, 520)

        self.load_config()

        # Timer state
        self.mode = "pomodoro"  # pomodoro | short_break | long_break
        self.state = "idle"     # idle | running | paused
        self.time_left = self.config["pomodoro"] * 60
        self.completed_pomodoros = 0
        self.current_pomodoro_cycle = 0

        # ── Window setup ──
        self.root.geometry("420x560+{}+{}".format(
            (self.root.winfo_screenwidth() - 420) // 2,
            (self.root.winfo_screenheight() - 560) // 2
        ))
        self.root.attributes("-topmost", self.config.get("always_on_top", True))
        self.root.resizable(False, False)

        # ── UI ──
        self.canvas_size = 260
        self.build_ui()

        # ── Notification sound ──
        self._init_sound()

        # ── Keyboard shortcuts ──
        self.root.bind("<space>", lambda e: self.toggle_timer())
        self.root.bind("<r>", lambda e: self.reset_timer())
        self.root.bind("<Escape>", lambda e: self.root.iconify())

        # ── Tray icon minimize ──
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # ── Update loop ──
        self.update_display()
        self.root.mainloop()

    # ── Sound ──────────────────────────────────────────────────────────────
    def _init_sound(self):
        """Try to initialize sound notification."""
        self.sound_enabled = True
        try:
            import winsound
            self._play_sound = lambda: winsound.PlaySound(
                SystemExit  # just a beep fallback
            )
            # Use a proper beep
            self._play_sound = lambda: (
                winsound.Beep(880, 300),
                winsound.Beep(1100, 200),
            )
        except Exception:
            self.sound_enabled = False

    # ── Config ─────────────────────────────────────────────────────────────
    def load_config(self):
        try:
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE) as f:
                    self.config = {**DEFAULT_CONFIG, **json.load(f)}
            else:
                self.config = dict(DEFAULT_CONFIG)
        except Exception:
            self.config = dict(DEFAULT_CONFIG)

    def save_config(self):
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(self.config, f, indent=2)
        except Exception:
            pass

    # ── UI Build ───────────────────────────────────────────────────────────
    def build_ui(self):
        self.root.columnconfigure(0, weight=1)

        # ── Top: Mode indicator + settings ──
        top_frame = tk.Frame(self.root, bg=THEME["bg"])
        top_frame.grid(row=0, column=0, pady=(20, 0), sticky="ew")
        top_frame.columnconfigure(1, weight=1)

        self.mode_label = tk.Label(
            top_frame, text="专注工作", font=THEME["font_title"],
            fg=THEME["accent"], bg=THEME["bg"]
        )
        self.mode_label.grid(row=0, column=0, padx=(20, 0))

        # Settings button
        settings_btn = tk.Label(
            top_frame, text="⚙", font=("Segoe UI", 18),
            fg=THEME["fg"], bg=THEME["bg"], cursor="hand2"
        )
        settings_btn.grid(row=0, column=1, sticky="e", padx=(0, 20))
        settings_btn.bind("<Button-1>", lambda e: self.open_settings())

        # ── Canvas: Circular progress ──
        self.canvas = tk.Canvas(
            self.root, width=self.canvas_size, height=self.canvas_size,
            bg=THEME["bg"], highlightthickness=0
        )
        self.canvas.grid(row=1, column=0, pady=(15, 0))

        # ── Time text ──
        self.time_var = tk.StringVar(value="25:00")
        self.time_label = tk.Label(
            self.root, textvariable=self.time_var, font=THEME["font_display"],
            fg=THEME["fg"], bg=THEME["bg"]
        )
        self.time_label.grid(row=2, column=0, pady=(5, 0))

        # ── Status label ──
        self.status_var = tk.StringVar(value="按 空格键 开始")
        self.status_label = tk.Label(
            self.root, textvariable=self.status_var, font=THEME["font_label"],
            fg="#888888", bg=THEME["bg"]
        )
        self.status_label.grid(row=3, column=0, pady=(0, 10))

        # ── Buttons frame ──
        btn_frame = tk.Frame(self.root, bg=THEME["bg"])
        btn_frame.grid(row=4, column=0, pady=(5, 0))

        self.start_btn = self._make_button(
            btn_frame, "▶  开始", self.toggle_timer,
            THEME["success"], 0, 0
        )
        self.reset_btn = self._make_button(
            btn_frame, "↺  重置", self.reset_timer,
            THEME["accent2"], 0, 1, padx=(10, 0)
        )

        # ── Pomodoro count ──
        self.pomo_var = tk.StringVar(value="🍅 已完成: 0")
        self.pomo_label = tk.Label(
            self.root, textvariable=self.pomo_var, font=THEME["font_label"],
            fg="#aaaaaa", bg=THEME["bg"]
        )
        self.pomo_label.grid(row=5, column=0, pady=(20, 0))

        # ── Mode switch bar ──
        mode_frame = tk.Frame(self.root, bg=THEME["accent3"], bd=0,
                              highlightthickness=0)
        mode_frame.grid(row=6, column=0, pady=(15, 20), padx=30, sticky="ew")
        mode_frame.columnconfigure(0, weight=1)
        mode_frame.columnconfigure(1, weight=1)
        mode_frame.columnconfigure(2, weight=1)

        self.mode_btns = {}
        for i, (key, label, color) in enumerate([
            ("pomodoro", "🍅 专注", THEME["accent"]),
            ("short_break", "☕ 短休", THEME["success"]),
            ("long_break", "🌙 长休", THEME["warning"]),
        ]):
            btn = tk.Label(
                mode_frame, text=label, font=THEME["font_small"],
                fg=color if key == "pomodoro" else "#666666",
                bg=THEME["accent3"], cursor="hand2", padx=5, pady=6
            )
            btn.grid(row=0, column=i, sticky="ew")
            btn.bind("<Button-1>", lambda e, k=key: self.switch_mode(k))
            self.mode_btns[key] = btn

    def _make_button(self, parent, text, command, color, row, col,
                     padx=(0, 0)):
        btn = tk.Label(
            parent, text=text, font=THEME["font_button"],
            fg="white", bg=color, cursor="hand2", padx=20, pady=8
        )
        btn.grid(row=row, column=col, padx=padx)
        btn.bind("<Button-1>", lambda e: command())
        btn.bind("<Enter>", lambda e, b=btn, c=color: b.configure(
            bg=self._lighten_color(c)))
        btn.bind("<Leave>", lambda e, b=btn, c=color: b.configure(bg=c))
        return btn

    @staticmethod
    def _lighten_color(hex_color, factor=0.2):
        hex_color = hex_color.lstrip("#")
        r, g, b = int(hex_color[:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        r = min(255, int(r + (255 - r) * factor))
        g = min(255, int(g + (255 - g) * factor))
        b = min(255, int(b + (255 - b) * factor))
        return f"#{r:02x}{g:02x}{b:02x}"

    # ── Drawing ────────────────────────────────────────────────────────────
    def draw_progress(self, pct):
        self.canvas.delete("all")
        cx = cy = self.canvas_size // 2
        r = self.canvas_size // 2 - 20

        # Background circle
        self.canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline=THEME["accent3"], width=8, tags="bg"
        )

        # Progress arc
        if pct > 0:
            angle = 360 * pct
            self.canvas.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=90, extent=-angle,
                outline=THEME["accent"], width=8, style="arc",
                tags="progress"
            )

        # Center mode icon
        icons = {
            "pomodoro": "🍅",
            "short_break": "☕",
            "long_break": "🌙",
        }
        self.canvas.create_text(
            cx, cy, text=icons.get(self.mode, "🍅"),
            font=("Segoe UI Emoji", 48), tags="icon"
        )

    # ── Timer Logic ────────────────────────────────────────────────────────
    def toggle_timer(self):
        if self.state == "idle" or self.state == "paused":
            self.state = "running"
            self.status_var.set("🔴 专注中...")
            self.start_btn.configure(text="⏸  暂停", bg=THEME["warning"])
            threading.Thread(target=self._run_timer, daemon=True).start()
        elif self.state == "running":
            self.state = "paused"
            self.status_var.set("⏸ 已暂停")
            self.start_btn.configure(text="▶  继续", bg=THEME["success"])

    def reset_timer(self):
        self.state = "idle"
        self.time_left = self._get_mode_duration()
        self.status_var.set("按 空格键 开始")
        self.start_btn.configure(text="▶  开始", bg=THEME["success"])
        self.update_display()

    def switch_mode(self, mode):
        if self.state == "running":
            return  # Don't switch while running
        self.mode = mode
        self.state = "idle"
        self.time_left = self._get_mode_duration()
        self.status_var.set("按 空格键 开始")
        self.start_btn.configure(text="▶  开始", bg=THEME["success"])
        self._update_mode_ui()
        self.update_display()

    def _update_mode_ui(self):
        labels = {
            "pomodoro": ("🍅 专注工作", THEME["accent"]),
            "short_break": ("☕ 短休息", THEME["success"]),
            "long_break": ("🌙 长休息", THEME["warning"]),
        }
        text, color = labels.get(self.mode, labels["pomodoro"])
        self.mode_label.configure(text=text, fg=color)
        for key, btn in self.mode_btns.items():
            lbl, clr = labels[key]
            btn.configure(fg=clr if key == self.mode else "#666666")

    def _get_mode_duration(self):
        return self.config[self.mode] * 60

    def _run_timer(self):
        while self.state == "running" and self.time_left > 0:
            time.sleep(0.1)
            if self.state != "running":
                break
            self.time_left = max(0, self.time_left - 0.1)
            self.update_display()

        if self.state == "running" and self.time_left <= 0:
            self.root.after(0, self._timer_complete)

    def update_display(self):
        mins = int(self.time_left // 60)
        secs = int(self.time_left % 60)
        self.time_var.set(f"{mins:02d}:{secs:02d}")

        total = self._get_mode_duration()
        pct = 1 - (self.time_left / total) if total > 0 else 0
        self.draw_progress(pct)

        # Update window title
        self.root.title(f"{mins:02d}:{secs:02d} - 番茄钟")

        if self.state == "running":
            self.root.after(200, self.update_display)

    def _timer_complete(self):
        self.state = "idle"

        if self.mode == "pomodoro":
            self.completed_pomodoros += 1
            self.current_pomodoro_cycle += 1
            self.pomo_var.set(f"🍅 已完成: {self.completed_pomodoros}")

            # Determine next break
            if self.current_pomodoro_cycle >= self.config["long_break_interval"]:
                next_mode = "long_break"
                self.current_pomodoro_cycle = 0
            else:
                next_mode = "short_break"
        else:
            # Break over, back to pomodoro
            next_mode = "pomodoro"

        self.mode = next_mode
        self.time_left = self._get_mode_duration()
        self._update_mode_ui()
        self.update_display()
        self.start_btn.configure(text="▶  开始", bg=THEME["success"])
        self.status_var.set(f"✅ {self._mode_name(next_mode)} — 按空格键开始")

        # Notify
        self._notify()

        # Auto-flash window
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _mode_name(self, mode):
        names = {
            "pomodoro": "专注时间到！",
            "short_break": "短休息结束",
            "long_break": "长休息结束",
        }
        return names.get(mode, "")

    def _notify(self):
        """Notify the user via sound and optional system notification."""
        # Sound
        if self.sound_enabled:
            try:
                import winsound
                winsound.Beep(880, 300)
                winsound.Beep(1100, 200)
            except Exception:
                pass

        # System notification (try PowerShell balloon tip)
        try:
            title = "🍅 番茄钟"
            msg = {
                "pomodoro": "专注时间到！休息一下吧 💪",
                "short_break": "短休息结束，继续加油！",
                "long_break": "长休息结束，开始新的专注！",
            }.get(self.mode, "时间到！")
            ps_cmd = f'''
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
            $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
            $textNodes = $template.GetElementsByTagName("text")
            $textNodes.Item(0).AppendChild($template.CreateTextNode("{title}")) > $null
            $textNodes.Item(1).AppendChild($template.CreateTextNode("{msg}")) > $null
            $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier().Show($toast)
            '''
            subprocess.Popen(
                ["powershell", "-Command", ps_cmd],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception:
            pass

    # ── Settings ───────────────────────────────────────────────────────────
    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("设置 Settings")
        win.geometry("380x350+{}+{}".format(
            self.root.winfo_x() + 20, self.root.winfo_y() + 20
        ))
        win.configure(bg=THEME["bg"])
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.grab_set()

        tk.Label(win, text="⏱ 时间设置", font=THEME["font_title"],
                 fg=THEME["fg"], bg=THEME["bg"]).pack(pady=(15, 10))

        fields = [
            ("pomodoro", "专注时间 (分钟)", 25),
            ("short_break", "短休息 (分钟)", 5),
            ("long_break", "长休息 (分钟)", 15),
            ("long_break_interval", "长休息间隔 (次数)", 4),
        ]

        entries = {}
        for key, label, default in fields:
            frame = tk.Frame(win, bg=THEME["bg"])
            frame.pack(fill="x", padx=30, pady=4)

            tk.Label(frame, text=label, font=THEME["font_label"],
                     fg=THEME["fg"], bg=THEME["bg"]).pack(side="left")

            var = tk.StringVar(value=str(self.config.get(key, default)))
            ent = tk.Entry(frame, textvariable=var, width=6, font=THEME["font_label"],
                           bg=THEME["accent3"], fg="white", relief="flat",
                           justify="center", bd=0)
            ent.pack(side="right")
            entries[key] = var

        # Always on top toggle
        top_frame = tk.Frame(win, bg=THEME["bg"])
        top_frame.pack(fill="x", padx=30, pady=(10, 5))
        tk.Label(top_frame, text="窗口置顶", font=THEME["font_label"],
                 fg=THEME["fg"], bg=THEME["bg"]).pack(side="left")
        top_var = tk.BooleanVar(value=self.config.get("always_on_top", True))
        top_cb = tk.Checkbutton(top_frame, variable=top_var, bg=THEME["bg"],
                                activebackground=THEME["bg"], cursor="hand2",
                                selectcolor=THEME["accent2"])
        top_cb.pack(side="right")

        def save():
            try:
                for key, var in entries.items():
                    val = int(var.get())
                    if key == "long_break_interval":
                        val = max(1, val)
                    else:
                        val = max(1, min(120, val))
                    self.config[key] = val
                self.config["always_on_top"] = top_var.get()
                self.root.attributes("-topmost", self.config["always_on_top"])
                self.save_config()
                self.time_left = self._get_mode_duration()
                self.update_display()
                win.destroy()
            except ValueError:
                messagebox.showerror("错误", "请输入有效数字", parent=win)

        btn_frame = tk.Frame(win, bg=THEME["bg"])
        btn_frame.pack(pady=(20, 0))
        tk.Label(btn_frame, text="✔  保存", font=THEME["font_button"],
                 fg="white", bg=THEME["success"], cursor="hand2",
                 padx=25, pady=6).pack()
        btn_frame.winfo_children()[0].bind("<Button-1>", lambda e: save())

    # ── Window management ──────────────────────────────────────────────────
    def on_close(self):
        if self.state == "running":
            if not messagebox.askokcancel("退出", "计时器正在运行，确定要退出吗？"):
                return
        self.save_config()
        self.root.destroy()

    def __del__(self):
        self.save_config()


if __name__ == "__main__":
    PomodoroTimer()
