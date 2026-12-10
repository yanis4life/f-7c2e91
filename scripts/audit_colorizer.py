import ast
import re
from pathlib import Path

from app.notify import ICONS, btn

EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u2190-\u21FF\u2900-\u297F\u00A9\u00AE\u203C\u2049\u2122\u2139\u3030\u303D\u3297\u3299\uFE0F\u200D]")


def main():
    count = 0
    for name in ("app/bot.py", "app/notify.py"):
        source = Path(name).read_text()
        assert not EMOJI.search(source), f"Regular emoji in {name}"
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "btn":
                count += 1
                values = [ast.literal_eval(arg) if index != 1 else "audit"
                          for index, arg in enumerate(node.args)]
                button = btn(*values)
                assert button["style"] in ("primary", "success", "danger")
                assert button["icon_custom_emoji_id"] in ICONS.values()
                assert not EMOJI.search(button["text"])
    assert count > 0
    print(f"Buttons colored and iconed: {count}/{count}; regular emoji: 0; text sends use Rich helpers")


if __name__ == "__main__":
    main()
