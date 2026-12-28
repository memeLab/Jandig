#!/bin/bash

uv pip list
python src/manage.py collectstatic --no-input --clear
python src/manage.py migrate
mkdocs build -f docs/mkdocs.yml
python src/manage.py compilemessages --ignore .venv --ignore cache

cd src || exit 1
exec granian --interface asginl config.asgi:app --host 0.0.0.0 --port 8000 --workers 1 \
  --static-path-route /docs --static-path-mount /jandig/build --static-path-dir-to-file index.html
