"""Local development server: `uv run jandig-dev [extra granian options]`.

Builds the MkDocs help site and runs Granian with auto-reload. Granian only
serves the built docs at /docs; it does not serve /static.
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


def main():
    # docs_dir is "." in mkdocs.yml, which MkDocs only accepts when the config
    # path is relative, so build from the repo root like run.sh does.
    subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-q", "-f", "docs/mkdocs.yml"],
        cwd=ROOT_DIR,
        check=True,
    )
    args = granian_args(sys.argv[1:])
    os.execv(args[0], args)
