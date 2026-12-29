#!/usr/bin/python3
"""HEIC to JPEG converter and desktop launcher for Linux Mint / Caja."""
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading

MIME_TYPES = ("image/heif", "image/heic", "image/heif-sequence",
              "image/heic-sequence")
DESKTOP_ID = "heic-converter.desktop"


def desktop_exec_quote(value):
    """Quote an argument for a freedesktop Desktop Entry Exec field."""
    value = str(value).replace("%", "%%")
    for char in ('\\', '"', '`', '$'):
        # Backslash escaping for the Exec grammar, then the desktop string.
        value = value.replace(char, '\\' + char)
    return '"' + value.replace('\\', '\\\\') + '"'


def install():
    """Install only for the current user and associate HEIC/HEIF images."""
    home = Path.home()
    app = home / ".local/bin/heic-converter"
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    desktop = data / "applications" / DESKTOP_ID
    app.parent.mkdir(parents=True, exist_ok=True)
    desktop.parent.mkdir(parents=True, exist_ok=True)
    src = Path(__file__).resolve()
    if src != app.resolve():
        shutil.copyfile(src, app)
    app.chmod(0o755)
    desktop.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=HEIC to JPEG Converter\n"
        "Comment=Convert HEIC and HEIF photographs to JPEG\n"
        f"Exec={desktop_exec_quote(app)} %F\n"
        "Icon=image-x-generic\n"
        "Terminal=false\n"
        "Categories=Graphics;Photography;\n"
        f"MimeType={';'.join(MIME_TYPES)};\n"
        "StartupNotify=false\n",
        encoding="utf-8")
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(desktop.parent)],
                       check=False)
    registered = []
    if shutil.which("xdg-mime"):
        for mime in MIME_TYPES:
            result = subprocess.run(["xdg-mime", "default", DESKTOP_ID, mime],
                                    capture_output=True, text=True)
            check = subprocess.run(["xdg-mime", "query", "default", mime],
                                   capture_output=True, text=True)
            if result.returncode == 0 and check.stdout.strip() == DESKTOP_ID:
                registered.append(mime)
    print("Installed:", app)
    print("Desktop launcher:", desktop)
    if registered:
        print("Default association set for:", ", ".join(registered))
    if len(registered) != len(MIME_TYPES):
        print("If needed, select HEIC to JPEG Converter in Caja: "
              "right-click a HEIC file > Open With > Other Application.")
    print("You can now open the converter from the application menu.")


def copy_unique(source, desired):
    """Reserve a unique filename; never replace an existing image."""
    i = 0
    while True:
        candidate = desired if i == 0 else desired.with_name(
            f"{desired.stem}-{i}{desired.suffix}")
        try:
            handle = candidate.open("xb")
        except FileExistsError:
            i += 1
            continue
        try:
            with handle, source.open("rb") as original:
                shutil.copyfileobj(original, handle)
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate


def convert(source, quality=95, output_dir=None):
    source = Path(source).absolute()
    destination = Path(output_dir).absolute() if output_dir else source.parent
    if not source.is_file():
        raise FileNotFoundError(str(source))
    if not destination.is_dir():
        raise NotADirectoryError(str(destination))
    if not 0 <= quality <= 100:
        raise ValueError("JPEG quality must be 0–100.")
    with tempfile.TemporaryDirectory(prefix="heic-converter-") as folder:
        temp_output = Path(folder) / "image.jpg"
        result = subprocess.run(
            ["heif-convert", "-q", str(quality), str(source), str(temp_output)],
            capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError((result.stderr + "\n" + result.stdout).strip()
                               or f"heif-convert exited with {result.returncode}")
        images = sorted(p for p in Path(folder).iterdir()
                        if p.suffix.lower() in (".jpg", ".jpeg")
                        and p.is_file() and p.stat().st_size)
        if not images:
            raise RuntimeError((result.stderr + "\n" + result.stdout).strip()
                               or "No JPEG was produced.")
        outputs = []
        for index, image in enumerate(images, 1):
            suffix = "" if len(images) == 1 else f"-{index}"
            desired = destination / f"{source.stem}{suffix}.jpg"
            outputs.append(copy_unique(image, desired))
        return outputs


def gui(paths):
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError:
        sys.exit("Install the GUI dependency: sudo apt install python3-tk")
    root = tk.Tk()
    root.title("HEIC to JPEG Converter")
    root.geometry("620x400")
    root.minsize(500, 360)
    root.option_add("*Font", "TkDefaultFont")
    panel = ttk.Frame(root, padding=16)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(2, weight=1)

    ttk.Label(panel, text="HEIC to JPEG", font=("TkDefaultFont", 17, "bold")
              ).grid(row=0, column=0, sticky="w", pady=(0, 12))
    ttk.Label(panel, text="Photos to convert").grid(row=1, column=0, sticky="w")
    listing = ttk.Frame(panel)
    listing.grid(row=2, column=0, sticky="nsew", pady=(5, 5))
    listing.columnconfigure(0, weight=1)
    listing.rowconfigure(0, weight=1)
    files = tk.Listbox(listing, selectmode="extended", height=5)
    files.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(listing, command=files.yview)
    scroll.grid(row=0, column=1, sticky="ns")
    files.configure(yscrollcommand=scroll.set)

    def add(selected):
        present = set(files.get(0, "end"))
        for path in selected:
            path = str(Path(path).absolute())
            if path not in present:
                files.insert("end", path)
                present.add(path)

    def pick():
        add(filedialog.askopenfilenames(
            title="Select HEIC photographs",
            filetypes=[("HEIC / HEIF images", ("*.heic", "*.HEIC", "*.heif", "*.HEIF", "*.hif", "*.HIF")),
                       ("All files", "*")]))

    def remove():
        for index in reversed(files.curselection()):
            files.delete(index)

    edit = ttk.Frame(panel)
    edit.grid(row=3, column=0, sticky="ew", pady=(0, 10))
    add_button = ttk.Button(edit, text="Add photos…", command=pick)
    add_button.pack(side="left")
    remove_button = ttk.Button(edit, text="Remove selected", command=remove)
    remove_button.pack(side="left", padx=6)

    options = ttk.Frame(panel)
    options.grid(row=4, column=0, sticky="ew", pady=(0, 8))
    options.columnconfigure(1, weight=1)
    ttk.Label(options, text="JPEG quality").grid(row=0, column=0, sticky="w")
    quality = tk.IntVar(value=95)
    quality_control = ttk.Spinbox(options, from_=0, to=100,
                                 textvariable=quality, width=5)
    quality_control.grid(row=0, column=1, sticky="w", padx=8)
    ttk.Label(options, text="Save location").grid(row=1, column=0, sticky="w", pady=6)
    output_dir = tk.StringVar()
    output_entry = ttk.Entry(options, textvariable=output_dir)
    output_entry.grid(row=1, column=1, sticky="ew", padx=8)
    def pick_output():
        folder = filedialog.askdirectory(title="Choose output folder")
        if folder:
            output_dir.set(folder)
    browse = ttk.Button(options, text="Browse…", command=pick_output)
    browse.grid(row=1, column=2)
    ttk.Label(options, text="Leave blank to save beside each original."
              ).grid(row=2, column=1, sticky="w", padx=8)
    auto_open = tk.BooleanVar(value=True)
    open_check = ttk.Checkbutton(panel, text="Open the first JPEG when finished",
                                 variable=auto_open)
    open_check.grid(row=5, column=0, sticky="w")
    status = tk.StringVar(value="Ready. Original photos will not be changed.")
    ttk.Label(panel, textvariable=status, wraplength=550).grid(
        row=6, column=0, sticky="w", pady=(14, 5))
    actions = ttk.Frame(panel)
    actions.grid(row=7, column=0, sticky="ew")
    results = []
    busy = False
    messages = queue.Queue()

    def open_first():
        if results:
            try:
                subprocess.Popen(["xdg-open", str(results[0])],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except OSError as exc:
                messagebox.showerror("Could not open JPEG", str(exc))

    def controls(enabled):
        for widget in (convert_button, add_button, remove_button, quality_control,
                       output_entry, browse, open_check, files):
            widget.configure(state="normal" if enabled else "disabled")

    def poll():
        nonlocal busy
        while not messages.empty():
            msg = messages.get_nowait()
            if msg[0] == "progress":
                status.set(msg[1])
            elif msg[0] == "done":
                outputs, errors, should_open = msg[1:]
                results[:] = outputs
                busy = False
                controls(True)
                open_button.configure(state="normal" if outputs else "disabled")
                status.set(f"Saved {len(outputs)} JPEG(s)."
                           + (f" {len(errors)} photo(s) failed." if errors else ""))
                if errors:
                    messagebox.showwarning("Conversion results", "\n\n".join(errors))
                if outputs and should_open:
                    open_first()
                return
        root.after(100, poll)

    def start():
        nonlocal busy
        selected = files.get(0, "end")
        if not selected:
            messagebox.showinfo("Select photos", "Add one or more HEIC photos.")
            return
        if not shutil.which("heif-convert"):
            messagebox.showerror(
                "Missing converter",
                "Run: sudo apt install libheif-examples libheif-plugin-libde265")
            return
        try:
            q = quality.get()
            if not 0 <= q <= 100:
                raise ValueError()
        except (ValueError, tk.TclError):
            messagebox.showerror("Invalid quality", "Enter a quality from 0 to 100.")
            return
        destination = output_dir.get().strip() or None
        if destination and not Path(destination).is_dir():
            messagebox.showerror("Invalid folder", "Choose an existing output folder.")
            return
        should_open = auto_open.get()
        busy = True
        controls(False)
        open_button.configure(state="disabled")
        def worker():
            outputs, errors = [], []
            for index, path in enumerate(selected, 1):
                messages.put(("progress", f"Converting {index} of {len(selected)}: {Path(path).name}"))
                try:
                    outputs.extend(convert(path, q, destination))
                except Exception as exc:
                    errors.append(f"{Path(path).name}: {exc}")
            messages.put(("done", outputs, errors, should_open))
        threading.Thread(target=worker, daemon=True).start()
        root.after(100, poll)

    def close():
        if busy:
            messagebox.showinfo("Conversion in progress", "Please wait for conversion to finish.")
        else:
            root.destroy()

    convert_button = ttk.Button(actions, text="Convert to JPEG", command=start)
    convert_button.pack(side="left")
    open_button = ttk.Button(actions, text="Open JPEG", command=open_first, state="disabled")
    open_button.pack(side="left", padx=8)
    ttk.Button(actions, text="Close", command=close).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", close)
    add(paths)
    root.mainloop()


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install()
    elif sys.argv[1:] == ["--help"]:
        print("Usage: heic-converter.py [--install | PHOTO.heic ...]")
    else:
        gui(sys.argv[1:])
