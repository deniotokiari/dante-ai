"""A tiny to-do list CLI. Items are stored in todo.json next to the current directory."""
import json
import sys
from pathlib import Path

STORE = Path("todo.json")


def load() -> list:
    return json.loads(STORE.read_text()) if STORE.exists() else []


def save(items: list) -> None:
    STORE.write_text(json.dumps(items, indent=2))


def add(text: str) -> str:
    items = load()
    items.append({"text": text, "done": False})
    save(items)
    return f"added {len(items)}. {text}"


def render(items: list) -> str:
    if not items:
        return "no items"
    return "\n".join(f"{i}. [{'x' if it['done'] else ' '}] {it['text']}" for i, it in enumerate(items, 1))


def main(argv: list) -> int:
    if len(argv) >= 2 and argv[0] == "add":
        print(add(" ".join(argv[1:])))
        return 0
    if argv == ["list"]:
        print(render(load()))
        return 0
    print("usage: todo.py add <text> | list", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
