# Лабораторная работа № 1, вариант 8

Веб-приложение на Flask: меняет местами левую и правую или верхнюю и нижнюю
части картинки и рисует график распределения цветов исходной картинки.
Перед обработкой пользователь вводит код с картинки (капча).

## Локальный запуск

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cd flaskapp
gunicorn --bind 127.0.0.1:5000 wsgi:app
```

Страница с формой: http://127.0.0.1:5000/swap

## Тесты

```
cd flaskapp
python3 -m pytest -q tests
./st.sh
```

В GitHub Actions тесты запускаются при каждом push
(файл .github/workflows/tests.yml).

## Верификация

```
curl -i http://127.0.0.1:5000/verify
```

Страница содержит токен и дату, в заголовке X-Verify-Hash передается SHA-256
от нормализованного HTML.

## Деплой на Heroku

```
heroku create flask-swap-v8
heroku config:set SECRET_KEY=<случайная строка> --app flask-swap-v8
git push heroku main
```
