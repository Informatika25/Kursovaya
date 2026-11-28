import html
import re
import markdown
import nh3
from django import template
from django.utils.safestring import mark_safe

register = template.Library()

# Ловим либо блоки кода (их не трогаем), либо формулы $$...$$ и $...$
MATH_OR_CODE_RE = re.compile(
    r'(```[\s\S]*?```|`[^`\n]+?`)|(\$\$[\s\S]+?\$\$|\$(?!\s)(?:\\.|[^$\\\n])+(?<!\s)\$)'
)


@register.filter(name='render_markdown')
def render_markdown(value):
    if not value:
        return ""

    math_blocks = []

    def protect_math(match):
        # Блоки кода возвращаем без изменений
        if match.group(1):
            return match.group(1)
        # Формулы прячем в плейсхолдеры
        math_blocks.append(match.group(2))
        return f"MATHBLOCKPLACEHOLDER{len(math_blocks) - 1}END"

    protected_text = MATH_OR_CODE_RE.sub(protect_math, value)

    raw_html = markdown.markdown(
        protected_text,
        extensions=[
            'fenced_code',
            'tables',
            'nl2br',
            'sane_lists',
        ]
    )

    clean_html = nh3.clean(raw_html)

    # Возвращаем формулы обратно, экранируя HTML-символы (защита от XSS сохраняется)
    def restore_math(match):
        idx = int(match.group(1))
        return html.escape(math_blocks[idx])

    final_html = re.sub(r'MATHBLOCKPLACEHOLDER(\d+)END', restore_math, clean_html)
    return mark_safe(final_html)