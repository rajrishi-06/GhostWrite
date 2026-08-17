"""Reading and writing the user's words.

Two distinct jobs live here:

* **Documents** - what the writer explicitly saves or exports. These go to
  a human-friendly folder (``~/Documents/GhostWrite`` by default).
* **Snapshots** - the rolling autosave and the crash-recovery file. These
  live in the app data directory and are the safety net that makes a
  text-destroying app trustworthy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from app.utils import paths
from app.utils.atomic import write_text_atomic
from app.utils.logging_setup import get_logger

log = get_logger("files")

RECOVERY_NAME = "recovery.txt"
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass(frozen=True)
class Snapshot:
    """A saved piece of writing on disk."""

    path: Path
    modified: datetime
    size: int
    preview: str

    @property
    def name(self) -> str:
        return self.path.name


def slugify(text: str, max_words: int = 6) -> str:
    """Build a filename stem from the opening words of a piece.

    ``"The night was warm and..."`` becomes ``"the-night-was-warm-and"``,
    which is far easier to find later than a bare timestamp.
    """
    words = re.findall(r"[\w']+", text.lower(), flags=re.UNICODE)[:max_words]
    slug = "-".join(words).strip("-")
    slug = _UNSAFE_CHARS.sub("", slug)
    return slug[:60] or "untitled"


class FileHandler:
    """File I/O for documents, autosaves and recovery snapshots."""

    def __init__(self, default_directory: Optional[str | Path] = None):
        """
        Args:
            default_directory: Where saved documents are written. Defaults
                to ``~/Documents/GhostWrite``.
        """
        self.default_directory = (
            Path(default_directory).expanduser()
            if default_directory
            else paths.default_output_dir()
        )

    # ----------------------------------------------------------- documents
    def generate_filename(
        self, extension: str = "md", prefix: str = "", text: str = ""
    ) -> str:
        """Build a timestamped, content-derived filename.

        Args:
            extension: File extension without the dot.
            prefix: Optional explicit stem; overrides the content slug.
            text: Content used to derive a readable stem.

        Returns:
            A filename such as ``2026-08-17-1432-the-night-was-warm.md``.
        """
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
        stem = prefix or slugify(text)
        return f"{stamp}-{stem}.{extension}"

    def save_text(
        self,
        text: str,
        filename: Optional[str] = None,
        directory: Optional[str | Path] = None,
        extension: str = "md",
    ) -> Path:
        """Write ``text`` to a document file atomically.

        Args:
            text: Content to save.
            filename: Optional filename; generated from the text if omitted.
            directory: Optional destination; defaults to the output folder.
            extension: Extension applied when ``filename`` lacks one.

        Returns:
            The path written.

        Raises:
            OSError: if the file could not be written.
        """
        target_dir = Path(directory).expanduser() if directory else self.default_directory

        if filename is None:
            filename = self.generate_filename(extension=extension, text=text)
        elif not Path(filename).suffix:
            filename = f"{filename}.{extension}"

        path = self._unique_path(target_dir / filename)
        write_text_atomic(path, text)
        log.info("Saved %d characters to %s", len(text), path)
        return path

    def export(self, text: str, path: str | Path, title: str = "") -> Path:
        """Write ``text`` to an explicit path, adding front matter for Markdown.

        Args:
            text: Content to export.
            path: Destination chosen by the user.
            title: Optional heading inserted into Markdown exports.

        Returns:
            The path written.
        """
        path = Path(path).expanduser()
        body = text

        if path.suffix.lower() in {".md", ".markdown"} and title:
            body = f"# {title}\n\n{text}"

        write_text_atomic(path, body)
        log.info("Exported %d characters to %s", len(text), path)
        return path

    def load_text(self, filepath: str | Path) -> str:
        """Read a text file.

        Raises:
            OSError: if the file could not be read.
        """
        try:
            return Path(filepath).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return Path(filepath).read_text(encoding="utf-8", errors="replace")

    @staticmethod
    def _unique_path(path: Path) -> Path:
        """Return ``path``, or ``name-2.ext`` etc. if it already exists."""
        if not path.exists():
            return path
        for counter in range(2, 1000):
            candidate = path.with_name(f"{path.stem}-{counter}{path.suffix}")
            if not candidate.exists():
                return candidate
        return path.with_name(f"{path.stem}-{datetime.now():%H%M%S}{path.suffix}")

    # ----------------------------------------------------------- snapshots
    def save_recovery(self, text: str, directory: Optional[str | Path] = None) -> Path:
        """Overwrite the crash-recovery snapshot.

        A single rolling file rather than a pile of timestamped ones: the
        writer only ever wants the most recent state back.
        """
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        path = target / RECOVERY_NAME
        write_text_atomic(path, text)
        return path

    def read_recovery(self, directory: Optional[str | Path] = None) -> Optional[str]:
        """Return the recovery snapshot's contents, or ``None`` if absent/empty."""
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        path = target / RECOVERY_NAME
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        return content if content.strip() else None

    def recovery_timestamp(self, directory: Optional[str | Path] = None) -> Optional[datetime]:
        """Return when the recovery snapshot was last written."""
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        path = target / RECOVERY_NAME
        try:
            return datetime.fromtimestamp(path.stat().st_mtime)
        except OSError:
            return None

    def clear_recovery(self, directory: Optional[str | Path] = None) -> bool:
        """Delete the recovery snapshot once its contents are safely saved."""
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        return self.delete_file(target / RECOVERY_NAME)

    def archive_snapshot(self, text: str, directory: Optional[str | Path] = None) -> Path:
        """Keep a dated copy of a finished session alongside the recovery file."""
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        name = datetime.now().strftime("session-%Y-%m-%d-%H%M%S.txt")
        path = target / name
        write_text_atomic(path, text)
        return path

    def list_session_files(self, directory: Optional[str | Path] = None) -> List[Snapshot]:
        """List saved snapshots, newest first."""
        target = Path(directory).expanduser() if directory else paths.sessions_dir()
        if not target.is_dir():
            return []

        snapshots: List[Snapshot] = []
        for path in target.iterdir():
            if path.suffix.lower() not in {".txt", ".md"} or not path.is_file():
                continue
            try:
                stat = path.stat()
                head = path.read_text(encoding="utf-8", errors="replace")[:160]
            except OSError:
                continue
            snapshots.append(
                Snapshot(
                    path=path,
                    modified=datetime.fromtimestamp(stat.st_mtime),
                    size=stat.st_size,
                    preview=" ".join(head.split()),
                )
            )

        return sorted(snapshots, key=lambda item: item.modified, reverse=True)

    def delete_file(self, filepath: str | Path) -> bool:
        """Delete a file, returning whether it was there to delete."""
        try:
            Path(filepath).unlink()
            return True
        except OSError:
            return False
