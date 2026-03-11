import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

from src.config.constants import SUPPORTED_FILE_EXTENSIONS, MAX_DOCUMENT_SIZE_MB


@dataclass
class LoadedDocument:
    content: str
    filename: str
    file_type: str
    file_size_bytes: int
    content_hash: str
    metadata: dict = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return len(self.content.strip()) == 0


class DocumentLoadError(Exception):
    pass


class DocumentLoader:
    def _validate_file(self, path: Path) -> None:
        if not path.exists():
            raise DocumentLoadError(f"File not found: {path}")
        if not path.is_file():
            raise DocumentLoadError(f"Not a file: {path}")
        if path.suffix.lower() not in SUPPORTED_FILE_EXTENSIONS:
            raise DocumentLoadError(
                f"Unsupported file type: {path.suffix}. Supported: {SUPPORTED_FILE_EXTENSIONS}"
            )
        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > MAX_DOCUMENT_SIZE_MB:
            raise DocumentLoadError(f"File too large: {size_mb:.1f}MB. Max: {MAX_DOCUMENT_SIZE_MB}MB")

    def _compute_hash(self, content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def _load_pdf(self, path: Path) -> str:
        reader = PdfReader(str(path))
        pages = []
        for page_num, page in enumerate(reader.pages):
            text = page.extract_text()
            if text and text.strip():
                pages.append(f"[Page {page_num + 1}]\n{text.strip()}")
        return "\n\n".join(pages)

    def _load_html(self, path: Path) -> str:
        raw = path.read_text(encoding="utf-8", errors="replace")
        soup = BeautifulSoup(raw, "html.parser")

        for element in soup(["script", "style", "nav", "footer", "header"]):
            element.decompose()

        text = soup.get_text(separator="\n", strip=True)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return "\n".join(lines)

    def _load_text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")

    def _load_markdown(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")

    def load(self, path: Path) -> LoadedDocument:
        self._validate_file(path)
        suffix = path.suffix.lower()

        loader_map = {
            ".pdf": self._load_pdf,
            ".html": self._load_html,
            ".htm": self._load_html,
            ".md": self._load_markdown,
            ".txt": self._load_text,
        }

        loader = loader_map.get(suffix)
        if not loader:
            raise DocumentLoadError(f"No loader registered for: {suffix}")

        content = loader(path)
        content_hash = self._compute_hash(content)

        return LoadedDocument(
            content=content,
            filename=path.name,
            file_type=suffix.lstrip("."),
            file_size_bytes=path.stat().st_size,
            content_hash=content_hash,
            metadata={
                "source_path": str(path.absolute()),
                "file_extension": suffix,
            },
        )

    def load_from_bytes(self, content: bytes, filename: str, file_type: str) -> LoadedDocument:
        suffix = f".{file_type}" if not file_type.startswith(".") else file_type
        if suffix not in SUPPORTED_FILE_EXTENSIONS:
            raise DocumentLoadError(f"Unsupported file type: {suffix}")

        if suffix == ".pdf":
            import io
            reader = PdfReader(io.BytesIO(content))
            pages = []
            for page_num, page in enumerate(reader.pages):
                text = page.extract_text()
                if text and text.strip():
                    pages.append(f"[Page {page_num + 1}]\n{text.strip()}")
            text_content = "\n\n".join(pages)
        elif suffix in (".html", ".htm"):
            raw = content.decode("utf-8", errors="replace")
            soup = BeautifulSoup(raw, "html.parser")
            for element in soup(["script", "style", "nav", "footer", "header"]):
                element.decompose()
            text_content = soup.get_text(separator="\n", strip=True)
        else:
            text_content = content.decode("utf-8", errors="replace")

        content_hash = self._compute_hash(text_content)
        return LoadedDocument(
            content=text_content,
            filename=filename,
            file_type=file_type.lstrip("."),
            file_size_bytes=len(content),
            content_hash=content_hash,
            metadata={"source": "upload"},
        )
