import asyncio
import hashlib
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

_SEGMENT = re.compile(r"[A-Za-z0-9_-]{1,128}")
_MAX_BODY_BYTES = 4_000_000


class ArtifactUnavailable(Exception):
    """The selected article body could not be read safely."""


class _Manifest(BaseModel):
    id: str
    job_id: str
    kind: Literal["article_source"]
    size_bytes: int = Field(ge=1, le=_MAX_BODY_BYTES)
    checksum_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    storage_key: str


class ArtifactReader:
    """Read article bodies written by the project's local artifact store."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @staticmethod
    def _read_file(path: Path, base: Path, limit: int) -> bytes:
        resolved = path.resolve()
        if not resolved.is_relative_to(base) or not resolved.is_file():
            raise ArtifactUnavailable()
        with resolved.open("rb") as file:
            return file.read(limit + 1)

    def _read(self, job_id: str, artifact_id: str) -> str:
        if not _SEGMENT.fullmatch(job_id) or not _SEGMENT.fullmatch(artifact_id):
            raise ArtifactUnavailable()
        relative = Path(job_id) / artifact_id
        directory = (self._root / relative).resolve()
        if not directory.is_relative_to(self._root):
            raise ArtifactUnavailable()
        manifest = _Manifest.model_validate_json(
            self._read_file(directory / "metadata.json", directory, 64_000)
        )
        key = Path(manifest.storage_key)
        if (
            manifest.id != artifact_id
            or manifest.job_id != job_id
            or key.parent != relative
            or key.name == "metadata.json"
        ):
            raise ArtifactUnavailable()
        body = self._read_file(directory / key.name, directory, manifest.size_bytes)
        if (
            len(body) != manifest.size_bytes
            or hashlib.sha256(body).hexdigest() != manifest.checksum_sha256
        ):
            raise ArtifactUnavailable()
        return body.decode("utf-8")

    async def read(self, *, job_id: str, artifact_id: str) -> str:
        try:
            return await asyncio.to_thread(self._read, job_id, artifact_id)
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            raise ArtifactUnavailable() from exc
