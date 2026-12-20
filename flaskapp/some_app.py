import base64
import hashlib
import json
import os
import re
import time
import uuid
from datetime import date
from io import BytesIO

from flask import (Flask, Response, make_response, render_template, request,
                   session, redirect, url_for)
from PIL import Image, UnidentifiedImageError

# свои модули: капча и обработка картинки
import captcha
import imgproc

# папка для результатов обработки и допустимые форматы файлов
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "static", "results")
ALLOWED_EXT = {"png", "jpg", "jpeg", "bmp", "gif"}
# через сколько секунд удалять старые результаты
RESULTS_TTL = int(os.environ.get("RESULTS_TTL", 3600))
# персональный токен для проверки развернутого приложения
VERIFY_TOKEN = "TUSUR-MITUS-20261219-D1DCECB1"

app = Flask(__name__)
# секретный ключ нужен для подписи сессии, в ней лежит код капчи
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")
# ограничение размера загружаемого файла, по умолчанию 8 МБ
app.config["MAX_CONTENT_LENGTH"] = int(
    os.environ.get("MAX_CONTENT_LENGTH", 8 * 1024 * 1024))

os.makedirs(RESULTS_DIR, exist_ok=True)


# проверка расширения загружаемого файла
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


# удаляем старые картинки, чтобы они не копились на сервере
def cleanup_old_results():
    now = time.time()
    for name in os.listdir(RESULTS_DIR):
        # служебный .gitkeep не трогаем, иначе папка пропадет из репозитория
        if name.startswith("."):
            continue
        path = os.path.join(RESULTS_DIR, name)
        if os.path.isfile(path) and now - os.path.getmtime(path) > RESULTS_TTL:
            os.remove(path)


# с корня сразу переходим на страницу с формой
@app.route("/")
def index():
    return redirect(url_for("swap"))


# новая капча: код запоминаем в сессии, картинку отдаем браузеру
@app.route("/captcha.png")
def captcha_image():
    code = captcha.new_code()
    session["captcha"] = code
    resp = Response(captcha.render(code), mimetype="image/png")
    # запрет кэша, иначе браузер покажет старую капчу
    resp.headers["Cache-Control"] = "no-store"
    return resp


# главная страница: форма загрузки и вывод результата
@app.route("/swap", methods=["GET", "POST"])
def swap():
    errors = []
    result = None
    mode = request.form.get("mode", "lr")

    if request.method == "POST":
        upload = request.files.get("upload")
        # сначала проверяем файл и режим
        if upload is None or upload.filename == "":
            errors.append("Выберите файл с изображением.")
        elif not allowed_file(upload.filename):
            errors.append("Допустимы только изображения: " + ", ".join(sorted(ALLOWED_EXT)) + ".")
        if mode not in imgproc.MODES:
            errors.append("Выберите, какие части менять местами.")

        # капча: код одноразовый, поэтому забираем его из сессии.
        # Если раньше код был введен верно, но файл не подошел,
        # в сессии лежит отметка captcha_ok и код повторно не спрашиваем
        passed = session.pop("captcha_ok", False) or captcha.check(
            request.form.get("captcha"), session.pop("captcha", None))
        if not passed:
            errors.append("Неверно введен код с картинки. Попробуйте еще раз.")

        if not errors:
            try:
                img = Image.open(upload.stream)
                img.load()
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                errors.append("Не удалось прочитать файл как изображение.")
            else:
                cleanup_old_results()
                # уникальное имя, чтобы запросы разных пользователей не пересекались
                key = uuid.uuid4().hex[:12]
                orig_name = key + "_orig.png"
                res_name = key + "_res.png"
                hist_name = key + "_hist.png"
                img.convert("RGB").save(os.path.join(RESULTS_DIR, orig_name))
                # сохраняем исходник, результат обмена и график
                imgproc.swap_halves(img, mode).save(os.path.join(RESULTS_DIR, res_name))
                imgproc.save_histogram(img, os.path.join(RESULTS_DIR, hist_name))
                result = {
                    "orig": "results/" + orig_name,
                    "res": "results/" + res_name,
                    "hist": "results/" + hist_name,
                    "mode_text": imgproc.MODES[mode],
                    "size": "%d x %d" % img.size,
                }

        # код введен верно, но обработать не удалось из-за файла или режима:
        # запоминаем это, чтобы пользователь исправил только файл
        if passed and errors:
            session["captcha_ok"] = True

    return render_template("swap.html", errors=errors, result=result,
                           mode=mode, modes=imgproc.MODES,
                           captcha_ok=session.get("captcha_ok", False))


# API: на входе картинка в base64 и режим, на выходе JSON
@app.route("/apiswap", methods=["POST"])
def apiswap():
    data = request.get_json(silent=True)
    # тело должно быть JSON-объектом, а не списком, строкой или числом
    if not isinstance(data, dict) or "imagebin" not in data:
        return error_json("Ожидается JSON-объект с полем imagebin", 400)
    imagebin = data["imagebin"]
    # imagebin должен быть непустой строкой, иначе .encode() вызовет ошибку 500
    if not isinstance(imagebin, str) or not imagebin:
        return error_json("Поле imagebin должно быть строкой base64", 400)
    mode = data.get("mode", "lr")
    # проверка типа нужна, так как список или объект нельзя искать в словаре MODES
    if not isinstance(mode, str) or mode not in imgproc.MODES:
        return error_json("mode должен быть lr или tb", 400)
    try:
        raw = base64.b64decode(imagebin.encode("utf-8"))
        img = Image.open(BytesIO(raw))
        img.load()
    except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return error_json("Не удалось декодировать изображение", 400)

    # результат обмена тоже кодируем в base64, гистограмму отдаем списками
    out = BytesIO()
    imgproc.swap_halves(img, mode).save(out, format="PNG")
    hist = imgproc.color_histogram(img)
    body = {
        "mode": mode,
        "width": img.size[0],
        "height": img.size[1],
        "image": base64.b64encode(out.getvalue()).decode("utf-8"),
        "histogram": {k: v.tolist() for k, v in hist.items()},
    }
    return Response(json.dumps(body), status=200, mimetype="application/json")


# ответ с ошибкой в формате JSON
def error_json(message, status):
    return Response(json.dumps({"error": message}, ensure_ascii=False),
                    status=status, mimetype="application/json")


# канонический вид HTML: без отступов, пустых строк и повторных пробелов
def normalize_html(html):
    lines = [line.strip() for line in html.split("\n")]
    lines = [line for line in lines if line]
    lines = [re.sub(r"\s+", " ", line) for line in lines]
    return "\n".join(lines)


# страница верификации: токен, дата и хэш страницы в заголовке X-Verify-Hash
@app.route("/verify")
def verify():
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Verification</title>
</head>
<body>
  <h1>Verification</h1>
  <p>Token: {VERIFY_TOKEN}</p>
  <p>Date: {date.today().isoformat()}</p>
</body>
</html>
"""
    resp = make_response(html)
    resp.headers["X-Verify-Hash"] = hashlib.sha256(
        normalize_html(html).encode("utf-8")).hexdigest()
    return resp


# слишком большой файл
@app.errorhandler(413)
def too_large(_):
    return render_template("swap.html", errors=["Файл слишком большой."],
                           result=None, mode="lr", modes=imgproc.MODES,
                           captcha_ok=session.get("captcha_ok", False)), 413


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
