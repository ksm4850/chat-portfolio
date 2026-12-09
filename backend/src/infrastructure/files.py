import asyncio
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

    async def write_new(self, directory: str, stem: str, suffix: str, data: bytes) -> str:
        """`directory/stem{suffix}` 에 쓴다. 이미 있으면 `stem-1`, `stem-2` 처럼 비는 이름을 찾는다.

        쓴 파일의 루트 기준 상대 경로를 돌려준다. 기존 파일은 덮어쓰지 않는다.
        """
        prefix = f"{directory}/" if directory else ""
        target = self._target(f"{prefix}{stem}{suffix}")
        return await asyncio.to_thread(self._write_new, target, stem, suffix, data)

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

    def _write_new(self, target: Path, stem: str, suffix: str, data: bytes) -> str:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=f".{stem}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
            for n in range(1000):
                path = target if n == 0 else target.with_name(f"{stem}-{n}{suffix}")
                try:
                    # link 는 대상이 있으면 실패하므로 동시에 올려도 서로 덮어쓰지 않는다.
                    os.link(temp, path)
                except FileExistsError:
                    continue
                return path.relative_to(self._root.resolve()).as_posix()
            raise FileExistsError(target)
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
