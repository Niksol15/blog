#!/usr/bin/env bash
# Копіює статтю в буфер обміну так, щоб її можна було вставити на DOU.
#
# Використання:
#   hugo-blog/scripts/copy_dou.sh SLUG          текст статті
#   hugo-blog/scripts/copy_dou.sh SLUG title    заголовок
#   hugo-blog/scripts/copy_dou.sh SLUG desc     короткий опис
# SLUG - ім'я файлу в content/uk/posts без .md. З ключем --print текст іде в термінал, а не в буфер.
#
# На DOU: https://dou.ua/forums/new/ -> кнопка "Markdown mode" -> Ctrl+V -> "Готово". Увага: це замінює весь
# текст у редакторі. Таблиці, мову блоків коду й посилання редактор бере з Markdown сам.
#
# Що скрипт міняє порівняно з файлом статті:
# - прибирає front matter;
# - робить відносні посилання і картинки абсолютними, тому картинки видно, лише коли стаття вже в блозі;
# - екранує _ всередині слів поза кодом, бо конвертер DOU робить з них курсив.
# Не копіює, якщо в тексті лишилося питання [[АВТОР: ...]] або шорткод Hugo: на DOU вони вийшли б як є.
set -euo pipefail

print=
args=()
for a in "$@"; do [[ $a == --print ]] && print=1 || args+=("$a"); done
slug=${args[0]:-}
what=${args[1]:-text}
root=$(realpath "$(dirname "$0")/..")
file="$root/content/uk/posts/$slug.md"

if [[ -z $slug || ! -f $file ]]; then
  sed -n '2,8p' "$0" >&2
  echo "Статті:" >&2
  find "$root/content/uk/posts" -name '*.md' ! -name '_index.md' -printf '  %f\n' | sed 's/\.md$//' | sort >&2
  exit 64
fi

out=$(python3 -I - "$file" "$what" <<'EOF'
import json
import re
import sys

BLOG = "https://nikitasolonko.dev"
path, what = sys.argv[1:]
text = open(path, encoding="utf-8").read()
front, body = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S).groups()


def field(name):
    value = re.search(rf"^{name}:\s*(.+)$", front, re.M)
    if not value:
        sys.exit(f"copy_dou.sh: у статті немає поля {name}")
    value = value[1].strip()
    return json.loads(value) if value.startswith('"') else value


def absolute(match):
    before, url, after = match.groups()
    url = url.removesuffix("#center")
    if not re.match(r"[a-z]+:|#", url):
        url = f"{BLOG}/{url.lstrip('/')}"
    return before + url + after


def prose(chunk):
    chunk = re.sub(r"(\]\()([^)\s]+)(\))", absolute, chunk)
    # адреси посилань лишаються як є, решту тексту між ними екрануємо
    parts = re.split(r"(\]\([^)\s]+\)|https?://\S+)", chunk)
    parts[::2] = [re.sub(r"(?<=\w)_(?=\w)", r"\\_", part) for part in parts[::2]]
    return "".join(parts)


if what == "title":
    title = field("title")
    if len(title) > 120:
        print(f"copy_dou.sh: заголовок має {len(title)} символів, а DOU приймає до 120", file=sys.stderr)
    print(title)
elif what == "desc":
    print(field("description"))
elif what == "text":
    # непарні частини - блоки коду і код у рядку, їх не чіпаємо
    parts = re.split(r"(^```.*?^```[^\n]*$|`[^`\n]+`)", body.strip(), flags=re.S | re.M)
    for part in parts[::2]:
        if found := re.search(r"\[\[АВТОР:.*|\{\{[<%].*", part):
            sys.exit(f"copy_dou.sh: це треба прибрати зі статті, перш ніж копіювати:\n  {found[0]}")
    parts[::2] = [prose(part) for part in parts[::2]]
    print("".join(parts))
else:
    sys.exit(f"copy_dou.sh: невідома частина статті {what}, є text, title і desc")
EOF
)

if [[ $print ]]; then
  printf '%s\n' "$out"
else
  printf '%s' "$out" | wl-copy --type text/plain
  echo "Скопійовано ($what, символів: ${#out})." >&2
  [[ $what != text ]] || echo 'На DOU: "Markdown mode" -> Ctrl+V -> "Готово".' >&2
fi
