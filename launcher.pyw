"""Arcade Games desktop frontend. Offline preview; no online service yet."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from library import command, scan
from engine import EngineSession
from preparation import fallback, PreparationError
from runtime_bundle import managed_present, resolve_runtime, clean_environment
from ui_model import (load_settings, save_settings, game_key, visible_games,
                      toggle_favorite, record_recent)

BG = "#10131e"
SIDEBAR = "#141927"
PANEL = "#1b2233"
RAISED = "#242e42"
LINE = "#303b50"
FG = "#f3f5ff"
DIM = "#a9b3c7"
ACCENT = "#b9f479"
INK = "#152015"
VIOLET = "#a69aff"
FONT = "Segoe UI"
config = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "ArcadeGames" / "settings.json"


class Launcher:
    def __init__(self, root):
        self.root = root
        root.title("Arcade Games")
        root.geometry("1160x740")
        root.minsize(1000, 680)
        root.configure(bg=BG)
        root.option_add("*Font", "{Segoe UI} 10")
        self.child = self.last_run = self.preparation_run = self.preparation = None
        self.chain_status = self.play_args = self.playing_game = None
        self.game = None
        self.games = []
        self.rows = {}
        self.view = "all"
        self.options = load_settings(config)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.configure_style()
        self.build()
        self.refresh()
        root.bind("<Control-f>", lambda event: self.search.focus_set())
        root.bind("<F5>", lambda event: self.refresh())

    def configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Games.Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=FG, borderwidth=0, relief="flat", rowheight=44,
                        bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL, focuscolor=ACCENT,
                        font=(FONT, 11))
        style.map("Games.Treeview", background=[("selected", "#344857")],
                  foreground=[("selected", ACCENT)])
        style.configure("Games.Treeview.Heading", background=RAISED, foreground=DIM,
                        font=(FONT, 9, "bold"), relief="flat", padding=(10, 8))
        style.map("Games.Treeview.Heading", background=[("active", RAISED)])
        style.configure("Arcade.Vertical.TScrollbar", troughcolor=PANEL,
                        background=RAISED, arrowcolor=DIM, bordercolor=LINE,
                        lightcolor=RAISED, darkcolor=RAISED, gripcount=0)

    def label(self, parent, text="", *, bg=BG, fg=FG, size=10, bold=False, **kw):
        return tk.Label(parent, text=text, background=bg, foreground=fg,
                        font=(FONT, size, "bold" if bold else "normal"), **kw)

    def button(self, parent, name, action, primary=False, **kw):
        return tk.Button(parent, text=name, command=action, relief="flat", borderwidth=0,
                         bg=ACCENT if primary else RAISED, fg=INK if primary else FG,
                         activebackground="#d8ffab" if primary else "#35415a",
                         activeforeground=INK if primary else FG, disabledforeground="#8390a8",
                         cursor="hand2", padx=14, pady=9, highlightthickness=1,
                         highlightbackground=LINE, highlightcolor=ACCENT,
                         font=(FONT, 10, "bold"), **kw)

    def build(self):
        # The sidebar and main content remain stable at the minimum window size.
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True)
        side = tk.Frame(frame, bg=SIDEBAR, width=188)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=19, pady=(24, 27))
        logo = tk.Canvas(brand, width=32, height=32, bg=SIDEBAR, highlightthickness=0)
        logo.pack(side="left")
        for x, y in [(2, 2), (17, 2), (2, 17)]:
            logo.create_rectangle(x, y, x + 11, y + 11, fill=ACCENT, outline="")
        logo.create_rectangle(17, 17, 28, 28, fill=VIOLET, outline="")
        self.label(brand, "ARCADE\nGAMES", size=13, bold=True, bg=SIDEBAR,
                   justify="left").pack(side="left", padx=(9, 0))
        self.label(side, "LIBRARY", bg=SIDEBAR, fg=DIM, size=9, bold=True).pack(anchor="w", padx=20, pady=(0, 9))
        self.nav = {}
        for key, name in (("all", "All games"), ("favorites", "Favorites"), ("recent", "Recently played")):
            b = self.button(side, name, lambda k=key: self.set_view(k), anchor="w")
            b.pack(fill="x", padx=12, pady=3)
            self.nav[key] = b
        tk.Frame(side, bg=LINE, height=1).pack(fill="x", padx=20, pady=21)
        self.label(side, "ONLINE PLAY", bg=SIDEBAR, fg=DIM, size=9, bold=True).pack(anchor="w", padx=20)
        self.label(side, "Not available yet", bg=SIDEBAR, fg=DIM).pack(anchor="w", padx=20, pady=(8, 0))
        self.button(side, "Settings", self.settings, anchor="w").pack(side="bottom", fill="x", padx=12, pady=18)

        main = tk.Frame(frame, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=24, pady=(24, 18))
        header = tk.Frame(main, bg=BG)
        header.pack(fill="x")
        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left", fill="x", expand=True)
        self.heading = self.label(titles, "Game library", size=22, bold=True, anchor="w")
        self.heading.pack(fill="x")
        self.count = self.label(titles, fg=DIM, anchor="w")
        self.count.pack(fill="x", pady=(3, 0))
        self.button(header, "Choose folder", self.folder, primary=True).pack(side="right", padx=(8, 0))
        self.button(header, "Rescan", self.refresh).pack(side="right")

        toolbar = tk.Frame(main, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        toolbar.pack(fill="x", pady=(22, 14))
        self.label(toolbar, "Search", bg=PANEL, fg=DIM, bold=True).pack(side="left", padx=(13, 9))
        self.query = tk.StringVar()
        self.search = tk.Entry(toolbar, textvariable=self.query, relief="flat", bd=0,
                               background=PANEL, foreground=FG, insertbackground=ACCENT,
                               selectbackground="#344857", highlightthickness=0, font=(FONT, 11))
        self.search.pack(side="left", fill="x", expand=True, ipady=11)
        self.button(toolbar, "Clear", lambda: self.query.set("")).pack(side="right", padx=5, pady=4)

        content = tk.Frame(main, bg=BG)
        content.columnconfigure(0, weight=3, minsize=260)
        content.columnconfigure(1, weight=2, minsize=300)
        content.rowconfigure(0, weight=1)
        list_panel = tk.Frame(content, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        list_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.listing = ttk.Treeview(list_panel, columns=("format",), show="tree headings",
                                   selectmode="browse", style="Games.Treeview")
        self.listing.heading("#0", text="GAME", anchor="w")
        self.listing.heading("format", text="FORMAT", anchor="w")
        self.listing.column("#0", width=260, minwidth=130, stretch=True)
        self.listing.column("format", width=78, minwidth=62, stretch=False)
        scroll = ttk.Scrollbar(list_panel, orient="vertical",
                               command=self.listing.yview, style="Arcade.Vertical.TScrollbar")
        self.listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<<TreeviewSelect>>", self.select)
        self.listing.bind("<Double-1>", self.double_click)
        self.listing.bind("<Return>", self.play)
        self.empty = self.label(list_panel, bg=PANEL, fg=DIM, anchor="w", justify="left",
                                wraplength=245, padx=15, pady=12)

        detail = tk.Frame(content, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        detail.grid(row=0, column=1, sticky="nsew")
        self.art = tk.Canvas(detail, bg="#222a40", height=122, highlightthickness=0)
        self.art.pack(fill="x", padx=13, pady=(13, 0))
        self.art.bind("<Configure>", lambda event: self.draw_cover())
        inner = tk.Frame(detail, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=15, pady=(14, 10))
        self.kind = self.label(inner, "NEO GEO RUNTIME", bg=PANEL, fg=ACCENT, size=9, bold=True)
        self.kind.pack(anchor="w")
        self.title = self.label(inner, "", bg=PANEL, size=19, bold=True,
                                justify="left", anchor="w", wraplength=265)
        self.title.pack(fill="x", pady=(8, 4))
        self.detail = self.label(inner, "", bg=PANEL, fg=DIM, size=10,
                                 justify="left", anchor="w", wraplength=265)
        self.detail.pack(fill="x")
        inner.bind("<Configure>", lambda e: (self.title.configure(wraplength=max(180, e.width-4)),
                                             self.detail.configure(wraplength=max(180, e.width-4))))
        actions = tk.Frame(inner, bg=PANEL)
        actions.pack(fill="x", pady=(16, 0))
        self.start = self.button(actions, "Play offline", self.play, primary=True)
        self.start.pack(fill="x")
        self.favorite = self.button(actions, "Add to favorites", self.favorite_game)
        self.favorite.pack(fill="x", pady=(7, 0))

        footer = tk.Frame(main, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        content.pack(fill="both", expand=True)
        self.status = self.label(footer, "", fg=DIM, anchor="w", justify="left", wraplength=440)
        self.status.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.diagnostics = self.button(footer, "Copy diagnostics", self.copy_diagnostics)
        self.diagnostics.pack(side="right", padx=(6, 0))
        self.log = self.button(footer, "Open log", self.open_log)
        self.log.pack(side="right")
        self.diagnostics.configure(state="disabled")
        self.log.configure(state="disabled")
        self.query.trace_add("write", lambda *_: self.render_games())

    def draw_cover(self):
        # Original geometric placeholder; no commercial game artwork is bundled.
        c = self.art
        if not c.winfo_exists():
            return
        w, h = max(c.winfo_width(), 2), max(c.winfo_height(), 2)
        c.delete("all")
        for i in range(-1, 6):
            x = w * .42 + i * 30
            c.create_polygon(x, 0, x + 23, 0, x - 55, h, x - 78, h,
                             fill=("#2e3955" if i % 2 else "#3b3f60"), outline="")
        c.create_rectangle(0, 0, 5, h, fill=ACCENT, outline="")
        initials = "AG"
        if self.game:
            parts = [p for p in self.game.title.split() if p[0].isalpha() and p.casefold() != "the"]
            initials = "".join(p[0].upper() for p in parts[:3]) or "AG"
        c.create_text(18, h * .48, text=initials, fill=FG, anchor="w",
                      font=(FONT, 34, "bold"))
        c.create_text(20, h - 15, text="ARCADE GAMES", fill=ACCENT, anchor="w",
                      font=(FONT, 9, "bold"))

    def persist(self):
        try:
            save_settings(config, self.options)
        except OSError as err:
            messagebox.showwarning("Settings not saved", str(err), parent=self.root)

    def save(self, key, path):
        if path:
            self.options[key] = path
            self.persist()
            self.refresh()

    def folder(self, parent=None):
        if self.child:
            messagebox.showinfo("Engine busy", "Close the game before changing folders.", parent=self.root)
            return
        self.save("folder", filedialog.askdirectory(title="Select your local cartridge folder",
                                                   parent=parent or self.root))

    def engine(self, parent=None):
        if managed_present():
            messagebox.showinfo("Integrated runtime", "Arcade Games manages the bundled runtime automatically.", parent=parent or self.root)
            return
        if self.child:
            messagebox.showinfo("Engine busy", "Close the game before changing engines.", parent=self.root)
            return
        self.save("engine", filedialog.askopenfilename(title="Choose a trusted Neo Geo runtime",
                  filetypes=[("Neo Geo runtime", "neogeo-launcher.exe")], parent=parent or self.root))

    def settings(self):
        dlg = tk.Toplevel(self.root, bg=BG)
        dlg.title("Arcade Games settings")
        dlg.transient(self.root)
        dlg.grab_set()
        area = tk.Frame(dlg, bg=BG)
        area.pack(fill="both", expand=True, padx=24, pady=20)
        area.columnconfigure(0, weight=1)
        self.label(area, "Settings", size=20, bold=True).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 20))

        self.label(area, "Cartridge folder", bold=True).grid(row=1, column=0, sticky="w")
        folder_text = tk.StringVar(value=self.options.get("folder") or "Not selected")
        folder_path = tk.Entry(area, textvariable=folder_text, readonlybackground=PANEL,
                               fg=FG, relief="flat", width=45, state="readonly")
        folder_path.grid(row=2, column=0, sticky="ew", padx=(0, 10), ipady=9)
        def choose_folder():
            self.folder(dlg)
            folder_text.set(self.options.get("folder") or "Not selected")
        self.button(area, "Browse…", choose_folder).grid(row=2, column=1, sticky="e")

        self.label(area, "Neo Geo runtime", bold=True).grid(
            row=3, column=0, sticky="w", pady=(22, 4))
        if managed_present():
            try:
                resolve_runtime()
                runtime_status = "Integrated — managed by Arcade Games"
            except (OSError, ValueError) as err:
                runtime_status = str(err)
            self.label(area, runtime_status, fg=DIM, wraplength=480,
                       justify="left").grid(row=4, column=0, columnspan=2, sticky="w")
        else:
            engine_text = tk.StringVar(value=self.options.get("engine") or "Not selected")
            engine_path = tk.Entry(area, textvariable=engine_text, readonlybackground=PANEL,
                                   fg=FG, relief="flat", width=45, state="readonly")
            engine_path.grid(row=4, column=0, sticky="ew", padx=(0, 10), ipady=9)
            def choose_engine():
                self.engine(dlg)
                engine_text.set(self.options.get("engine") or "Not selected")
            self.button(area, "Browse…", choose_engine).grid(row=4, column=1, sticky="e")
            self.label(area, "Development only — not needed in the final package.",
                       fg=DIM, wraplength=480, justify="left").grid(
                           row=5, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.button(area, "Done", dlg.destroy, primary=True).grid(
            row=6, column=1, sticky="se", pady=(25, 0))
        # Let Tk size rows using actual font metrics (including Windows DPI).
        # No fixed-height dialog that can crop controls.
        dlg.update_idletasks()
        dlg.minsize(dlg.winfo_reqwidth(), dlg.winfo_reqheight())
        dlg.geometry(f"{dlg.winfo_reqwidth()}x{dlg.winfo_reqheight()}")

    def set_view(self, key):
        self.view = key
        self.render_games()

    def refresh(self):
        self.games = []
        if self.options.get("folder"):
            try:
                self.games = scan(self.options["folder"])
            except OSError as err:
                messagebox.showerror("Folder unavailable", str(err), parent=self.root)
        self.render_games()
        if not self.child:
            try:
                resolve_runtime(self.options.get("engine", ""))
                status = ("Ready — integrated Neo Geo runtime" if managed_present()
                          else "Ready for offline play")
            except (OSError, ValueError) as err:
                status = str(err)
            self.status.config(text=status)

    def render_games(self):
        previous = game_key(self.game) if self.game else None
        games = visible_games(self.games, self.options, self.view, self.query.get())
        existing = self.listing.get_children()
        if existing:
            self.listing.delete(*existing)
        self.rows = {}
        favorites = set(self.options["favorites"])
        selected = None
        for i, game in enumerate(games):
            row = f"game{i}"
            self.rows[row] = game
            mark = "★  " if game_key(game) in favorites else "    "
            self.listing.insert("", "end", iid=row, text=mark + game.title,
                                values=(game.path.suffix[1:].upper(),))
            if game_key(game) == previous:
                selected = row
        self.heading.configure(text={"all": "Game library", "favorites": "Favorites",
                                     "recent": "Recently played"}[self.view])
        for key, button in self.nav.items():
            button.configure(bg="#344857" if key == self.view else RAISED,
                             fg=ACCENT if key == self.view else FG)
        self.count.configure(text=f"{len(games)} of {len(self.games)} local cartridge files")
        if not games:
            msg = ("Add a folder containing your own cartridge files." if not self.games
                   else "No games match this view or search.")
            self.empty.configure(text=msg)
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.empty.place_forget()
            row = selected or "game0"
            self.listing.selection_set(row)
            self.listing.focus(row)
            self.listing.see(row)
        self.select()

    def select(self, event=None):
        choice = self.listing.selection()
        self.game = self.rows.get(choice[0]) if choice else None
        self.title.configure(text=self.game.title if self.game else "Select a game")
        self.detail.configure(text=self.game.path.name if self.game else "Browse your local library.")
        self.kind.configure(text="ARCADE MODE (MVS)" if self.game else "LOCAL LIBRARY")
        self.start.configure(state="normal" if self.game and not self.child else "disabled")
        favorite = self.game and game_key(self.game) in self.options["favorites"]
        self.favorite.configure(text="Remove favorite" if favorite else "Add to favorites",
                                state="normal" if self.game else "disabled")
        self.draw_cover()

    def double_click(self, event):
        row = self.listing.identify_row(event.y)
        if row in self.rows:
            self.listing.selection_set(row)
            self.select()
            self.play()

    def favorite_game(self):
        if not self.game:
            return
        try:
            toggle_favorite(self.options, self.game)
        except ValueError as err:
            messagebox.showinfo("Favorites", str(err), parent=self.root)
            return
        self.persist()
        self.render_games()

    def play(self, event=None):
        if self.child or not self.game:
            return
        if not managed_present() and not self.options.get("engine"):
            self.engine()
            return
        try:
            engine = resolve_runtime(self.options.get("engine", ""))
            args = command(engine, self.game)
            self.child = EngineSession(args, config.parent / "logs", cwd=Path(args[0]).parent,
                                       env=clean_environment())
        except (OSError, ValueError) as err:
            messagebox.showerror("Cannot launch", str(err))
            return
        self.playing_game = self.game
        self.last_run = None
        self.preparation_run = None
        self.preparation = None
        self.chain_status = None
        self.play_args = args
        self.diagnostics.config(state="disabled")
        self.log.config(state="disabled")
        self.select()
        self.status.config(text="Engine running. First launch may take several minutes to translate.")
        self.poll()

    def poll(self):
        result = self.child.poll()
        if result is None:
            self.root.after(400, self.poll)
            return
        self.child = None
        if result.phase == "preparation":
            self.preparation_run = result
            if result.code != 0 or result.capture_incomplete:
                self.chain_status = "Automatic preparation did not complete."
                self.finish(result, "Automatic preparation failed or output capture was incomplete. "
                            "Review the local log.")
                return
            try:
                self.preparation.verify()
                self.child = EngineSession(self.play_args, config.parent / "logs",
                                           cwd=Path(self.play_args[0]).parent,
                                           env=clean_environment())
            except (OSError, ValueError) as err:
                self.chain_status = "Prepared game could not be verified or restarted."
                self.finish(result, f"Cannot start prepared game: {err}")
                return
            self.chain_status = "Automatic preparation completed; game launch retried."
            self.status.config(text="Preparation complete. Starting game…")
            self.root.after(400, self.poll)
            return

        if self.preparation is None:
            try:
                plan = fallback(self.play_args, result)
                if plan:
                    plan.claim()
                    try:
                        self.child = EngineSession(
                            plan.args, config.parent / "logs",
                            cwd=Path(self.play_args[0]).parent, env=plan.env,
                            phase="preparation")
                    except OSError:
                        plan.release_unstarted()
                        raise
                    self.preparation = plan
                    self.status.config(text="Preparing game automatically. This may take several minutes. "
                                       "Keep other engine instances closed.")
                    self.root.after(400, self.poll)
                    return
            except (OSError, PreparationError) as err:
                self.chain_status = "Automatic preparation blocked before translation."
                self.finish(result, f"Automatic preparation blocked: {err}")
                return
        # At most one automatic preparation and one game retry per click.
        self.finish(result, result.status)

    def finish(self, result, status):
        self.last_run = result
        if result.phase == "game" and result.code in (0, 10) and self.playing_game:
            record_recent(self.options, self.playing_game)
            self.persist()
            self.render_games()
        self.playing_game = None
        self.select()
        self.diagnostics.config(state="normal")
        self.log.config(state="normal" if result.log_path else "disabled")
        self.status.config(text=status + (" Local log unavailable." if result.log_error else ""))

    def copy_diagnostics(self):
        if self.last_run:
            # Do not expose arbitrary exception messages, paths, or raw logs.
            sections = []
            if self.chain_status:
                sections.append(self.chain_status)
            if self.preparation_run and self.preparation_run is not self.last_run:
                sections.append(self.preparation_run.summary())
            sections.append(self.last_run.summary())
            self.root.clipboard_clear()
            self.root.clipboard_append("\n\n".join(sections))
            self.status.config(text="Diagnostic summary copied (no raw output or paths).")

    def open_log(self):
        if self.last_run and self.last_run.log_path:
            try:
                # Only open a file created in this session; never execute engine output.
                os.startfile(str(self.last_run.log_path))
            except (OSError, AttributeError) as err:
                messagebox.showerror("Cannot open log", str(err))

    def close(self):
        if self.child:
            messagebox.showinfo("Engine busy", "Wait for preparation to finish or close the game first so the launcher can save diagnostics.")
            return
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Launcher(window)
    window.mainloop()
