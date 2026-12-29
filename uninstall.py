#!/usr/bin/python3
"""Remove the current user's HEIC to JPEG Converter installation."""
import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

DESKTOP_ID = "heic-converter.desktop"
SECTIONS = {"Default Applications", "Added Associations", "Removed Associations"}


def clean_associations(text):
    """Remove exactly our desktop ID, leaving other entries and comments intact."""
    section = None
    output = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        stripped = body.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
        if (section not in SECTIONS or stripped.startswith(("#", ";"))
                or "=" not in body):
            output.append(line)
            continue
        key, value = body.split("=", 1)
        if "/" not in key or not any(
                token.strip() == DESKTOP_ID for token in value.split(";")):
            output.append(line)
            continue
        remaining = [token for token in value.split(";")
                     if token.strip() and token.strip() != DESKTOP_ID]
        if remaining:
            output.append(key + "=" + ";".join(remaining)
                          + (";" if value.endswith(";") else "") + ending)
        # If no applications remain, remove the line so the next available
        # default can be selected by desktop MIME resolution.
    return "".join(output)


def association_paths(config_home, data_home):
    """Return existing user MIME lists, including desktop-specific variants."""
    paths = set()
    for directory in (config_home, data_home / "applications"):
        paths.add(directory / "mimeapps.list")
        paths.update(directory.glob("*-mimeapps.list"))
    paths.add(data_home / "applications" / "defaults.list")
    return sorted(paths)


def backup_file(path, contents):
    """Save a private, uniquely named backup without overwriting another backup."""
    base = path.with_name(path.name + ".heic-converter.bak")
    number = 0
    while True:
        backup = base if number == 0 else base.with_name(f"{base.name}.{number}")
        try:
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            number += 1
            continue
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(contents)
        except Exception:
            backup.unlink(missing_ok=True)
            raise
        return backup


def update_association_file(path, dry_run=False):
    if path.is_symlink():
        raise ValueError("symbolic link; edit the target manually if necessary")
    if not path.exists():
        return False
    if not path.is_file():
        raise ValueError("not a regular file")
    old = path.read_bytes()
    cleaned = clean_associations(old.decode("utf-8")).encode("utf-8")
    if cleaned == old:
        return False
    if dry_run:
        print(f"Would remove {DESKTOP_ID} references from {path}")
        return True
    mode = stat.S_IMODE(path.stat().st_mode)
    backup = backup_file(path, old)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".heic-uninstall-",
                                         delete=False) as handle:
            temp_path = Path(handle.name)
            os.fchmod(handle.fileno(), mode)
            handle.write(cleaned)
            handle.flush()
            os.fsync(handle.fileno())
        if path.is_symlink() or path.read_bytes() != old:
            raise RuntimeError("file changed during uninstall; no replacement made")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    print(f"Updated {path}")
    print(f"  Backup: {backup}")
    return True


def check_installed_file(path, markers):
    """Refuse to delete unexpected files, directories, or symbolic links."""
    if path.is_symlink():
        raise ValueError(f"Refusing to remove symbolic link: {path}")
    if not path.exists():
        return False
    if not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    content = path.read_text(encoding="utf-8")
    if not all(marker in content for marker in markers):
        raise ValueError(f"File does not look like this converter: {path}")
    return True


def uninstall(home, config_home, data_home, dry_run=False):
    app = home / ".local" / "bin" / "heic-converter"
    launcher = data_home / "applications" / DESKTOP_ID

    # Check both before touching either file or any associations.
    try:
        remove_app = check_installed_file(
            app, ('HEIC to JPEG converter and desktop launcher',
                  'DESKTOP_ID = "heic-converter.desktop"', 'def install():'))
        remove_launcher = check_installed_file(
            launcher, ("[Desktop Entry]", "Name=HEIC to JPEG Converter",
                       "MimeType=image/heif;image/heic;", "heic-converter"))
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Uninstall stopped: {error}", file=sys.stderr)
        return 1

    errors = []
    changed = False
    for path in association_paths(config_home, data_home):
        try:
            changed = update_association_file(path, dry_run) or changed
        except (OSError, UnicodeError, ValueError, RuntimeError) as error:
            errors.append(f"{path}: {error}")

    for path, exists in ((launcher, remove_launcher), (app, remove_app)):
        if not exists:
            continue
        try:
            if dry_run:
                print(f"Would remove {path}")
            else:
                path.unlink()
                print(f"Removed {path}")
            changed = True
        except OSError as error:
            errors.append(f"{path}: {error}")

    desktop_dir = data_home / "applications"
    if not dry_run and changed and desktop_dir.is_dir():
        if shutil.which("update-desktop-database"):
            try:
                result = subprocess.run(
                    ["update-desktop-database", str(desktop_dir)],
                    capture_output=True, text=True)
                if result.returncode:
                    errors.append(result.stderr.strip() or "Desktop database update failed")
            except OSError as error:
                errors.append(str(error))

    for error in errors:
        print(f"Warning: {error}", file=sys.stderr)
    if not changed:
        print("No matching installation or association entries found.")
    elif dry_run:
        print("Dry run complete; no files changed.")
    else:
        print("Uninstall complete." if not errors else "Uninstall completed with warnings.")
        print("Choose your preferred HEIC viewer in Open With if needed.")
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="preview changes without modifying files")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.exit(1, "Run as your regular desktop user, not with sudo.\n")
    home = Path.home()
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    data_home = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    return uninstall(home, config_home, data_home, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
