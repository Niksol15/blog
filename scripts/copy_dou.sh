#!/usr/bin/env bash
# Copies an article to the clipboard in a form that can be pasted into DOU.
#
# Usage:
#   hugo-blog/scripts/copy_dou.sh SLUG          the article's text
#   hugo-blog/scripts/copy_dou.sh SLUG title    the title
#   hugo-blog/scripts/copy_dou.sh SLUG desc     the short description
# SLUG is the file name in content/uk/posts without .md. With --print the text goes to the terminal, not the clipboard.
#
# On DOU: https://dou.ua/forums/new/ -> "Markdown mode" button -> Ctrl+V -> "Готово". Note: this replaces all
# the text in the editor. The editor takes tables, code block languages and links from Markdown itself.
#
# What the script changes compared with the article's file:
# - removes the front matter;
# - makes relative links and images absolute, so images show only once the article is in the blog;
# - escapes _ inside words outside code, because DOU's converter turns them into italics.
# Refuses to copy if the text still has an [[АВТОР: ...]] question or a Hugo shortcode: DOU would show them as is.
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
  echo "Articles:" >&2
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
        sys.exit(f"copy_dou.sh: the article has no field {name}")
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
    # link addresses stay as they are, the text between them is escaped
    parts = re.split(r"(\]\([^)\s]+\)|https?://\S+)", chunk)
    parts[::2] = [re.sub(r"(?<=\w)_(?=\w)", r"\\_", part) for part in parts[::2]]
    return "".join(parts)


if what == "title":
    title = field("title")
    if len(title) > 120:
        print(f"copy_dou.sh: the title has {len(title)} characters, DOU accepts up to 120", file=sys.stderr)
    print(title)
elif what == "desc":
    print(field("description"))
elif what == "text":
    # odd parts are code blocks and inline code, they stay untouched
    parts = re.split(r"(^```.*?^```[^\n]*$|`[^`\n]+`)", body.strip(), flags=re.S | re.M)
    for part in parts[::2]:
        if found := re.search(r"\[\[АВТОР:.*|\{\{[<%].*", part):
            sys.exit(f"copy_dou.sh: remove this from the article before copying:\n  {found[0]}")
    parts[::2] = [prose(part) for part in parts[::2]]
    print("".join(parts))
else:
    sys.exit(f"copy_dou.sh: unknown part {what}, expected text, title or desc")
EOF
)

if [[ $print ]]; then
  printf '%s\n' "$out"
else
  printf '%s' "$out" | wl-copy --type text/plain
  echo "Copied ($what, ${#out} characters)." >&2
  [[ $what != text ]] || echo 'On DOU: "Markdown mode" -> Ctrl+V -> "Готово".' >&2
fi
