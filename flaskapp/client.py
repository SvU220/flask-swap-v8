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
    src = Image.open(path)
    for mode in ("lr", "tb"):
        r = requests.post(URL + "/apiswap", json={"imagebin": b64, "mode": mode}, timeout=30)
        print("POST /apiswap mode=%s ->" % mode, r.status_code)
        if not r.ok:
            sys.exit(1)
        data = r.json()
        img = Image.open(BytesIO(base64.b64decode(data["image"])))
        total = sum(data["histogram"]["r"])
        print("  size:", img.size, "pixels in histogram R:", total,
              "expected:", src.size[0] * src.size[1])
        # размер не меняется, гистограмма учитывает каждый пиксель
        if img.size != src.size or img.size != (data["width"], data["height"]):
            sys.exit(1)
        if total != src.size[0] * src.size[1]:
            sys.exit(1)

    # двойной обмен картинки нечетного размера возвращает исходник
    odd = Image.new("RGB", (101, 75))
    odd.putdata([(x % 256, y % 256, (x * y) % 256) for y in range(75) for x in range(101)])
    for mode in ("lr", "tb"):
        img = odd
        for _ in range(2):
            buf = BytesIO()
            img.save(buf, format="PNG")
            r = requests.post(URL + "/apiswap", timeout=30, json={
                "imagebin": base64.b64encode(buf.getvalue()).decode("utf-8"), "mode": mode})
            if not r.ok:
                sys.exit(1)
            img = Image.open(BytesIO(base64.b64decode(r.json()["image"]))).convert("RGB")
        same = img.tobytes() == odd.tobytes()
        print("double swap %s 101x75 -> original: %s" % (mode, same))
        if not same:
            sys.exit(1)

    # неверный тип поля imagebin: сервер отвечает 400, а не 500
    r = requests.post(URL + "/apiswap", json={"imagebin": 123}, timeout=10)
    print("POST /apiswap imagebin=123 ->", r.status_code)
    if r.status_code != 400:
        sys.exit(1)
    print("client: OK")


if __name__ == "__main__":
    main()
