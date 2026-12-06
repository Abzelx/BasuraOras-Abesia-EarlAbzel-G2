#!/usr/bin/env bash
# Build script run by Render on every deploy. Stops at the first error.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
