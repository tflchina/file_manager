from dataclasses import dataclass
from pathlib import Path

MAX_TEXT_BYTES = 1024 * 1024
TEXT_EXTENSIONS = {
    ".css", ".csv", ".html", ".js", ".json", ".md", ".py", ".rst",
    ".toml", ".ts", ".tsv", ".txt", ".yaml", ".yml",
}


@dataclass(frozen=True)
class TextExtraction:
    status: str
    content: str = ""
    error: str | None = None


def extract_text(path: Path, size: int) -> TextExtraction:
    if path.suffix.lower() not in TEXT_EXTENSIONS:
        return TextExtraction("unsupported")
    if size > MAX_TEXT_BYTES:
        return TextExtraction("too_large", error=f"exceeds {MAX_TEXT_BYTES} byte limit")
    with path.open("rb") as stream:
        data = stream.read(MAX_TEXT_BYTES + 1)
    if len(data) > MAX_TEXT_BYTES:
        return TextExtraction("too_large", error=f"exceeds {MAX_TEXT_BYTES} byte limit")
    if b"\x00" in data:
        return TextExtraction("binary", error="contains NUL bytes")
    try:
        return TextExtraction("extracted", data.decode("utf-8"))
    except UnicodeDecodeError as error:
        return TextExtraction("decode_error", error=str(error))
