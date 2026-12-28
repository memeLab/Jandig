"""Local development server: `uv run jandig [-m|--migrate] [extra granian options]`.

Prepares a checkout (translations, MkDocs help site, and migrations when
-m/--migrate is given) and runs Granian with auto-reload. Granian only serves
the built docs at /docs; /static is served by Django straight from the app
folders, so no collectstatic is needed.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT_DIR / "src"
DOCS_BUILD_DIR = ROOT_DIR / "build"


def granian_args(extra_args):
    return [
        sys.executable,
        "-m",
        "granian",
        "--interface",
        "asginl",
        "--working-dir",
        str(SRC_DIR),
        "--reload",
        "--static-path-route",
        "/docs",
        "--static-path-mount",
        str(DOCS_BUILD_DIR),
        "--static-path-dir-to-file",
        "index.html",
        *extra_args,
        "config.asgi:app",
    ]


def run(*args, check=True):
    return subprocess.run([sys.executable, *args], cwd=ROOT_DIR, check=check)


def main():
    extra_args = sys.argv[1:]
    migrate_flags = {"-m", "--migrate"}
    if migrate_flags & set(extra_args):
        extra_args = [arg for arg in extra_args if arg not in migrate_flags]
        run("src/manage.py", "migrate", "--no-input")
    # Needs GNU gettext; without it the site still runs, only in English.
    messages = run(
        "src/manage.py",
        "compilemessages",
        "--ignore",
        ".venv",
        "--ignore",
        "cache",
        check=False,
    )
    if messages.returncode != 0:
        print(
            "WARNING: compilemessages failed (is gettext installed?); "
            "translations will be unavailable.",
            file=sys.stderr,
        )
    # docs_dir is "." in mkdocs.yml, which MkDocs only accepts when the config
    # path is relative, so build from the repo root like run.sh does.
    run("-m", "mkdocs", "build", "-q", "-f", "docs/mkdocs.yml")
    args = granian_args(extra_args)
    os.execv(args[0], args)
