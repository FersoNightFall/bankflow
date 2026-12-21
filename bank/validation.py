"""Проверки на стороне сервера не зависят от формы в браузере."""


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def field(data, key, label, limit, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or "\x00" in value or len(value.strip()) > limit:
        raise Problem(
            422, f"Поле «{label}» должно содержать текст до {limit} символов."
        )
    value = value.strip()
    if required and not value:
        raise Problem(422, f"Заполните поле «{label}».")
    return value


def choice(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise Problem(422, f"Недопустимое значение поля «{label}».")
    return value


def positive(value):
    return type(value) is int and 0 < value < 2**63


def number(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Problem(422, f"«{label}» должно быть целым числом от {low} до {high}.")
    return value
