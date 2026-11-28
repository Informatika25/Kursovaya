
import hashlib
import json
import urllib.request
from html.parser import HTMLParser
import ssl
import certifi


GROUPS_URL = "https://mai.ru/education/studies/schedule/groups.php"
SCHEDULE_URL = "https://public.mai.ru/schedule/data/{}.json"


class GroupsParser(HTMLParser):
    """Извлекает варианты групп из HTML-страницы."""

    def __init__(self):
        super().__init__()
        self.groups = []
        self.inside_option = False
        self.current_value = ""

    def handle_starttag(self, tag, attrs):
        if tag == "option":
            self.inside_option = True
            attributes = dict(attrs)
            self.current_value = attributes.get("value", "")

    def handle_data(self, data):
        if self.inside_option:
            self.current_value += data.strip()

    def handle_endtag(self, tag):
        if tag == "option" and self.inside_option:
            value = self.current_value.strip()

            if value:
                self.groups.append(value)

            self.inside_option = False
            self.current_value = ""


def get_url(url):
    """Выполняет GET-запрос с проверкой SSL-сертификата."""

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    )

    # Используем хранилище сертификатов certifi
    context = ssl.create_default_context(
        cafile=certifi.where()
    )

    with urllib.request.urlopen(
        request,
        timeout=15,
        context=context
    ) as response:

        content = response.read()

        print(f"HTTP статус: {response.status}")
        print(f"Content-Type: {response.headers.get('Content-Type')}")
        print(f"Получено байт: {len(content)}")

        return content

def main():
    print("=" * 50)
    print("ПРОВЕРКА ИСТОЧНИКОВ РАСПИСАНИЯ МАИ")
    print("=" * 50)

    # 1. Проверяем страницу со списком групп
    print("\n[1] Запрашиваем список групп...")

    try:
        html = get_url(GROUPS_URL)
        html_text = html.decode("utf-8", errors="replace")

        print("Первые 500 символов HTML:")
        print(html_text[:500])

    except Exception as error:
        print(f"Ошибка получения списка групп: {error}")
        return

    # 2. Извлекаем группы из HTML
    print("\n[2] Извлекаем группы...")

    parser = GroupsParser()
    parser.feed(html_text)

    groups = list(dict.fromkeys(parser.groups))

    print(f"Найдено вариантов: {len(groups)}")

    for group in groups[:10]:
        print(f"  - {group}")

    if not groups:
        print("Группы не найдены. Возможно, сайт изменил HTML.")
        return

    # 3. Проверяем JSON расписания
    print("\n[3] Проверяем JSON расписания...")

    for group in groups:
        digest = hashlib.md5(group.encode("utf-8")).hexdigest()
        schedule_url = SCHEDULE_URL.format(digest)

        print(f"\nПроверяем группу: {group}")
        print(f"MD5: {digest}")
        print(f"URL: {schedule_url}")

        try:
            response = get_url(schedule_url)
            data = json.loads(response.decode("utf-8"))

            print("JSON успешно получен!")
            print(f"Тип данных: {type(data).__name__}")

            if isinstance(data, dict):
                print(f"Ключи JSON: {list(data.keys())}")
                print(f"Поле group: {data.get('group')}")

                dates = data.get("days", data.get("schedule", {}))

                if isinstance(dates, dict):
                    print(f"Количество дат: {len(dates)}")
                    print("Пример даты:", next(iter(dates), "нет данных"))

                print("\nФрагмент JSON:")
                print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])

            elif isinstance(data, list):
                print(f"Количество элементов: {len(data)}")
                print(json.dumps(data[:2], ensure_ascii=False, indent=2))

            print("\nПроверка завершена.")
            return

        except Exception as error:
            print(f"Не удалось получить расписание: {error}")

    print("\nНе удалось проверить JSON ни для одной группы.")


if __name__ == "__main__":
    main()
