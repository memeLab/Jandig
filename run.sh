#!/bin/bash

USE_GRANIAN=${USE_GRANIAN:-true}
# Convert variables to lowercase for case-insensitive comparison
USE_GRANIAN=$(echo "$USE_GRANIAN" | tr '[:upper:]' '[:lower:]')

uv pip list
python src/manage.py collectstatic --no-input --clear
python src/manage.py migrate
mkdocs build -f docs/mkdocs.yml
python src/manage.py compilemessages --ignore .venv --ignore cache

if [ "$USE_GRANIAN" = "true" ]; then
  echo "Running Granian Server"
  cd src || exit 1
  exec granian --interface asginl config.asgi:app --host 0.0.0.0 --port 8000 --workers 1 \
    --static-path-route /docs --static-path-mount /jandig/build --static-path-dir-to-file index.html
else
  echo "Running Django development server"
  exec python src/manage.py runserver 0.0.0.0:8000
fi