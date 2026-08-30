from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

MAX_TEXT_BYTES = 1024 * 1024
MAX_DOCUMENT_BYTES = 50 * 1024 * 1024
MAX_DOCX_XML_BYTES = 5 * 1024 * 1024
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
    if path.suffix.lower() == ".docx":
        return _extract_docx(path, size)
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


def _extract_docx(path: Path, size: int) -> TextExtraction:
    if size > MAX_DOCUMENT_BYTES:
        return TextExtraction("too_large", error=f"exceeds {MAX_DOCUMENT_BYTES} byte limit")
    try:
        with ZipFile(path) as archive:
            try:
                info = archive.getinfo("word/document.xml")
            except KeyError:
                return TextExtraction("invalid_document", error="word/document.xml is missing")
            if info.file_size > MAX_DOCX_XML_BYTES:
                return TextExtraction(
                    "too_large", error=f"document XML exceeds {MAX_DOCX_XML_BYTES} byte limit"
                )
            data = archive.read(info)
        root = ElementTree.parse(BytesIO(data)).getroot()
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs: list[str] = []
        for paragraph in root.iter(f"{namespace}p"):
            text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t"))
            if text:
                paragraphs.append(text)
        content = "\n".join(paragraphs)
        if len(content.encode("utf-8")) > MAX_TEXT_BYTES:
            return TextExtraction("too_large", error="extracted text exceeds limit")
        return TextExtraction("extracted", content)
    except (BadZipFile, ElementTree.ParseError, OSError) as error:
        return TextExtraction("invalid_document", error=str(error))
