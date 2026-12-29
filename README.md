# HEIC to JPEG Converter for Linux

A small desktop application for converting HEIC and HEIF photographs to JPEG.
Built for Linux Mint MATE and its Caja file manager, using Python's Tkinter GUI
and the open-source `heif-convert` utility from libheif.

The idea is simple: associate HEIC files with the converter once, then
double-click a photo whenever you need a JPEG. No need to remember terminal
commands.

## Features

- Convert a single photo or a batch of photos.
- Adjustable JPEG quality (0–100); defaults to 95.
- Save alongside the source photo or choose a different output directory.
- Optionally open the first resulting JPEG in your default image viewer.
- Preserve the original photos and never overwrite existing JPEGs.
  If `photo.jpg` exists, the next result is saved as `photo-1.jpg`, and so on.
- Convert locally, without uploading your photos to a web service.
- Install a user-level desktop launcher and HEIC/HEIF file associations.
- Uninstall without deleting your photos or removing shared system packages.

## Requirements and compatibility

Developed for Linux Mint 22.x. The application uses Python Tkinter, libheif and 
standard freedesktop.org desktop integration, and is expected to work with MATE, 
Cinnamon, XFCE, KDE Plasma, GNOME and other compatible Linux desktop environments. 
Compatibility reports from users of other distributions and desktop environments 
are welcome.

You need:

- Python 3.8 or later (the system Python on Linux Mint 22.x is suitable).
- Tkinter.
- `heif-convert` and a compatible HEIC decoder.
- `xdg-utils` for desktop file associations and opening the JPEG.
- `desktop-file-utils` for refreshing the desktop application database.

### Install dependencies

On Linux Mint 22.x or Ubuntu 24.04:

```bash
sudo apt update
sudo apt install python3 python3-tk libheif-examples libheif-plugin-libde265 xdg-utils desktop-file-utils
```

Other Linux distributions may package libheif, its decoder plugins and Tkinter
differently. Use your distribution's equivalent packages.

## Install

1. Download this repository (GitHub **Code → Download ZIP**) or clone it.
2. Extract it if necessary and open a terminal in the repository directory.
3. Run:

   ```bash
   /usr/bin/python3 heic-converter.py --install
   ```

Do **not** use `sudo` for the application installer. It installs only for the
current user, copying the executable to:

```text
~/.local/bin/heic-converter
```

It also writes a desktop launcher in:

```text
~/.local/share/applications/heic-converter.desktop
```

If `XDG_DATA_HOME` is set, the launcher uses that data directory instead.
**The installer sets the converter as the default application for HEIC/HEIF
image MIME types**, replacing the previous preference for those types.

The application should appear as **HEIC to JPEG Converter** in your application
menu (usually under Graphics).

## Usage

### Open from the file manager

Double-click a HEIC or HEIF photo in Caja. The converter should open with
the selected photo in its list.

If your file manager has not picked up the new association:

1. Right-click a HEIC image.
2. Choose **Open With → Other Application**.
3. Select **HEIC to JPEG Converter**.
4. Make it the default or remember the association, if desired.

If the converter is absent from the application list, use the custom command
field with the absolute path to `~/.local/bin/heic-converter` (expand
`~` to your home directory if necessary).

### Convert photographs

1. Add one or more HEIC/HEIF photos if they are not already listed.
2. Set the JPEG quality (95 is a good starting point).
3. Leave the save location blank to use each photo's existing directory, or
   browse to an output folder.
4. Optionally leave **Open the first JPEG when finished** checked.
5. Click **Convert to JPEG**.

Alternatively, start the program from the application menu, or run it from
the terminal with one or more filenames:

```bash
~/.local/bin/heic-converter "photo one.heic" "photo two.heic"
```

### Try it without installing

You can run the GUI from the repository without changing file associations:

```bash
/usr/bin/python3 heic-converter.py
```

You can also supply photo paths:

```bash
/usr/bin/python3 heic-converter.py "/path/to/photo.heic"
```

## Troubleshooting

### Unsupported codec

If you receive an error like:

```text
Could not decode image: 0: Unsupported feature: Unsupported codec
```

The HEIF container is recognizable, but its image codec may be unavailable.
For ordinary HEIC photographs encoded with HEVC/H.265, install the libde265
plugin on the target distribution:

```bash
sudo apt install libheif-plugin-libde265
```

Then retry the conversion. Other codecs or damaged files may require a
different decoder or an updated version of libheif.

For diagnostics, run:

```bash
heif-info "photo.heic"
dpkg -l | grep -E 'libheif|libde265'
```

You can also test the converter directly:

```bash
heif-convert -q 95 "photo.heic" "photo.jpg"
```

Use a fresh output filename for this diagnostic command: unlike the GUI,
directly running `heif-convert` may not protect an existing destination file.

### The GUI is missing or will not start

Install the Tkinter package and ensure that you are running from a graphical
Linux desktop session:

```bash
sudo apt install python3-tk
/usr/bin/python3 heic-converter.py
```

Using the system Python is recommended, rather than an unrelated virtual
environment or Conda interpreter.

### Double-clicking opens another program

Check the MIME association:

```bash
xdg-mime query default image/heif
xdg-mime query default image/heic
```

The expected desktop ID is `heic-converter.desktop`. Re-run the installer or
choose the converter using your file manager's Open With dialog. You may need
to restart the file manager to refresh its application list.

If you prefer to keep another program as the default viewer, select it as the
default again and use **Open With → HEIC to JPEG Converter** whenever needed.

## Uninstall

From this repository directory, preview the changes if desired:

```bash
/usr/bin/python3 uninstall.py --dry-run
```

Then uninstall:

```bash
/usr/bin/python3 uninstall.py
```

Do not use `sudo`.

The uninstaller removes the installed program and desktop launcher, clears
references to this application's desktop ID from the current user's common
MIME association files, and refreshes the desktop database if available.
It creates numbered backups of any association files it changes, preserves
other applications' entries, and skips unexpected installed files instead
of deleting them blindly.

The original installer does not record the previous default viewer. It is
therefore not possible to reliably restore that preference automatically.
After uninstalling, Linux may select another available application, or you
can choose your preferred HEIC viewer using **Open With**.

The uninstaller does not remove the repository, your original or converted
photographs, or shared system packages such as libheif and Tkinter.

## Limitations

- JPEG is lossy. Keep your original HEIC files if maximum quality matters.
- JPEG does not support transparency, and this application does not promise
  to preserve HDR, EXIF, GPS, color profiles or other metadata.
- This is a still-image converter, not a video or HEIF animation editor.
- Actual decoding depends on the installed version of libheif and its plugins.
- The application has no built-in image preview; it opens the converted JPEG
  in your usual viewer.
- The automated tests simulate the decoder; they do not verify a real HEIC
  decoder, rendering quality or GUI behavior on every desktop.

## Development and testing

No Python packages from PyPI are needed.

Run the automated tests from the project root:

```bash
python3 -m unittest discover -s tests -v
```

The tests use a temporary directory and a simulated decoder. They cover
filename collisions, preservation of originals, error handling, installation,
uninstallation and association cleanup. They do not modify your real desktop
preferences.

A GitHub Actions workflow runs these tests on Linux after pushes and pull
requests.

For a real-world smoke test, install the system dependencies above, use a
non-sensitive HEIC photograph, and verify that conversion works both from the
GUI and by double-clicking the photo. You can then test the uninstaller with
`--dry-run` before executing it.

Bug reports, improvements and compatibility reports from other desktop
environments are welcome. When reporting a bug, include your distribution,
desktop environment, Python and libheif versions, and relevant error messages.
Avoid attaching personal or confidential photos to public issues.

## License

MIT — see [LICENSE](LICENSE).

This project calls libheif as an external system utility. The external
dependencies retain their own licenses and are not distributed in this
repository.
