"""Reading JSON that another program wrote."""

from __future__ import annotations

import json


def loads(text: str | bytes):
    """Like json.loads, with "?" in place of half an emoji.

    A program that cuts texts by length can leave such a half behind, and Python reads it without a
    word. But it can't be written as UTF-8, so everything it got into could be neither saved nor sent.
    """
    value = json.loads(text)
    whole = json.dumps(value, ensure_ascii=False)
    try:
        whole.encode()
    except UnicodeEncodeError:
        return json.loads(whole.encode("utf-8", "replace"))
    return value
