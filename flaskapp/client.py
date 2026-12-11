import base64
import os
import sys
from io import BytesIO

import requests
from PIL import Image

# адрес сервера можно поменять через переменную окружения
URL = os.environ.get("APP_URL", "http://127.0.0.1:5000")


def main():
    # страница с формой открывается
    r = requests.get(URL + "/swap", timeout=10)
    print("GET /swap ->", r.status_code)
    if r.status_code != 200 or "Обмен частей картинки" not in r.text:
        # при ошибке выходим с кодом 1, чтобы сборка в CI не прошла
        sys.exit(1)

    # капча отдается картинкой
    r = requests.get(URL + "/captcha.png", timeout=10)
    print("GET /captcha.png ->", r.status_code, r.headers.get("Content-Type"))
    if r.status_code != 200 or r.headers.get("Content-Type") != "image/png":
        sys.exit(1)

    # API: отправляем тестовую картинку и проверяем ответ
    path = os.path.join(os.path.dirname(__file__), "static", "sample.png")
    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("utf-8")
    for mode in ("lr", "tb"):
        r = requests.post(URL + "/apiswap", json={"imagebin": b64, "mode": mode}, timeout=30)
        print("POST /apiswap mode=%s ->" % mode, r.status_code)
        if not r.ok:
            sys.exit(1)
        data = r.json()
        img = Image.open(BytesIO(base64.b64decode(data["image"])))
        print("  size:", img.size, "pixels in histogram R:", sum(data["histogram"]["r"]))
        if img.size != (data["width"], data["height"]):
            sys.exit(1)
    print("client: OK")


if __name__ == "__main__":
    main()
