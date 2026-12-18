#!/usr/bin/env bash
set -o errexit

pip install -r campaign/requirements.txt
python manage.py migrate --no-input
python manage.py collectstatic --no-input
