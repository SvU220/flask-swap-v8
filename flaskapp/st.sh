#!/bin/bash
# запуск сервера в фоне, проверка клиентом и остановка сервера
# скрипт возвращает код клиента, поэтому при ошибке сборка в CI не пройдет
gunicorn --bind 127.0.0.1:5000 wsgi:app & APP_PID=$!
sleep 5
echo start client
python3 client.py
APP_CODE=$?
sleep 2
echo $APP_PID
kill -TERM $APP_PID
echo app code $APP_CODE
exit $APP_CODE
