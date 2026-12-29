"""text: untrusted text (a submission's fields, Hub data, answers, the judge's
words) made safe to show in a GitHub comment.

    one_line     any text as one line, without invisible characters
    escape       one_line, for Markdown (a paragraph or a table cell)
    escape_html  one_line, for an HTML block, where Markdown is not read
"""

from __future__ import annotations

import html
import re

LONGEST = 300  # characters that escape keeps, unless told otherwise

# What GitHub reads as Markdown, HTML, a link, math, a mention or an emoji. An
# underscore inside a word and a colon before a space are plain text.
_MARKUP = re.compile(r"(?<=www)\.|:(?=\S)|(?<![^\W_])_|_(?![^\W_])|[#$&*<>@\[\\\]`|~]", re.IGNORECASE)


def one_line(text) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())


def shorten(text: str, limit: int | None) -> str:
    """The first `limit` characters, with … if that cut the text."""
    return text if limit is None or len(text) <= limit else text[:limit] + "…"


def _entity(found: re.Match) -> str:
    entity = f"&#{ord(found[0])};"
    # GitHub looks for math, mentions, issues and emoji after it decodes the
    # entities: a tag around the first and a zero-width space in the others stop it.
    if found[0] == "$":
        return f"<span>{entity}</span>"
    return entity + "&#8203;" if found[0] in "#@:" else entity


def escape(text, limit: int = LONGEST) -> str:
    return _MARKUP.sub(_entity, shorten(one_line(text), limit))


def escape_html(text) -> str:
    return html.escape(one_line(text))
