import numpy as np
from PIL import Image

import matplotlib
# Agg рисует графики сразу в файл, без окна, это нужно на сервере
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# режимы обмена частей и их подписи для формы
MODES = {
    "lr": "левая и правая части",
    "tb": "верхняя и нижняя части",
}


# картинка в массив numpy размером высота x ширина x 3
def to_rgb_array(img):
    return np.asarray(img.convert("RGB"))


# меняет местами половины картинки: lr - левую и правую, tb - верхнюю и нижнюю
# при нечетной ширине (высоте) средний столбец (строка) остается на месте,
# поэтому повторный обмен всегда возвращает исходную картинку
def swap_halves(img, mode="lr"):
    if mode not in MODES:
        raise ValueError("Неизвестный режим: %s" % mode)
    arr = to_rgb_array(img)
    # для режима tb работаем с осью высоты, для lr - с осью ширины
    axis = 1 if mode == "lr" else 0
    size = arr.shape[axis]
    half = size // 2
    # первая половина, середина (пустая при четном размере) и вторая половина
    first = np.take(arr, range(0, half), axis=axis)
    middle = np.take(arr, range(half, size - half), axis=axis)
    second = np.take(arr, range(size - half, size), axis=axis)
    result = np.concatenate([second, middle, first], axis=axis)
    return Image.fromarray(result)


# сколько пикселей имеет каждое значение 0..255 в каналах R, G, B
def color_histogram(img):
    arr = to_rgb_array(img)
    hist = {}
    for i, name in enumerate(("r", "g", "b")):
        hist[name] = np.bincount(arr[:, :, i].ravel(), minlength=256)
    return hist


# рисует график распределения цветов и сохраняет его в PNG
def save_histogram(img, path, title="Распределение цветов исходной картинки"):
    hist = color_histogram(img)
    levels = np.arange(256)
    fig, ax = plt.subplots(figsize=(8, 4), dpi=100)
    for name, color, label in (("r", "red", "R (красный)"),
                               ("g", "green", "G (зеленый)"),
                               ("b", "blue", "B (синий)")):
        ax.plot(levels, hist[name], color=color, label=label, linewidth=1.2)
        ax.fill_between(levels, hist[name], color=color, alpha=0.12)
    ax.set_xlim(0, 255)
    ax.set_xlabel("Значение яркости канала")
    ax.set_ylabel("Количество пикселей")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    # закрываем фигуру, чтобы не расходовать память
    plt.close(fig)
    return path
