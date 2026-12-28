from pathlib import Path


def secret(name: str) -> str:
    return (Path("/run/secrets") / name).read_text().strip()
