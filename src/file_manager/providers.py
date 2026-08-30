import os
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Iterator, Protocol


class StorageProvider(Protocol):
    provider_type: str
    provider_key: str
    location: Path
    errors: list[str]
    skipped: int

    def iter_files(self) -> Iterator[tuple[Path, str]]: ...
    def item_id(self, stat: os.stat_result) -> str: ...
    def open_uri(self, path: Path) -> str: ...


@dataclass
class FileSystemProvider:
    location: Path
    provider_type: str = "filesystem"
    exclusions: tuple[str, ...] = ()
    errors: list[str] = field(default_factory=list, init=False)
    skipped: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        self.location = self.location.expanduser().resolve(strict=True)
        if not self.location.is_dir():
            raise ValueError(f"scan root is not a directory: {self.location}")
        if self.provider_type not in {"filesystem", "smb"}:
            raise ValueError(f"unsupported filesystem provider type: {self.provider_type}")
        self.exclusions = tuple(pattern.strip() for pattern in self.exclusions if pattern.strip())

    @property
    def provider_key(self) -> str:
        return str(self.location)

    def _excluded(self, relative: str) -> bool:
        candidate = PurePosixPath(relative)
        return any(candidate.match(pattern) for pattern in self.exclusions)

    def iter_files(self) -> Iterator[tuple[Path, str]]:
        def onerror(error: OSError) -> None:
            self.errors.append(f"directory: {error}")

        for directory, dirnames, filenames in os.walk(
            self.location, followlinks=False, onerror=onerror
        ):
            kept_directories: list[str] = []
            for name in sorted(dirnames):
                path = Path(directory, name)
                relative = path.relative_to(self.location).as_posix()
                if path.is_symlink():
                    self.skipped += 1
                elif not self._excluded(relative) and not self._excluded(f"{relative}/"):
                    kept_directories.append(name)
            dirnames[:] = kept_directories
            for filename in sorted(filenames):
                path = Path(directory, filename)
                relative = path.relative_to(self.location).as_posix()
                if self._excluded(relative):
                    continue
                if path.is_symlink() or not path.is_file():
                    self.skipped += 1
                    continue
                yield path, relative

    def item_id(self, stat: os.stat_result) -> str:
        return f"{stat.st_dev}:{stat.st_ino}"

    def open_uri(self, path: Path) -> str:
        return path.resolve().as_uri()
