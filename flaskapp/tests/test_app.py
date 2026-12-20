import base64
import hashlib
import os
import sys
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import imgproc
import some_app

SAMPLE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "sample.png")


# тестовая картинка, где у каждого пикселя свое значение
def make_img(w, h):
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = np.arange(w)[None, :]
    arr[:, :, 1] = np.arange(h)[:, None]
    return Image.fromarray(arr)


# обмен левой и правой части при четной и нечетной ширине:
# половины меняются местами, средний столбец при нечетной ширине остается на месте
@pytest.mark.parametrize("w,h", [(4, 3), (5, 3), (7, 6)])
def test_swap_lr(w, h):
    src = np.asarray(make_img(w, h))
    res = np.asarray(imgproc.swap_halves(make_img(w, h), "lr"))
    half = w // 2
    assert res.shape == src.shape
    assert (res[:, :half] == src[:, w - half:]).all()
    assert (res[:, w - half:] == src[:, :half]).all()
    assert (res[:, half:w - half] == src[:, half:w - half]).all()


# обмен верхней и нижней части при четной и нечетной высоте
@pytest.mark.parametrize("w,h", [(4, 4), (3, 5)])
def test_swap_tb(w, h):
    src = np.asarray(make_img(w, h))
    res = np.asarray(imgproc.swap_halves(make_img(w, h), "tb"))
    half = h // 2
    assert res.shape == src.shape
    assert (res[:half] == src[h - half:]).all()
    assert (res[h - half:] == src[:half]).all()
    assert (res[half:h - half] == src[half:h - half]).all()


# двойной обмен возвращает исходную картинку при любых размерах, в т.ч. нечетных
@pytest.mark.parametrize("mode", ["lr", "tb"])
@pytest.mark.parametrize("w,h", [(8, 6), (5, 3), (7, 7), (1, 1)])
def test_double_swap_returns_original(w, h, mode):
    img = make_img(w, h)
    twice = imgproc.swap_halves(imgproc.swap_halves(img, mode), mode)
    assert (np.asarray(twice) == np.asarray(img)).all()


# пиксели только переставляются, распределение цветов не меняется
def test_histogram_same_after_swap():
    img = Image.open(SAMPLE)
    h1 = imgproc.color_histogram(img)
    h2 = imgproc.color_histogram(imgproc.swap_halves(img, "tb"))
    for ch in "rgb":
        assert (h1[ch] == h2[ch]).all()
        assert h1[ch].sum() == img.size[0] * img.size[1]


def test_bad_mode():
    with pytest.raises(ValueError):
        imgproc.swap_halves(make_img(2, 2), "xx")


@pytest.fixture
def client():
    some_app.app.config["TESTING"] = True
    with some_app.app.test_client() as c:
        yield c


def test_form_page(client):
    r = client.get("/swap")
    assert r.status_code == 200
    assert "Обмен частей картинки" in r.get_data(as_text=True)


# неверная капча: картинка не обрабатывается
def test_wrong_captcha(client):
    client.get("/captcha.png")
    with open(SAMPLE, "rb") as fh:
        r = client.post("/swap", data={"mode": "lr", "captcha": "WRONG",
                                       "upload": (fh, "sample.png")},
                        content_type="multipart/form-data")
    assert "Неверно введен код" in r.get_data(as_text=True)


# верная капча: берем код из сессии тестового клиента
def test_good_captcha(client):
    client.get("/captcha.png")
    with client.session_transaction() as sess:
        code = sess["captcha"]
    with open(SAMPLE, "rb") as fh:
        r = client.post("/swap", data={"mode": "tb", "captcha": code.lower(),
                                       "upload": (fh, "sample.png")},
                        content_type="multipart/form-data")
    text = r.get_data(as_text=True)
    assert "Результат" in text and "верхняя и нижняя" in text


# правильный код капчи, но нет файла: капча не сгорает, повторно ее не спрашивают
def test_captcha_kept_after_file_error(client):
    client.get("/captcha.png")
    with client.session_transaction() as sess:
        code = sess["captcha"]
    r = client.post("/swap", data={"mode": "lr", "captcha": code},
                    content_type="multipart/form-data")
    text = r.get_data(as_text=True)
    assert "Выберите файл" in text and "Неверно введен код" not in text
    assert "уже введен верно" in text
    # второй запрос без кода капчи, но с файлом обрабатывается
    with open(SAMPLE, "rb") as fh:
        r = client.post("/swap", data={"mode": "lr", "upload": (fh, "sample.png")},
                        content_type="multipart/form-data")
    assert "Результат" in r.get_data(as_text=True)
    # отметка одноразовая: после обработки ее в сессии нет
    with client.session_transaction() as sess:
        assert "captcha_ok" not in sess


# неверная капча и неверный файл: выводятся обе ошибки
def test_wrong_captcha_and_bad_file(client):
    client.get("/captcha.png")
    r = client.post("/swap", data={"mode": "lr", "captcha": "WRONG",
                                   "upload": (BytesIO(b"text"), "a.txt")},
                    content_type="multipart/form-data")
    text = r.get_data(as_text=True)
    assert "Неверно введен код" in text and "Допустимы только" in text


# API возвращает картинку того же размера и гистограмму
def test_api(client):
    with open(SAMPLE, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    r = client.post("/apiswap", json={"imagebin": b64, "mode": "lr"})
    assert r.status_code == 200
    data = r.get_json()
    img = Image.open(BytesIO(base64.b64decode(data["image"])))
    assert img.size == (data["width"], data["height"])
    assert len(data["histogram"]["g"]) == 256


# некорректные запросы к API дают ответ 400, а не 500
@pytest.mark.parametrize("body", [
    {},
    [],
    "строка",
    {"imagebin": "abc", "mode": "zz"},
    {"imagebin": 123},
    {"imagebin": {"a": 1}},
    {"imagebin": ["abc"]},
    {"imagebin": None},
    {"imagebin": ""},
    {"imagebin": "abc", "mode": ["lr"]},
    {"imagebin": "не base64"},
])
def test_api_errors(client, body):
    r = client.post("/apiswap", json=body)
    assert r.status_code == 400
    assert "error" in r.get_json()


# отступы, пустые строки и повторные пробелы не влияют на канонический вид
def test_normalize_html():
    assert some_app.normalize_html("  <p>a   b</p>\n\n\t<p>c</p>  \n") == "<p>a b</p>\n<p>c</p>"


# хэш в заголовке совпадает с хэшем тела ответа, как его считает проверяющий
def test_verify(client):
    r = client.get("/verify")
    body = r.get_data(as_text=True)
    expected = hashlib.sha256(some_app.normalize_html(body).encode("utf-8")).hexdigest()
    assert r.status_code == 200
    assert some_app.VERIFY_TOKEN in body
    assert r.headers["X-Verify-Hash"] == expected
