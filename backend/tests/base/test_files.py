from pathlib import Path

import pytest

from src.infrastructure.files import InvalidFileNameError, MediaDirectory

EXTENSIONS = frozenset({".png"})


@pytest.mark.parametrize(
    "name",
    ["../secret.png", "a/../../secret.png", "/etc/hosts", ".hidden.png", "a/b.txt", "a/x.png"],
)
async def test_media_hides_files_outside_or_not_allowed(tmp_path: Path, name: str) -> None:
    root = tmp_path / "medias"
    (root / "a").mkdir(parents=True)
    (root / "a" / "b.txt").write_text("x")
    (root / ".hidden.png").write_bytes(b"x")
    (tmp_path / "secret.png").write_bytes(b"x")

    assert await MediaDirectory(root, EXTENSIONS).find(name) is None


async def test_media_finds_file_in_subdirectory(tmp_path: Path) -> None:
    (tmp_path / "play").mkdir()
    (tmp_path / "play" / "Graph.PNG").write_bytes(b"x")

    assert (
        await MediaDirectory(tmp_path, EXTENSIONS).find("play/Graph.PNG")
        == (tmp_path / "play" / "Graph.PNG").resolve()
    )


async def test_media_rejects_symlink_out_of_root(tmp_path: Path) -> None:
    root = tmp_path / "medias"
    root.mkdir()
    (tmp_path / "secret.png").write_bytes(b"x")
    (root / "link.png").symlink_to(tmp_path / "secret.png")

    assert await MediaDirectory(root, EXTENSIONS).find("link.png") is None


@pytest.mark.parametrize(
    "name", ["", "../x.png", "a/../../x.png", "/etc/x.png", ".hidden.png", "a/.b/x.png", "x.txt"]
)
async def test_media_write_rejects_paths_outside_or_not_allowed(tmp_path: Path, name: str) -> None:
    with pytest.raises(InvalidFileNameError):
        await MediaDirectory(tmp_path, EXTENSIONS).write(name, b"x")

    assert list(tmp_path.iterdir()) == []


async def test_media_write_list_delete(tmp_path: Path) -> None:
    media = MediaDirectory(tmp_path / "medias", EXTENSIONS)

    assert await media.list_files() == []
    await media.write("a/b.png", b"old")
    await media.write("a/b.png", b"new")
    (tmp_path / "medias" / "a" / ".c.png").write_bytes(b"x")

    assert [(f.path, f.size) for f in await media.list_files()] == [("a/b.png", 3)]
    assert (tmp_path / "medias" / "a" / "b.png").read_bytes() == b"new"
    assert await media.delete("a/b.png") is True
    assert await media.delete("a/b.png") is False


async def test_media_write_content_reuses_file_with_same_key(tmp_path: Path) -> None:
    media = MediaDirectory(tmp_path, EXTENSIONS)

    first = await media.write_content("a", "day1-k1.png", "k1", b"one")
    again = await media.write_content("a", "day2-k1.png", "k1", b"one")
    other = await media.write_content("a", "day2-k2.png", "k2", b"two")

    assert (first, again, other) == ("a/day1-k1.png", "a/day1-k1.png", "a/day2-k2.png")
    assert sorted(p.name for p in (tmp_path / "a").iterdir()) == ["day1-k1.png", "day2-k2.png"]
