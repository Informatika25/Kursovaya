"""Парсер расписания МАИ на Python 3.9+. Показывает пары за день или неделю."""

import argparse
import hashlib
import json
import ssl
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


DATE_FORMAT = "%d.%m.%Y"
WEEKDAYS = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")
EXAM_KEYWORDS = ("экзамен", "зачет", "зачёт", "консультац")


@dataclass(frozen=True)
class Lesson:
    """Одно занятие группы. Порядок преподавателей и аудиторий соответствует источнику."""

    group: str
    date: date
    start: time
    end: time
    subject: str
    kinds: tuple[str, ...]
    teachers: tuple[str, ...]
    rooms: tuple[str, ...]
    links: tuple[str, ...]


def load_schedule(group: str) -> dict:
    """Скачать исходный JSON группы и вернуть его в виде словаря."""
    group = group.strip()
    if not group:
        raise ValueError("Укажите название группы.")
    digest = hashlib.md5(group.encode("utf-8"), usedforsecurity=False).hexdigest()
    url = f"https://public.mai.ru/schedule/data/{digest}.json"
    context = ssl.create_default_context()
    # Сертификат с https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt
    ca_file = Path(__file__).with_name("russian_trusted_root_ca_pem.crt")
    if ca_file.is_file():
        context.load_verify_locations(cafile=str(ca_file))
    with urlopen(url, timeout=15, context=context) as response:
        schedule = json.load(response)
    if not isinstance(schedule, dict) or schedule.get("group") != group:
        raise ValueError(f"Источник не вернул расписание группы {group}.")
    return schedule


def parse_time(value: str) -> time:
    # В файлах МАИ встречается время «9:00:00» без ведущего нуля.
    if not isinstance(value, str):
        raise ValueError("В расписании отсутствует время занятия.")
    value = value.strip()
    fmt = "%H:%M" if value.count(":") == 1 else "%H:%M:%S"
    return datetime.strptime(value, fmt).time()


def _mapping(value, field: str) -> dict:
    if value is None or value == []:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"Неожиданный формат поля «{field}».")
    return value


def _texts(values: Iterable[object]) -> tuple[str, ...]:
    return tuple(v.strip() for v in values if isinstance(v, str) and v.strip())


def _day_lessons(group: str, day: date, data: dict) -> list[Lesson]:
    lessons = []
    slots = _mapping(data.get("pairs"), "pairs")
    for slot in slots.values():
        for subject, raw in _mapping(slot, "предметы").items():
            entry = _mapping(raw, subject)
            try:
                lesson = Lesson(
                    group=group, date=day, subject=subject.strip(),
                    start=parse_time(entry.get("time_start")),
                    end=parse_time(entry.get("time_end")),
                    kinds=_texts(_mapping(entry.get("type"), "type")),
                    teachers=_texts(_mapping(entry.get("lector"), "lector").values()),
                    rooms=_texts(_mapping(entry.get("room"), "room").values()),
                    links=_texts(entry.get(key) for key in ("lms", "teams", "other")),
                )
            except ValueError as error:
                raise ValueError(f"Ошибка в занятии «{subject}» за {day:%d.%m.%Y}. {error}") from error
            lessons.append(lesson)
    return sorted(lessons, key=lambda lesson: lesson.start)


def parse_schedule(schedule: dict) -> list[Lesson]:
    """Разобрать словарь из load_schedule() или json.load(). Сеть не требуется."""
    if not isinstance(schedule, dict) or not isinstance(schedule.get("group"), str):
        raise ValueError("В JSON расписания отсутствует название группы.")
    group = schedule["group"]
    days = []
    for key, data in schedule.items():
        if key != "group":
            day = datetime.strptime(key, DATE_FORMAT).date()
            days.append((day, _mapping(data, key)))
    lessons = []
    for day, data in sorted(days, key=lambda item: item[0]):
        lessons.extend(_day_lessons(group, day, data))
    return lessons


def get_lessons(group: str) -> list[Lesson]:
    """Вернуть все опубликованные занятия группы в хронологическом порядке."""
    return parse_schedule(load_schedule(group))


def _week_bounds(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    last_day = monday + min(timedelta(days=6), date.max - monday)
    return monday, last_day


def lessons_for_week(lessons: Iterable[Lesson], day: date) -> list[Lesson]:
    """Выбрать из загруженного расписания неделю с понедельника по воскресенье."""
    first, last = _week_bounds(day)
    selected = (lesson for lesson in lessons if first <= lesson.date <= last)
    return sorted(selected, key=lambda lesson: (lesson.date, lesson.start))


def is_exam(lesson: Lesson) -> bool:
    """Проверить, относится ли занятие к сессии."""
    return any(
        keyword in kind.lower()
        for kind in lesson.kinds
        for keyword in EXAM_KEYWORDS
    )


def filter_exams(lessons: Iterable[Lesson]) -> list[Lesson]:
    """Выбрать из загруженного расписания только экзамены, зачёты и консультации."""
    selected = (lesson for lesson in lessons if is_exam(lesson))
    return sorted(selected, key=lambda lesson: (lesson.date, lesson.start))


def get_exams(group: str) -> list[Lesson]:
    """Вернуть все опубликованные экзамены группы в хронологическом порядке."""
    return filter_exams(get_lessons(group))


def _print_exams(group: str, lessons: list[Lesson]) -> None:
    exams = filter_exams(lessons)
    print(f"{group} · Экзамены и сессия")
    if not exams:
        print("Экзаменов в расписании пока нет.")
        return
    for exam in exams:
        fields = (
            exam.subject,
            ", ".join(exam.kinds),
            ", ".join(exam.rooms),
            ", ".join(exam.teachers),
        )
        details = " · ".join(filter(None, fields))
        print(
            f"{exam.date:%d.%m.%Y} ({WEEKDAYS[exam.date.weekday()]})  "
            f"{exam.start:%H:%M}–{exam.end:%H:%M}  {details}"
        )


def _print_lessons(lessons: list[Lesson]) -> None:
    if not lessons:
        print("На эту дату в расписании нет занятий.")
    for lesson in lessons:
        fields = (lesson.subject, ", ".join(lesson.kinds),
                  ", ".join(lesson.rooms), ", ".join(lesson.teachers))
        details = " · ".join(filter(None, fields))
        print(f"{lesson.start:%H:%M}–{lesson.end:%H:%M}  {details}")


def print_day(schedule: dict, day: date) -> None:
    key = day.strftime(DATE_FORMAT)
    group = schedule["group"]
    lessons = _day_lessons(group, day, _mapping(schedule.get(key), key))
    print(f"{group} · {key}")
    _print_lessons(lessons)


def _print_week(group: str, lessons: list[Lesson], day: date) -> None:
    first, last = _week_bounds(day)
    print(f"{group} · {first:%d.%m.%Y} – {last:%d.%m.%Y}")
    selected = lessons_for_week(lessons, day)
    if not selected:
        print("На эту неделю в расписании нет занятий.")
        return

    by_date = {}
    for lesson in selected:
        by_date.setdefault(lesson.date, []).append(lesson)
    for offset in range((last - first).days + 1):
        current = first + timedelta(days=offset)
        print(f"\n{WEEKDAYS[current.weekday()]}, {current:%d.%m.%Y}")
        _print_lessons(by_date.get(current, []))


def _browse_weeks(group: str, lessons: list[Lesson], day: date) -> None:
    _print_week(group, lessons, day)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return

    while True:
        try:
            command = input("\nEnter — вперёд, минус (-) — назад, 0 — выход\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if command == "0":
            return
        if command not in ("", "+", "-"):
            print("Введите минус, плюс, 0 или нажмите Enter.")
            continue
        try:
            day += timedelta(weeks=-1 if command == "-" else 1)
        except OverflowError:
            print("Достигнута граница календаря.")
            continue
        print()
        _print_week(group, lessons, day)


def parse_day(value):
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except ValueError as error:
        raise argparse.ArgumentTypeError("введите дату в формате ДД.ММ.ГГГГ") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", help="точное название группы из каталога МАИ")
    parser.add_argument(
        "day", nargs="?", type=parse_day, default=date.today(),
        metavar="ДД.ММ.ГГГГ", help="по умолчанию сегодня",
    )
    parser.add_argument(
        "-w", "--week", action="store_true",
        help="показать неделю указанной даты и листать недели в терминале",
    )
    parser.add_argument(
        "-e", "--exams", action="store_true",
        help="показать расписание экзаменов и сессии",
    )
    args = parser.parse_intermixed_args()

    try:
        schedule = load_schedule(args.group)
        if args.exams:
            _print_exams(schedule["group"], parse_schedule(schedule))
        elif args.week:
            _browse_weeks(schedule["group"], parse_schedule(schedule), args.day)
        else:
            print_day(schedule, args.day)
    except HTTPError as error:
        if error.code == 404:
            parser.exit(1, "Файл группы не найден. Проверьте название по groups.json МАИ.\n")
        parser.exit(1, f"Сервер МАИ вернул HTTP {error.code}.\n")
    except URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            parser.exit(1, "Ошибка проверки HTTPS. Проверьте файл russian_trusted_root_ca_pem.crt рядом со скриптом.\n")
        parser.exit(1, f"Не удалось подключиться к МАИ. {error.reason}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Не удалось прочитать расписание. {error}\n")


if __name__ == "__main__":
    main()
