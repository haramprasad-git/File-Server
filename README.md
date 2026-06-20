# File Server

Small Flask-based file server for sharing files and folders with a single password.

## Features

- Password-protected browse and download UI.
- Browse directories and download individual files.
- Download entire folders as a ZIP archive.
- Basic path-traversal protections and unreadable-file skipping.

## Requirements

- Python 3.8+
- See `requirements.txt` for dependencies.

## Quick start

1. Create and activate a virtual environment (recommended):

```bash
python -m venv .env
source .env/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the server, sharing one or more files/folders:

```bash
python server.py -p YOUR_PASSWORD -f /path/to/file /path/to/folder --port 8080
```

4. Open the printed URL (e.g. http://0.0.0.0:8080) and log in with the password.

## Usage examples

```bash
python server.py -p secret123 -f ./my_notes.txt ./project_folder
python server.py -p s3cure -f /home/user/Documents --port 9000
```

## How it works

- `server.py` builds a list of shared items from provided paths and starts a Flask app.
- The `/browse` UI shows shared roots; navigate into folders to list contents.
- File downloads use `send_file`; folders are streamed as in-memory ZIPs via `/download-folder/<path>`.

## Security notes

- Access is protected by a single password supplied with `-p`. This is intended for temporary or private sharing only.
- The app generates a random `app.secret_key` at startup; sessions are not persisted across restarts.
- The server will bind to the host you provide (default `0.0.0.0`). If exposing publicly, use HTTPS (reverse proxy) and stronger auth.
- The project includes basic path-traversal checks but review and test before public use.

## Developer notes

- Shared item names are taken from the filesystem name. Duplicate names may make items inaccessible via the UI.
- ZIP creation is in-memory; large folders may consume significant RAM. Consider streaming to disk for very large exports.
- Error handling and logging are minimal by design — improve for production.

## Extending

- Add TLS/HTTPS via a reverse proxy (nginx, Caddy).
- Replace password auth with token-based or OAuth authentication.
- Add per-link expiration, rate limiting, or signed download links.

## Files

- `server.py` — main application
- `requirements.txt` — dependencies
- `templates/` — UI templates (`login.html`, `browse.html`)

## Contributing

Contributions welcome. Open issues or PRs with improvements, security fixes, or features.

## License

Add a `LICENSE` file to declare a license for this project.
