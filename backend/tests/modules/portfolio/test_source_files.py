import re
import shutil
import unicodedata
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
from dependency_injector import providers
from fastapi.testclient import TestClient

from src.core.exceptions import AppError
from src.interfaces.dependencies import get_current_superuser
from src.modules.knowledge.schema import DocumentDraft
from src.modules.portfolio.exceptions import (
    InvalidMediaPathError,
    InvalidPortfolioSourceError,
    MediaTooLargeError,
    PortfolioNotIngestedError,
    SourceFileNotFoundError,
)
from src.modules.portfolio.service import MEDIA_DIR, MEDIA_MAX_BYTES, PortfolioService
from src.modules.users.schema import UserRead
from tests.modules.portfolio.support import (
    SAMPLE,
    FakeKnowledge,
    content_source,
    portfolio_service,
)

FILE = "relay-decisions.md"
NOTE = "platform-note.md"


class FailingKnowledge(FakeKnowledge):
    def __init__(self) -> None:
        super().__init__()
        self.fail = False

    async def replace_documents(
        self, character_id: uuid.UUID, source_prefix: str, drafts: Sequence[DocumentDraft]
    ) -> int:
        if self.fail:
            raise AppError("임베딩 실패")
        return await super().replace_documents(character_id, source_prefix, drafts)


@pytest.fixture
def media_dir(tmp_path: Path) -> Path:
    return Path(shutil.copytree(SAMPLE / MEDIA_DIR, tmp_path / MEDIA_DIR))


@pytest.fixture
def knowledge() -> FakeKnowledge:
    return FakeKnowledge()


@pytest.fixture
async def service(knowledge: FakeKnowledge, media_dir: Path) -> PortfolioService:
    service = portfolio_service(knowledge, media_dir)
    await service.ingest(content_source())
    knowledge.replaced.clear()
    return service


async def test_source_is_stored_when_ingested(service: PortfolioService) -> None:
    source = await service.load_source()

    assert source == content_source()


async def test_no_source_before_first_ingest() -> None:
    with pytest.raises(PortfolioNotIngestedError):
        await portfolio_service().reingest()


async def test_source_files_list_tabs_and_notes(service: PortfolioService) -> None:
    files = {f.file: f for f in await service.list_source_files()}

    decisions = files[FILE]
    assert decisions.source == "portfolio:" + FILE
    assert (decisions.kind, decisions.project_id, decisions.tab_id) == ("tab", "relay", "decisions")
    note = files[NOTE]
    assert (note.kind, note.project_id, note.tab_id, note.tab_label) == (
        "note",
        "platform",
        None,
        None,
    )
    assert note.title == "대표 프로젝트인 이유"
    assert decisions.title == "기술적 고민"
    assert not any(f.project_id == "legacy" for f in files.values())


async def test_update_saves_source_and_reingests(
    service: PortfolioService, knowledge: FakeKnowledge
) -> None:
    content = "## 1. 새 고민\n\n바꾼 본문이다.\n"

    result = await service.update_source_file(FILE, content)

    [(_, drafts)] = knowledge.replaced
    assert result.documents == len(drafts)
    draft = next(d for d in drafts if d.source == "portfolio:" + FILE)
    assert [c.content for c in draft.chunks] == ["바꾼 본문이다."]
    assert (await service.read_source_file(FILE)).content == content


async def test_note_is_editable(service: PortfolioService, knowledge: FakeKnowledge) -> None:
    await service.update_source_file(NOTE, "# 노트\n\n## 이유\n\n바꾼 이유다.\n")

    [(_, drafts)] = knowledge.replaced
    note = next(d for d in drafts if d.source == "portfolio:" + NOTE)
    assert [c.content for c in note.chunks] == ["바꾼 이유다."]


async def test_failed_ingest_keeps_source(media_dir: Path) -> None:
    knowledge = FailingKnowledge()
    service = portfolio_service(knowledge, media_dir)
    await service.ingest(content_source())
    original = (await service.read_source_file(FILE)).content
    knowledge.fail = True

    with pytest.raises(AppError):
        await service.update_source_file(FILE, "## 바뀐 내용\n\n본문\n")

    assert (await service.read_source_file(FILE)).content == original


@pytest.mark.parametrize("file", ["nope.md", "../sample/relay-decisions.md", "projects.json"])
async def test_only_catalog_files_are_editable(service: PortfolioService, file: str) -> None:
    with pytest.raises(SourceFileNotFoundError):
        await service.update_source_file(file, "내용")

    assert file not in (await service.load_source()).files


async def test_catalog_update_creates_empty_md_for_new_tab(service: PortfolioService) -> None:
    catalog = await service.read_catalog()
    relay = next(p for p in catalog.projects if p.id == "relay")
    relay.tabs.append(relay.tabs[0].model_copy(update={"id": "retro", "file": "relay-retro.md"}))

    await service.update_catalog(catalog)

    assert (await service.read_source_file("relay-retro.md")).content == ""
    assert (await service.get_project("relay")).tabs[-1].id == "retro"


async def test_catalog_update_keeps_md_of_removed_tab(service: PortfolioService) -> None:
    catalog = await service.read_catalog()
    relay = next(p for p in catalog.projects if p.id == "relay")
    relay.tabs = relay.tabs[:1]

    await service.update_catalog(catalog)

    assert FILE not in [f.file for f in await service.list_source_files()]
    assert FILE in (await service.load_source()).files


async def test_invalid_catalog_is_not_saved(service: PortfolioService) -> None:
    catalog = await service.read_catalog()
    legacy = next(p for p in catalog.projects if p.id == "legacy")
    legacy.notes = ["legacy-note.md"]

    with pytest.raises(InvalidPortfolioSourceError):
        await service.update_catalog(catalog)

    assert (await service.read_catalog()) == content_source().catalog


async def test_overlapping_anchor_is_rejected_before_memory_changes(
    service: PortfolioService, knowledge: FakeKnowledge
) -> None:
    catalog = await service.read_catalog()
    relay = next(p for p in catalog.projects if p.id == "relay")
    # 프로젝트 relay 의 탭 "x-overview" 와 프로젝트 "relay-x" 의 탭 "overview" 는 anchor 가 같다.
    relay.tabs.append(relay.tabs[0].model_copy(update={"id": "x-overview", "file": FILE}))
    catalog.projects.append(
        relay.model_copy(update={"id": "relay-x", "tabs": [relay.tabs[0]], "notes": []})
    )

    with pytest.raises(InvalidPortfolioSourceError, match="relay-x-overview-1"):
        await service.update_catalog(catalog)

    assert knowledge.replaced == []
    assert (await service.read_catalog()) == content_source().catalog


async def test_media_save_list_delete(service: PortfolioService, media_dir: Path) -> None:
    saved = await service.save_media("new/shot.png", b"png")

    assert saved.path == "new/shot.png"
    assert (media_dir / "new" / "shot.png").read_bytes() == b"png"
    assert [m.path for m in await service.list_media()] == ["new/shot.png", "sample/diagram.png"]

    await service.delete_media("new/shot.png")

    assert not (media_dir / "new" / "shot.png").exists()


async def test_upload_names_by_content_and_reuses_same_content(
    service: PortfolioService, media_dir: Path
) -> None:
    nfd_dir = unicodedata.normalize("NFD", "../.x/ 한글 폴더 /")
    first = await service.upload_media("relay", "스크린샷 1.PNG", b"one")
    same = await service.upload_media("relay", "다른 이름.png", b"one")
    other = await service.upload_media("relay", "스크린샷 1.PNG", b"two")
    nested = await service.upload_media(nfd_dir, "a.png", b"three")

    assert re.fullmatch(r"relay/\d{8}-[0-9a-f]{12}\.png", first.path)
    assert same.path == first.path
    assert other.path != first.path
    assert (media_dir / first.path).read_bytes() == b"one"
    assert (media_dir / other.path).read_bytes() == b"two"
    assert nested.path.startswith("x/한글-폴더/")
    assert unicodedata.is_normalized("NFC", nested.path)
    assert len(list((media_dir / "relay").iterdir())) == 2


async def test_media_paths_are_compared_as_nfc(service: PortfolioService) -> None:
    saved = await service.save_media("한글/그림.png", b"x")
    nfd = unicodedata.normalize("NFD", saved.path)

    assert (await service.media_file(nfd)).name == "그림.png"
    await service.delete_media(nfd)
    assert [m.path for m in await service.list_media()] == ["sample/diagram.png"]


@pytest.mark.parametrize("filename", ["x.svg", "x", "x.png.exe"])
async def test_upload_rejects_extension(service: PortfolioService, filename: str) -> None:
    with pytest.raises(InvalidMediaPathError):
        await service.upload_media("", filename, b"x")


async def test_media_lists_references(service: PortfolioService) -> None:
    used = await service.upload_media("relay", "used.png", b"x")
    unused = await service.upload_media("relay", "unused.png", b"y")
    await service.update_source_file(FILE, f"## 그림\n\n![구성](medias/{used.path})\n")

    media = {m.path: m.references for m in await service.list_media()}

    assert media["sample/diagram.png"] == ["catalog", "infra-overview.md"]
    assert media[used.path] == [FILE]
    assert media[unused.path] == []


@pytest.mark.parametrize("path", ["../x.png", "a/.hidden.png", "a/x.svg", "/abs.png", "a/x"])
async def test_media_rejects_bad_path(service: PortfolioService, path: str) -> None:
    with pytest.raises(InvalidMediaPathError):
        await service.save_media(path, b"x")


async def test_media_rejects_too_large(service: PortfolioService) -> None:
    with pytest.raises(MediaTooLargeError):
        await service.save_media("big.png", b"x" * (MEDIA_MAX_BYTES + 1))


def _admin() -> UserRead:
    now = datetime.now(UTC)
    return UserRead(
        id=uuid.uuid4(),
        email="admin@example.com",
        full_name=None,
        is_active=True,
        is_superuser=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def api(app, container, client: TestClient, service: PortfolioService) -> TestClient:
    container.portfolio.service.override(providers.Object(service))
    app.dependency_overrides[get_current_superuser] = _admin
    return client


def test_admin_source_file_api(api: TestClient) -> None:
    listed = api.get("/api/v1/admin/portfolio/files").json()
    assert {"file", "source", "kind", "title", "projectId", "projectTitle", "tabId"} <= set(
        listed[0]
    )

    read = api.get(f"/api/v1/admin/portfolio/files/{FILE}").json()
    assert read["content"] == (SAMPLE / FILE).read_text(encoding="utf-8")

    saved = api.put(f"/api/v1/admin/portfolio/files/{FILE}", json={"content": "## 제목\n\n본문"})
    assert saved.status_code == 200
    assert set(saved.json()) == {"projects", "documents", "sections", "chunks"}

    missing = api.put("/api/v1/admin/portfolio/files/nope.md", json={"content": "x"})
    assert missing.json()["error"]["code"] == "source_file_not_found"

    assert api.post("/api/v1/admin/portfolio/ingest").status_code == 200


def test_admin_catalog_api(api: TestClient) -> None:
    catalog = api.get("/api/v1/admin/portfolio/catalog").json()
    assert catalog["projects"][0]["tabs"][0]["file"] == "platform-overview.md"

    catalog["profile"]["name"] = "새 이름"
    assert api.put("/api/v1/admin/portfolio/catalog", json=catalog).status_code == 200
    assert api.get("/api/v1/portfolio").json()["profile"]["name"] == "새 이름"

    catalog["projects"][0]["tabs"][0]["file"] = "../밖.md"
    invalid = api.put("/api/v1/admin/portfolio/catalog", json=catalog)
    assert invalid.status_code == 422


def test_admin_media_api(api: TestClient) -> None:
    uploaded = api.put(
        "/api/v1/admin/portfolio/medias/new/shot.png",
        files={"file": ("shot.png", b"png", "image/png")},
    )
    assert uploaded.json() == {"path": "new/shot.png", "size": 3, "references": []}
    assert api.get("/api/v1/portfolio/medias/new/shot.png").content == b"png"
    assert "new/shot.png" in [m["path"] for m in api.get("/api/v1/admin/portfolio/medias").json()]

    created = api.post(
        "/api/v1/admin/portfolio/medias",
        data={"dir": "relay"},
        files={"file": ("shot.png", b"png", "image/png")},
    )
    assert created.status_code == 201
    assert created.json()["path"].startswith("relay/")
    again = api.post(
        "/api/v1/admin/portfolio/medias",
        data={"dir": "relay"},
        files={"file": ("other.png", b"png", "image/png")},
    )
    assert again.json()["path"] == created.json()["path"]

    bad = api.put(
        "/api/v1/admin/portfolio/medias/x.svg", files={"file": ("x.svg", b"<svg/>", "image/svg")}
    )
    assert bad.json()["error"]["code"] == "invalid_media_path"

    assert api.delete("/api/v1/admin/portfolio/medias/new/shot.png").status_code == 204
    assert api.delete("/api/v1/admin/portfolio/medias/new/shot.png").status_code == 404
