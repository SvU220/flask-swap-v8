import random
import string
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageFilter

# символы для кода без похожих 0/O и 1/I/L
ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits
                   if c not in "0O1IL")
LENGTH = 5


# случайный код капчи
def new_code(length=LENGTH):
    return "".join(random.choice(ALPHABET) for _ in range(length))


# рисует код на картинке с помехами и возвращает PNG
def render(code, width=200, height=70):
    img = Image.new("RGB", (width, height), (245, 245, 250))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=38)
    step = width // (len(code) + 1)
    for i, ch in enumerate(code):
        # каждый символ со случайным сдвигом и цветом
        x = step * i + 12 + random.randint(-4, 4)
        y = random.randint(5, 20)
        color = tuple(random.randint(20, 120) for _ in range(3))
        draw.text((x, y), ch, font=font, fill=color)
    # линии-помехи
    for _ in range(6):
        points = [(random.randint(0, width), random.randint(0, height))
                  for _ in range(2)]
        draw.line(points, fill=tuple(random.randint(100, 200) for _ in range(3)),
                  width=2)
    # точки-помехи
    for _ in range(300):
        draw.point((random.randint(0, width - 1), random.randint(0, height - 1)),
                   fill=tuple(random.randint(0, 255) for _ in range(3)))
    img = img.filter(ImageFilter.SMOOTH)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# сравнение введенного кода с кодом из сессии без учета регистра
def check(user_value, session_code):
    if not user_value or not session_code:
        return False
    return user_value.strip().upper() == session_code.upper()
