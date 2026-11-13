from typing import Protocol


class ObjectStorage(Protocol):
    def upload(self, data: bytes, *, filename: str, content_type: str, folder: str) -> dict:
        """Return {url, public_id, bytes}."""
