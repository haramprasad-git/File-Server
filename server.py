#!/usr/bin/env python3
"""
File Server — share files over the internet with password protection.

Usage:
    python server.py -p PASSWORD -f FILE_OR_FOLDER [FILE_OR_FOLDER ...] [--port PORT]

Examples:
    python server.py -p secret123 -f ./my_notes.txt ./project_folder
    python server.py -p s3cure -f /home/user/Documents --port 9000
"""

import argparse
import io
import os
import secrets
import zipfile
from pathlib import Path

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

app = Flask(__name__)

# ----- Global config (populated by CLI args) -----
PASSWORD: str = ""
SHARED_ITEMS: list[dict] = []  # [{"name": str, "abs_path": Path, "is_dir": bool}, ...]


# ─── Helpers ──────────────────────────────────────────────────────────────────


def human_readable_size(size_bytes: int) -> str:
    """Convert bytes to a human-readable string."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}" if unit != "B" else f"{size_bytes} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def resolve_shared_path(rel_path: str) -> Path | None:
    """
    Given a relative path like 'my_folder/sub/file.txt', resolve it against the
    shared items and return the absolute path — or None if it doesn't map to
    anything shared (prevents path-traversal attacks).
    """
    parts = Path(rel_path).parts
    if not parts:
        return None

    root_name = parts[0]

    for item in SHARED_ITEMS:
        if item["name"] == root_name:
            target = item["abs_path"]
            # Walk remaining parts
            for p in parts[1:]:
                if p in ("..", "."):
                    return None  # block traversal
                target = target / p
            # Must exist and still be inside the shared root
            target = target.resolve()
            if not str(target).startswith(str(item["abs_path"].resolve())):
                return None
            if target.exists():
                return target
            return None

    return None


def list_directory(dir_path: Path, rel_prefix: str) -> list[dict]:
    """Return a sorted list of items inside a directory."""
    items = []
    try:
        entries = sorted(dir_path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
    except PermissionError:
        return items

    for entry in entries:
        rel_path = f"{rel_prefix}/{entry.name}" if rel_prefix else entry.name
        info = {
            "name": entry.name,
            "rel_path": rel_path,
            "is_dir": entry.is_dir(),
            "size": human_readable_size(entry.stat().st_size) if entry.is_file() else "",
        }
        items.append(info)
    return items


def build_breadcrumb(rel_path: str) -> list[dict]:
    """Build breadcrumb segments from a relative path."""
    parts = Path(rel_path).parts
    crumbs = []
    for i, part in enumerate(parts):
        crumbs.append({
            "name": part,
            "path": "/".join(parts[: i + 1]),
        })
    return crumbs


def create_zip_stream(folder_path: Path) -> io.BytesIO:
    """Create an in-memory ZIP of a folder."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(folder_path):
            for fname in files:
                abs_file = Path(root) / fname
                arc_name = abs_file.relative_to(folder_path.parent)
                try:
                    zf.write(abs_file, arc_name)
                except (PermissionError, OSError):
                    pass  # skip unreadable files
    buf.seek(0)
    return buf


# ─── Auth helpers ─────────────────────────────────────────────────────────────


def is_authenticated() -> bool:
    return session.get("authenticated", False)


# ─── Routes ───────────────────────────────────────────────────────────────────


@app.route("/")
def index():
    if is_authenticated():
        return redirect(url_for("browse"))
    return render_template("login.html", error=None)


@app.route("/login", methods=["POST"])
def login():
    password = request.form.get("password", "")
    if password == PASSWORD:
        session["authenticated"] = True
        return redirect(url_for("browse"))
    return render_template("login.html", error="Wrong password. Try again.")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/browse")
@app.route("/browse/<path:subpath>")
def browse(subpath: str = ""):
    if not is_authenticated():
        return redirect(url_for("index"))

    if not subpath:
        # Root listing — show all shared items
        items = []
        for shared in SHARED_ITEMS:
            items.append({
                "name": shared["name"],
                "rel_path": shared["name"],
                "is_dir": shared["is_dir"],
                "size": human_readable_size(shared["abs_path"].stat().st_size)
                        if not shared["is_dir"]
                        else "",
            })
        return render_template("browse.html", items=items, breadcrumb=[], current_path="")

    resolved = resolve_shared_path(subpath)
    if resolved is None:
        abort(404)

    if resolved.is_file():
        # If someone navigates to a file path, just download it
        return send_file(resolved, as_attachment=True)

    # It's a directory → list contents
    items = list_directory(resolved, subpath)
    breadcrumb = build_breadcrumb(subpath)
    return render_template("browse.html", items=items, breadcrumb=breadcrumb, current_path=subpath)


@app.route("/download/<path:subpath>")
def download(subpath: str):
    if not is_authenticated():
        return redirect(url_for("index"))

    resolved = resolve_shared_path(subpath)
    if resolved is None or not resolved.is_file():
        abort(404)

    return send_file(resolved, as_attachment=True)


@app.route("/download-folder/<path:subpath>")
def download_folder(subpath: str):
    if not is_authenticated():
        return redirect(url_for("index"))

    resolved = resolve_shared_path(subpath)
    if resolved is None or not resolved.is_dir():
        abort(404)

    zip_stream = create_zip_stream(resolved)
    zip_name = f"{resolved.name}.zip"
    return send_file(zip_stream, as_attachment=True, download_name=zip_name, mimetype="application/zip")


# ─── CLI & main ───────────────────────────────────────────────────────────────


def parse_args():
    parser = argparse.ArgumentParser(
        description="Share files over the internet with password protection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "-p", "--password",
        required=True,
        help="Password required to access the files.",
    )
    parser.add_argument(
        "-f", "--files",
        nargs="+",
        required=True,
        metavar="PATH",
        help="Files or folders to share.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port to run the server on (default: 8080).",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0).",
    )
    return parser.parse_args()


def main():
    global PASSWORD, SHARED_ITEMS

    args = parse_args()
    PASSWORD = args.password

    # Resolve shared paths
    for path_str in args.files:
        p = Path(path_str).resolve()
        if not p.exists():
            print(f"WARNING: '{path_str}' does not exist, skipping.")
            continue
        SHARED_ITEMS.append({
            "name": p.name,
            "abs_path": p,
            "is_dir": p.is_dir(),
        })

    if not SHARED_ITEMS:
        print("ERROR: No valid files or folders to share.")
        return

    # Check for duplicate names
    names = [item["name"] for item in SHARED_ITEMS]
    if len(names) != len(set(names)):
        print("WARNING: Some shared items have the same name. Only the first will be accessible.")

    app.secret_key = secrets.token_hex(32)

    print(f"\n{'='*50}")
    print(f"  File Server running on http://{args.host}:{args.port}")
    print(f"  Password: {'*' * len(PASSWORD)}")
    print(f"  Sharing {len(SHARED_ITEMS)} item(s):")
    for item in SHARED_ITEMS:
        icon = "📂" if item["is_dir"] else "📄"
        print(f"    {icon} {item['name']}  →  {item['abs_path']}")
    print(f"{'='*50}\n")

    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
