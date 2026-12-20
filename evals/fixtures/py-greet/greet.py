"""Greeting helper."""


def greet(name: str) -> str:
    """Return the greeting shown to a user."""
    return f"Helo, {name}!"


if __name__ == "__main__":
    import sys

    print(greet(sys.argv[1] if len(sys.argv) > 1 else "World"))
