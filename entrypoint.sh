#!/bin/sh
set -e
mkdir -p /data
if [ "$(id -u)" = "0" ]; then
  chown -R budg:budg /data
  exec su -s /bin/sh budg -c 'exec /app/entrypoint.sh'
fi
if [ -f /data/import.sqlite3 ]; then
  rm -f /data/db.sqlite3
  mv /data/import.sqlite3 /data/db.sqlite3
fi
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec gunicorn backend.wsgi:application --bind 0.0.0.0:8080 --workers 1 --timeout 130
