import asyncio
import contextlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


class InvalidFileNameError(ValueError):
    pass


@dataclass(frozen=True)
class StoredFile:
    # 루트 기준 상대 경로, `/` 구분
    path: str
    size: int


class MediaDirectory:
    """한 디렉터리 아래(하위 폴더 포함)의 미디어 파일을 찾고 쓰고 지운다.

    루트 밖을 가리키는 경로, 숨김 파일, 허용하지 않은 확장자는 없는 파일로 본다.
    """

    def __init__(self, root: Path, extensions: frozenset[str]) -> None:
        self._root = root
        self._extensions = extensions

    async def find(self, name: str) -> Path | None:
        return await asyncio.to_thread(self._find, name)

    async def list_files(self) -> list[StoredFile]:
        return await asyncio.to_thread(self._list_files)

    async def write(self, name: str, data: bytes) -> None:
        await asyncio.to_thread(self._write, self._target(name), data)

    async def write_content(self, directory: str, name: str, key: str, data: bytes) -> str:
        """`directory/name` 에 쓴다. 이름에 `key` 가 든 파일이 있으면 쓰지 않고 그 경로를 준다.

        `key` 는 내용 해시라 같은 내용은 한 번만 저장된다. 루트 기준 상대 경로를 준다.
        """
        prefix = f"{directory}/" if directory else ""
        target = self._target(f"{prefix}{name}")
        return await asyncio.to_thread(self._write_content, target, key, data)

    async def delete(self, name: str) -> bool:
        path = await self.find(name)
        if path is None:
            return False
        await asyncio.to_thread(path.unlink)
        return True

    def _find(self, name: str) -> Path | None:
        root = self._root.resolve()
        path = (root / name).resolve()
        if (
            not path.is_relative_to(root)
            or path.name.startswith(".")
            or path.suffix.lower() not in self._extensions
            or not path.is_file()
        ):
            return None
        return path

    def _list_files(self) -> list[StoredFile]:
        root = self._root.resolve()
        if not root.is_dir():
            return []
        return [
            StoredFile(path=path.relative_to(root).as_posix(), size=path.stat().st_size)
            for path in sorted(root.rglob("*"))
            if path.is_file()
            and path.suffix.lower() in self._extensions
            and not any(part.startswith(".") for part in path.relative_to(root).parts)
        ]

    def _target(self, name: str) -> Path:
        parts = Path(name).parts
        if (
            not parts
            or Path(name).is_absolute()
            or any(part in {".", ".."} or part.startswith(".") for part in parts)
            or Path(name).suffix.lower() not in self._extensions
        ):
            raise InvalidFileNameError(name)
        root = self._root.resolve()
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise InvalidFileNameError(name)
        return path

    def _write_content(self, target: Path, key: str, data: bytes) -> str:
        root = self._root.resolve()
        if target.parent.is_dir():
            existing = next(
                (p for p in target.parent.glob(f"*{key}{target.suffix}") if p.is_file()), None
            )
            if existing is not None:
                return existing.relative_to(root).as_posix()
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.stem}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
            # 대상이 있으면 실패하므로 같은 내용을 동시에 올려도 한 파일만 남는다.
            with contextlib.suppress(FileExistsError):
                os.link(temp, target)
            return target.relative_to(root).as_posix()
        finally:
            Path(temp).unlink(missing_ok=True)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 쓰는 도중 실패해도 반쯤 잘린 파일이 남지 않게 임시 파일을 바꿔 끼운다.
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
            os.replace(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
