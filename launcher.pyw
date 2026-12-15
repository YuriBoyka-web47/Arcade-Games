import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from library import command, scan
from engine import EngineSession
from preparation import fallback, PreparationError

BG, PANEL, FG, DIM, MINT = "#10141e", "#1c2332", "#f3f6fc", "#a5b3ca", "#65e5bc"
config = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "ArcadeGames" / "settings.json"


class Launcher:
    def __init__(self, root):
        self.root = root
        root.title("Arcade Games")
        root.geometry("880x540")
        root.minsize(680, 420)
        root.configure(bg=BG)
        root.option_add("*Font", "{Segoe UI} 11")
        self.child = None
        self.last_run = None
        self.preparation_run = None
        self.preparation = None
        self.chain_status = None
        self.play_args = None
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.options = {}
        try:
            data = json.loads(config.read_text(encoding="utf8"))
            self.options = {k: data[k] for k in ("folder", "engine") if isinstance(data.get(k), str)}
        except (OSError, ValueError, AttributeError):
            pass
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=24, pady=22)
        tk.Label(top, text="ARCADE  /  GAMES", font=("Segoe UI", 16, "bold"),
                 fg=MINT, bg=BG).pack(side="left")
        for name, action in [("Set engine", self.engine), ("Rescan", self.refresh),
                             ("Open folder", self.folder)]:
            self.button(top, name, action).pack(side="right", padx=3)
        self.status = tk.Label(root, bg=BG, fg=DIM, anchor="w", wraplength=620)
        self.status.pack(side="bottom", fill="x", padx=24, pady=18)
        body = tk.Frame(root, bg=BG)
        body.pack(expand=True, fill="both", padx=24)
        left = tk.Frame(body, bg=PANEL)
        left.pack(side="left", fill="both", expand=True)
        self.count = tk.Label(left, bg=PANEL, fg=DIM)
        self.count.pack(anchor="w", padx=16, pady=15)
        scroll = tk.Scrollbar(left)
        scroll.pack(side="right", fill="y")
        self.listing = tk.Listbox(left, bg=PANEL, fg=FG, selectbackground="#344960",
                                  selectforeground=MINT, activestyle="none", width=26,
                                  borderwidth=0, highlightthickness=0, exportselection=False,
                                  yscrollcommand=scroll.set)
        scroll.config(command=self.listing.yview)
        self.listing.pack(fill="both", expand=True, padx=12, pady=8)
        self.listing.bind("<<ListboxSelect>>", self.select)
        self.listing.bind("<Double-1>", self.play)
        self.listing.bind("<Return>", self.play)
        right = tk.Frame(body, bg=BG)
        right.pack(side="right", fill="both", expand=True, padx=24)
        tk.Label(right, text="NEO GEO    /    MVS", fg=MINT, bg=BG).pack(anchor="w", pady=(40, 12))
        self.title = tk.Label(right, bg=BG, fg=FG, font=("Segoe UI", 22, "bold"),
                              justify="left", wraplength=310)
        self.title.pack(anchor="w")
        self.detail = tk.Label(right, bg=BG, fg=DIM, wraplength=300, justify="left")
        self.detail.pack(anchor="w", pady=14)
        self.start = self.button(right, "Play offline", self.play, True)
        self.start.pack(anchor="w", pady=10)
        self.diagnostics = self.button(right, "Copy diagnostic summary", self.copy_diagnostics)
        self.diagnostics.config(state="disabled")
        self.diagnostics.pack(anchor="w", pady=3)
        self.log = self.button(right, "Open local log", self.open_log)
        self.log.config(state="disabled")
        self.log.pack(anchor="w", pady=3)
        self.refresh()

    def button(self, parent, name, action, primary=False):
        return tk.Button(parent, text=name, command=action, relief="flat", borderwidth=0,
                         bg=MINT if primary else PANEL, fg=BG if primary else FG,
                         activebackground="#9df2d6", activeforeground=BG, padx=14, pady=8)

    def save(self, key, path):
        if not path:
            return
        self.options[key] = path
        try:
            config.parent.mkdir(parents=True, exist_ok=True)
            config.write_text(json.dumps(self.options), encoding="utf8")
        except OSError as err:
            messagebox.showwarning("Settings not saved", str(err))
        self.refresh()

    def folder(self):
        self.save("folder", filedialog.askdirectory(title="Select your cartridge folder"))

    def engine(self):
        self.save("engine", filedialog.askopenfilename(title="Choose the trusted Neo Geo Launcher",
                  filetypes=[("Neo Geo Launcher", "neogeo-launcher.exe")]))

    def refresh(self):
        self.games = []
        folder = self.options.get("folder")
        try:
            if folder:
                self.games = scan(folder)
        except OSError as err:
            messagebox.showerror("Folder unavailable", str(err))
        self.listing.delete(0, "end")
        for game in self.games:
            self.listing.insert("end", "  " + game.title)
        self.count.config(text=f"Library   /   {len(self.games)} files")
        if self.games:
            self.listing.selection_set(0)
        self.select()
        if not self.child:
            self.status.config(text=self.options.get("engine") or "Set engine to select neogeo-launcher.exe")
        self.listing.focus_set()

    def select(self, event=None):
        choice = self.listing.curselection()
        self.game = self.games[choice[0]] if choice else None
        self.title.config(text=self.game.title if self.game else "Open a game folder")
        self.detail.config(text=self.game.path.name if self.game else "Choose a folder containing .zip or .neo cartridges.")
        self.start.config(state="normal" if self.game and not self.child else "disabled")

    def play(self, event=None):
        if self.child or not self.game:
            return
        if not self.options.get("engine"):
            self.engine()
            return
        try:
            args = command(self.options["engine"], self.game)
            self.child = EngineSession(args, config.parent / "logs", cwd=Path(args[0]).parent)
        except (OSError, ValueError) as err:
            messagebox.showerror("Cannot launch", str(err))
            return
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
                                           cwd=Path(self.play_args[0]).parent)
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
