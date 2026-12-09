import asyncio
import hashlib
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from src.infrastructure.database import Database
from src.infrastructure.files import InvalidFileNameError, MediaDirectory
from src.infrastructure.logging import get_logger
from src.modules.character.service import CharacterService
from src.modules.knowledge.chunking import split_text
from src.modules.knowledge.schema import ChunkDraft, DocumentDraft
from src.modules.knowledge.service import IMPORTED_SOURCE_PREFIX, KnowledgeService
from src.modules.portfolio.exceptions import (
    InvalidMediaPathError,
    InvalidPortfolioSourceError,
    MediaNotFoundError,
    MediaTooLargeError,
    PortfolioNotIngestedError,
    ProjectNotFoundError,
    SourceFileNotFoundError,
)
from src.modules.portfolio.markdown import ParsedSection, plain_text, split_sections
from src.modules.portfolio.models import PortfolioCatalog, PortfolioSection
from src.modules.portfolio.repository import (
    CATALOG_ID,
    CatalogRepository,
    FileRepository,
    SectionRepository,
)
from src.modules.portfolio.schema import (
    IngestResult,
    MediaRead,
    Portfolio,
    PortfolioSource,
    ProjectDetail,
    ProjectSummary,
    SectionLocation,
    SectionRead,
    SourceCatalog,
    SourceFileContent,
    SourceFileRead,
    SourceProject,
    SourceTab,
    Tab,
    TabDetail,
)

logger = get_logger(__name__)

SOURCE_PREFIX = IMPORTED_SOURCE_PREFIX
# md·카탈로그는 이미지를 `medias/...`(원본 디렉터리 기준 상대 경로)로 가리킨다.
MEDIA_DIR = "medias"
# SVG 는 스크립트를 담을 수 있어 받지 않는다.
MEDIA_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".webm"})
MEDIA_MAX_BYTES = 30 * 1024 * 1024
CATALOG_REFERENCE = "catalog"
_MEDIA_LINK = re.compile(rf"\(\s*<?{MEDIA_DIR}/([^)\s>]+)")
_UNSAFE_NAME = re.compile(r"[^\w.-]+")

# 수집은 포트폴리오 문서 전체를 지우고 다시 넣는다. 동시에 돌면 문서가 겹쳐 들어간다.
_ingest_lock = asyncio.Lock()


class PortfolioService:
    """포트폴리오 원본(DB 의 카탈로그 + md)을 화면 섹션과 캐릭터 기억 청크로 저장하고 읽어 준다."""

    def __init__(
        self,
        db: Database,
        catalog_repository: CatalogRepository,
        file_repository: FileRepository,
        section_repository: SectionRepository,
        knowledge_service: KnowledgeService,
        character_service: CharacterService,
        media: MediaDirectory,
        character_slug: str,
        chunk_size: int,
        chunk_overlap: int,
    ) -> None:
        self._db = db
        self._media = media
        self._catalogs = catalog_repository
        self._files = file_repository
        self._sections = section_repository
        self._knowledge = knowledge_service
        self._characters = character_service
        self._character_slug = character_slug
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    async def ingest(self, source: PortfolioSource) -> IngestResult:
        """`source` 를 원본으로 저장하고 수집한다. 실패하면 원본도 바뀌지 않는다.

        다시 실행해도 결과가 같다. 관리자 화면에서 넣은 기억 문서는 건드리지 않는다.
        """
        character = await self._characters.get_by_slug(self._character_slug)
        rows: list[PortfolioSection] = []
        drafts: list[DocumentDraft] = []
        for project in source.catalog.projects:
            # 탭이 없는 프로젝트는 목록에만 보인다.
            for tab in project.tabs:
                markdown = _markdown(source, tab.file)
                sections = split_sections(markdown, project.id, tab.id)
                rows.extend(
                    PortfolioSection(
                        project_id=project.id,
                        tab=tab.id,
                        anchor=section.anchor,
                        position=position,
                        level=section.level,
                        title=section.title,
                        body=section.body,
                    )
                    for position, section in enumerate(sections)
                )
                drafts.append(self._document(project, tab, markdown, sections))
            for note in project.notes:
                if not project.tabs:
                    raise InvalidPortfolioSourceError(
                        f"탭이 없는 프로젝트에는 노트를 둘 수 없다: {note}"
                    )
                tab = project.tabs[0]
                anchor = next(
                    (r.anchor for r in rows if r.project_id == project.id and r.tab == tab.id),
                    None,
                )
                if anchor is None:
                    raise InvalidPortfolioSourceError(f"노트가 빌릴 섹션이 없다: {note}")
                drafts.append(self._note(project, tab, anchor, note, _markdown(source, note)))

        # anchor 는 `{projectId}-{tabId}-{n}` 이라 다른 프로젝트·탭에서 겹칠 수 있다.
        # 기억 청크를 바꾸기 전에 막아야 화면 섹션과 기억이 어긋나지 않는다.
        seen: set[str] = set()
        for row in rows:
            if row.anchor in seen:
                raise InvalidPortfolioSourceError(
                    f"섹션 위치(anchor)가 겹친다: {row.anchor}. 프로젝트·탭 id 를 바꾼다."
                )
            seen.add(row.anchor)

        chunks = await self._knowledge.replace_documents(character.id, SOURCE_PREFIX, drafts)
        async with self._db.transaction() as session:
            data = source.catalog.model_dump(by_alias=True, mode="json")
            catalog = await self._catalogs.get(session, CATALOG_ID)
            if catalog is None:
                await self._catalogs.add(session, PortfolioCatalog(id=CATALOG_ID, data=data))
            else:
                catalog.data = data
            await self._files.save_all(session, source.files)
            await self._sections.delete_all(session)
            await self._sections.add_all(session, rows)

        result = IngestResult(
            projects=len(source.catalog.projects),
            documents=len(drafts),
            sections=len(rows),
            chunks=chunks,
        )
        logger.info("포트폴리오 수집", extra=result.model_dump())
        return result

    async def load_source(self) -> PortfolioSource:
        async with self._db.read() as session:
            catalog = await self._catalogs.get(session, CATALOG_ID)
            if catalog is None:
                raise PortfolioNotIngestedError()
            files = await self._files.read_all(session)
            return PortfolioSource(catalog=SourceCatalog.model_validate(catalog.data), files=files)

    async def reingest(self) -> IngestResult:
        async with _ingest_lock:
            return await self.ingest(await self.load_source())

    async def list_source_files(self) -> list[SourceFileRead]:
        source = await self.load_source()
        return _source_files(source.catalog, source.files)

    async def read_source_file(self, file: str) -> SourceFileContent:
        source = await self.load_source()
        listed = _find_file(source.catalog, file, source.files)
        # 카탈로그에 막 추가해 아직 내용이 없는 파일은 빈 문서로 연다.
        return SourceFileContent(**listed.model_dump(), content=source.files.get(file, ""))

    async def update_source_file(self, file: str, content: str) -> IngestResult:
        """원본 md 를 바꾸고 다시 수집한다."""
        async with _ingest_lock:
            source = await self.load_source()
            _find_file(source.catalog, file)
            source.files[file] = content
            return await self.ingest(source)

    async def read_catalog(self) -> SourceCatalog:
        return (await self.load_source()).catalog

    async def update_catalog(self, catalog: SourceCatalog) -> IngestResult:
        """카탈로그를 바꾸고 다시 수집한다. 새로 가리킨 md 는 빈 문서로 만든다."""
        async with _ingest_lock:
            source = await self.load_source()
            source.catalog = catalog
            for listed in _source_files(catalog):
                source.files.setdefault(listed.file, "")
            return await self.ingest(source)

    async def media_file(self, path: str) -> Path:
        """`medias/` 아래 경로(예: play/cq-graph.png)의 실제 파일."""
        found = await self._media.find(_nfc(path))
        if found is None:
            raise MediaNotFoundError()
        return found

    async def list_media(self) -> list[MediaRead]:
        references = await self._media_references()
        return [
            MediaRead(path=f.path, size=f.size, references=references.get(f.path, []))
            for f in await self._media.list_files()
        ]

    async def upload_media(self, directory: str, filename: str, data: bytes) -> MediaRead:
        """`directory` 아래에 `{날짜}-{내용 해시}.{확장자}` 로 올린다.

        원래 파일명은 확장자만 쓴다. 같은 폴더에 같은 내용이 있으면 새로 쓰지 않고 그 파일을 준다.
        """
        if len(data) > MEDIA_MAX_BYTES:
            raise MediaTooLargeError()
        suffix = Path(filename).suffix.lower()
        if suffix not in MEDIA_EXTENSIONS:
            raise InvalidMediaPathError()
        folder = "/".join(part for part in map(_safe_name, _nfc(directory).split("/")) if part)
        digest = hashlib.sha256(data).hexdigest()[:12]
        name = f"{datetime.now(UTC):%Y%m%d}-{digest}{suffix}"
        try:
            path = await self._media.write_content(folder, name, digest, data)
        except InvalidFileNameError as exc:
            raise InvalidMediaPathError() from exc
        logger.info("미디어 업로드", extra={"path": path, "size": len(data)})
        return MediaRead(path=path, size=len(data))

    async def save_media(self, path: str, data: bytes) -> MediaRead:
        if len(data) > MEDIA_MAX_BYTES:
            raise MediaTooLargeError()
        try:
            await self._media.write(_nfc(path), data)
        except InvalidFileNameError as exc:
            raise InvalidMediaPathError() from exc
        logger.info("미디어 저장", extra={"path": path, "size": len(data)})
        return MediaRead(path=path, size=len(data))

    async def _media_references(self) -> dict[str, list[str]]:
        try:
            source = await self.load_source()
        except PortfolioNotIngestedError:
            return {}
        references: dict[str, list[str]] = defaultdict(list)
        for project in source.catalog.projects:
            for media in project.media:
                if media.startswith(f"{MEDIA_DIR}/"):
                    references[_nfc(media.removeprefix(f"{MEDIA_DIR}/"))].append(CATALOG_REFERENCE)
        for file, markdown in sorted(source.files.items()):
            for path in dict.fromkeys(map(_nfc, _MEDIA_LINK.findall(markdown))):
                references[path].append(file)
        return {path: list(dict.fromkeys(files)) for path, files in references.items()}

    async def delete_media(self, path: str) -> None:
        if not await self._media.delete(_nfc(path)):
            raise MediaNotFoundError()
        logger.info("미디어 삭제", extra={"path": path})

    async def get_portfolio(self) -> Portfolio:
        catalog = await self._catalog()
        return Portfolio(
            profile=catalog.profile,
            careers=catalog.careers,
            projects=[_summary(project) for project in catalog.projects],
            skills=catalog.skills,
        )

    async def get_project(self, project_id: str) -> ProjectDetail:
        catalog = await self._catalog()
        project = next((p for p in catalog.projects if p.id == project_id), None)
        if project is None:
            raise ProjectNotFoundError()
        async with self._db.read() as session:
            rows = await self._sections.list_ordered(session, project_id)
            by_tab: dict[str, list[SectionRead]] = defaultdict(list)
            for row in rows:
                by_tab[row.tab].append(SectionRead.model_validate(row, from_attributes=True))
        return ProjectDetail(
            **_summary(project).model_dump(exclude={"tabs"}),
            tabs=[
                TabDetail(id=tab.id, label=tab.label, sections=by_tab.get(tab.id, []))
                for tab in project.tabs
            ],
        )

    async def locations(self) -> dict[str, SectionLocation]:
        """anchor → 화면 위치. 수집 전이면 비어 있다."""
        async with self._db.read() as session:
            catalog = await self._catalogs.get(session, CATALOG_ID)
            rows = await self._sections.list_ordered(session)
            if catalog is None:
                return {}
            projects = SourceCatalog.model_validate(catalog.data).projects
        titles = {p.id: p.title for p in projects}
        labels = {(p.id, t.id): t.label for p in projects for t in p.tabs}
        return {
            row.anchor: SectionLocation(
                anchor=row.anchor,
                project_id=row.project_id,
                project_title=titles.get(row.project_id, row.project_id),
                tab=row.tab,
                tab_label=labels.get((row.project_id, row.tab), row.tab),
                title=row.title,
                body=row.body,
                plain=plain_text(row.body),
            )
            for row in rows
        }

    async def _catalog(self) -> SourceCatalog:
        async with self._db.read() as session:
            catalog = await self._catalogs.get(session, CATALOG_ID)
            if catalog is None:
                raise PortfolioNotIngestedError()
            return SourceCatalog.model_validate(catalog.data)

    def _document(
        self,
        project: SourceProject,
        tab: SourceTab,
        markdown: str,
        sections: list[ParsedSection],
    ) -> DocumentDraft:
        chunks = [
            ChunkDraft(
                content=text,
                meta={
                    "view": "project",
                    "projectId": project.id,
                    "tab": tab.id,
                    "anchor": section.anchor,
                    "sectionTitle": section.title,
                    "path": f"{project.title} > {tab.label} > {section.title}",
                },
            )
            for section in sections
            if section.body
            for text in split_text(section.body, size=self._chunk_size, overlap=self._chunk_overlap)
        ]
        return DocumentDraft(
            title=f"{project.title} - {tab.label}",
            source=f"{SOURCE_PREFIX}{tab.file}",
            content=markdown,
            chunks=chunks,
        )

    def _note(
        self, project: SourceProject, tab: SourceTab, anchor: str, file: str, markdown: str
    ) -> DocumentDraft:
        """노트는 화면 섹션이 없어 답변 중 화면은 첫 탭의 첫 섹션(`anchor`)으로 연다."""
        chunks = [
            ChunkDraft(
                content=text,
                meta={
                    "view": "project",
                    "projectId": project.id,
                    "tab": tab.id,
                    "anchor": anchor,
                    "sectionTitle": section.title,
                    "path": f"{project.title} > {section.title}",
                },
            )
            for section in split_sections(markdown, project.id, "note")
            if section.body
            for text in split_text(section.body, size=self._chunk_size, overlap=self._chunk_overlap)
        ]
        return DocumentDraft(
            title=f"{project.title} - {tab.label}",
            source=f"{SOURCE_PREFIX}{file}",
            content=markdown,
            chunks=chunks,
        )


def _source_files(
    catalog: SourceCatalog, contents: Mapping[str, str] | None = None
) -> list[SourceFileRead]:
    contents = contents or {}
    files: list[SourceFileRead] = []
    for project in catalog.projects:
        base = {"project_id": project.id, "project_title": project.title}
        files += [
            SourceFileRead(
                file=tab.file,
                source=f"{SOURCE_PREFIX}{tab.file}",
                kind="tab",
                title=_title(contents.get(tab.file, "")),
                tab_id=tab.id,
                tab_label=tab.label,
                **base,
            )
            for tab in project.tabs
        ]
        files += [
            SourceFileRead(
                file=note,
                source=f"{SOURCE_PREFIX}{note}",
                kind="note",
                title=_title(contents.get(note, "")),
                tab_id=None,
                tab_label=None,
                **base,
            )
            for note in project.notes
        ]
    return files


def _find_file(
    catalog: SourceCatalog, file: str, contents: Mapping[str, str] | None = None
) -> SourceFileRead:
    found = next((f for f in _source_files(catalog, contents) if f.file == file), None)
    if found is None:
        raise SourceFileNotFoundError()
    return found


def _title(markdown: str) -> str | None:
    """첫 줄의 `# 제목`. 없으면 None."""
    first = markdown.lstrip().split("\n", 1)[0]
    return first[2:].strip() or None if first.startswith("# ") else None


def _nfc(text: str) -> str:
    """macOS 가 넘기는 한글 파일명(NFD)을 NFC 로 맞춘다. 경로는 NFC 로만 저장·비교한다."""
    return unicodedata.normalize("NFC", text)


def _safe_name(name: str) -> str:
    """공백·특수문자를 `-` 로 바꾼다. 한글·영문·숫자·`_`·`.`·`-` 만 남기고 앞뒤 `.`·`-` 는 뗀다."""
    return re.sub(r"-{2,}", "-", _UNSAFE_NAME.sub("-", name.strip())).strip(".-")


def _markdown(source: PortfolioSource, file: str) -> str:
    markdown = source.files.get(file)
    if markdown is None:
        raise InvalidPortfolioSourceError(f"md 파일이 없다: {file}")
    return markdown


def _summary(project: SourceProject) -> ProjectSummary:
    return ProjectSummary(
        **project.model_dump(exclude={"tabs", "notes"}),
        tabs=[Tab(id=tab.id, label=tab.label) for tab in project.tabs],
    )
