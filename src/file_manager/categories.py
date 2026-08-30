from pathlib import Path

CATEGORIES: dict[str, set[str]] = {
    "documents": {".doc", ".docx", ".epub", ".md", ".odt", ".pdf", ".rtf", ".txt"},
    "images": {".avif", ".bmp", ".gif", ".heic", ".jpeg", ".jpg", ".png", ".svg", ".tiff", ".webp"},
    "audio": {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".wav"},
    "video": {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".webm"},
    "archives": {".7z", ".bz2", ".gz", ".rar", ".tar", ".tgz", ".zip"},
    "code": {".c", ".cpp", ".css", ".go", ".html", ".java", ".js", ".json", ".py", ".rs", ".sh", ".ts", ".tsx", ".yaml", ".yml"},
    "spreadsheets": {".csv", ".ods", ".xls", ".xlsx"},
    "presentations": {".odp", ".ppt", ".pptx"},
}


def categorize(path: Path) -> tuple[str, str]:
    extension = path.suffix.lower()
    for category, extensions in CATEGORIES.items():
        if extension in extensions:
            return category, f"extension:{extension}"
    return "other", "fallback:unknown-extension"
