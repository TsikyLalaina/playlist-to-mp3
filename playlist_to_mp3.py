#!/usr/bin/env python3
"""Download a YouTube playlist (or single video) and convert every track to MP3.

Usage:
    python playlist_to_mp3.py                 # open the GUI
    python playlist_to_mp3.py URL [-o DIR] [-b 192]   # command-line mode

Requires: yt-dlp (pip) and ffmpeg (on PATH).
"""

from __future__ import annotations

import argparse
import queue
import shutil
import sys
import threading
from pathlib import Path

import yt_dlp

DEFAULT_OUTPUT = Path.home() / "Music" / "YouTube"
BITRATES = ["128", "192", "256", "320"]


class Cancelled(Exception):
    pass


def build_options(output_dir: Path, bitrate: str, progress_hook, logger=None,
                  cancel_event: threading.Event | None = None) -> dict:
    def hook(d):
        if cancel_event is not None and cancel_event.is_set():
            raise Cancelled("Download cancelled")
        progress_hook(d)

    return {
        "format": "bestaudio/best",
        "js_runtimes": {"deno": {}, "node": {}},  # YouTube needs a JS runtime; use whichever is installed
        # Playlist -> "<Playlist>/01 - Title.mp3"; single video -> "Singles/Title.mp3"
        "outtmpl": str(output_dir / "%(playlist_title|Singles)s"
                       / "%(playlist_index&{:02d} - |)s%(title)s.%(ext)s"),
        "ignoreerrors": True,            # skip private/removed videos instead of aborting
        "download_archive": str(output_dir / ".downloaded.txt"),  # skip already-done tracks on re-run
        "writethumbnail": True,               # embedded as MP3 cover art, then deleted
        "allow_playlist_files": False,        # no stray playlist-level thumbnail/info files
        "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": bitrate},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail"},
        ],
        "progress_hooks": [hook],
        "logger": logger,
        "noprogress": True,
        "quiet": logger is None,
    }


def check_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


# ---------------------------------------------------------------- CLI ---------

def run_cli(args) -> int:
    if not check_ffmpeg():
        print("Error: ffmpeg not found. Install it with: brew install ffmpeg", file=sys.stderr)
        return 1
    out = Path(args.output).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    def progress(d):
        name = Path(d.get("filename", "")).name
        if d["status"] == "downloading":
            pct = d.get("_percent_str", "").strip()
            print(f"\r  {pct:>7}  {name[:70]}", end="", flush=True)
        elif d["status"] == "finished":
            print(f"\r  done     {name[:70]}  -> converting to mp3")

    with yt_dlp.YoutubeDL(build_options(out, args.bitrate, progress)) as ydl:
        retcode = ydl.download([args.url])
    if retcode:
        print(f"\nFinished with some errors (see above). Files are in: {out}")
    else:
        print(f"\nFinished. Files are in: {out}")
    return retcode


# ---------------------------------------------------------------- GUI ---------

class YdlLogger:
    """Sends yt-dlp messages to the window's log box, and mirrors them to the terminal."""

    def __init__(self, q: queue.Queue):
        self.q = q

    def _emit(self, msg: str):
        self.q.put(("log", msg))
        print(msg, flush=True)

    def debug(self, msg):
        if not msg.startswith("[debug]"):
            self._emit(msg)

    def info(self, msg):
        self._emit(msg)

    def warning(self, msg):
        self._emit("WARNING: " + msg)

    def error(self, msg):
        self._emit(msg)


def run_gui() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Playlist → MP3")
    root.geometry("720x480")
    root.minsize(560, 380)

    q: queue.Queue = queue.Queue()
    cancel_event = threading.Event()
    state = {"worker": None, "done": 0}

    url_var = tk.StringVar()
    dir_var = tk.StringVar(value=str(DEFAULT_OUTPUT))
    rate_var = tk.StringVar(value="192")
    status_var = tk.StringVar(value="Paste a YouTube playlist or video URL.")

    frm = ttk.Frame(root, padding=12)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text="URL").grid(row=0, column=0, sticky="w")
    url_entry = ttk.Entry(frm, textvariable=url_var)
    url_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)
    url_entry.focus()

    ttk.Label(frm, text="Save to").grid(row=1, column=0, sticky="w")
    ttk.Entry(frm, textvariable=dir_var).grid(row=1, column=1, sticky="ew", pady=4)

    def browse():
        d = filedialog.askdirectory(initialdir=dir_var.get() or str(Path.home()))
        if d:
            dir_var.set(d)

    ttk.Button(frm, text="Browse…", command=browse).grid(row=1, column=2, padx=(6, 0))

    ttk.Label(frm, text="Quality").grid(row=2, column=0, sticky="w")
    ttk.Combobox(frm, textvariable=rate_var, values=BITRATES, width=8,
                 state="readonly").grid(row=2, column=1, sticky="w", pady=4)

    btns = ttk.Frame(frm)
    btns.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 4))
    start_btn = ttk.Button(btns, text="Download MP3s")
    start_btn.pack(side="left")
    cancel_btn = ttk.Button(btns, text="Cancel", state="disabled")
    cancel_btn.pack(side="left", padx=6)
    open_btn = ttk.Button(btns, text="Open folder")
    open_btn.pack(side="right")

    bar = ttk.Progressbar(frm, mode="determinate", maximum=100)
    bar.grid(row=4, column=0, columnspan=3, sticky="ew", pady=4)
    ttk.Label(frm, textvariable=status_var).grid(row=5, column=0, columnspan=3, sticky="w")

    log = tk.Text(frm, height=12, wrap="word", state="disabled")
    log.grid(row=6, column=0, columnspan=3, sticky="nsew", pady=(6, 0))
    frm.rowconfigure(6, weight=1)

    def append_log(msg: str):
        log.configure(state="normal")
        log.insert("end", msg + "\n")
        log.see("end")
        log.configure(state="disabled")

    def progress(d):
        info = d.get("info_dict", {})
        idx, total = info.get("playlist_index"), info.get("n_entries")
        prefix = f"[{idx}/{total}] " if idx and total else ""
        title = info.get("title") or Path(d.get("filename", "")).stem
        if d["status"] == "downloading":
            got = d.get("downloaded_bytes") or 0
            tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            pct = got * 100 / tot if tot else 0
            q.put(("progress", pct, f"{prefix}Downloading: {title}"))
        elif d["status"] == "finished":
            q.put(("progress", 100, f"{prefix}Converting to MP3: {title}"))

    def worker(url: str, out: Path, bitrate: str):
        try:
            out.mkdir(parents=True, exist_ok=True)
            opts = build_options(out, bitrate, progress, YdlLogger(q), cancel_event)
            with yt_dlp.YoutubeDL(opts) as ydl:
                retcode = ydl.download([url])
            if retcode:
                q.put(("done", "Finished with some errors (see log). MP3s saved in " + str(out)))
            else:
                q.put(("done", "Finished! MP3s saved in " + str(out)))
        except Cancelled:
            q.put(("done", "Cancelled."))
        except Exception as e:  # noqa: BLE001 - surface any error to the user
            q.put(("done", f"Error: {e}"))

    def start():
        url = url_var.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Paste a YouTube playlist or video URL first.")
            return
        if not check_ffmpeg():
            messagebox.showerror("ffmpeg missing",
                                 "ffmpeg is required to convert to MP3.\nInstall it with: brew install ffmpeg")
            return
        cancel_event.clear()
        start_btn.configure(state="disabled")
        cancel_btn.configure(state="normal")
        bar["value"] = 0
        append_log(f"--- Starting: {url}")
        status_var.set("Fetching playlist info…")
        t = threading.Thread(target=worker,
                             args=(url, Path(dir_var.get()).expanduser(), rate_var.get()),
                             daemon=True)
        state["worker"] = t
        t.start()

    def cancel():
        cancel_event.set()
        status_var.set("Cancelling after the current step…")
        cancel_btn.configure(state="disabled")

    def open_folder():
        import subprocess
        p = Path(dir_var.get()).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        opener = {"darwin": "open", "win32": "explorer"}.get(sys.platform, "xdg-open")
        subprocess.Popen([opener, str(p)])

    start_btn.configure(command=start)
    cancel_btn.configure(command=cancel)
    open_btn.configure(command=open_folder)
    url_entry.bind("<Return>", lambda _e: start())

    def poll():
        try:
            while True:
                msg = q.get_nowait()
                kind = msg[0]
                if kind == "log":
                    append_log(msg[1])
                elif kind == "progress":
                    bar["value"] = msg[1]
                    status_var.set(msg[2])
                elif kind == "done":
                    append_log(msg[1])
                    status_var.set(msg[1])
                    start_btn.configure(state="normal")
                    cancel_btn.configure(state="disabled")
        except queue.Empty:
            pass
        root.after(100, poll)

    poll()
    root.mainloop()


def main() -> int:
    p = argparse.ArgumentParser(description="Download a YouTube playlist as MP3 files.")
    p.add_argument("url", nargs="?", help="playlist or video URL (omit to open the GUI)")
    p.add_argument("-o", "--output", default=str(DEFAULT_OUTPUT), help="output folder")
    p.add_argument("-b", "--bitrate", default="192", choices=BITRATES, help="MP3 bitrate (kbps)")
    args = p.parse_args()
    if args.url:
        return run_cli(args)
    run_gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
