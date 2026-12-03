#!/bin/bash
set -e
pip install -r requirements.txt
cd gamezone
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py ensure_superuser
python manage.py seed_gamezone --if-empty
