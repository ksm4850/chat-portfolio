from typing import Annotated, Literal

from pydantic import Field

from src.shared.schema import CamelModel

# 기억 문서 source(`portfolio:{파일명}`, 50자)에 들어가야 한다.
MarkdownFileName = Annotated[str, Field(pattern=r"^[\w.-]+\.md$", max_length=40)]


class Profile(CamelModel):
    name: str


class Career(CamelModel):
    company: str
    period: str
    description: str
    roles: list[str]
    project_ids: list[str]


class SkillGroup(CamelModel):
    category: str
    items: list[str]


class Tab(CamelModel):
    id: str
    label: str


class SourceTab(Tab):
    """카탈로그의 탭. `file` 은 수집할 때만 쓰고 응답에 내보내지 않는다."""

    file: MarkdownFileName


class ProjectBase(CamelModel):
    id: str
    company: str
    title: str
    period: str
    summary: str
    stacks: list[str]
    url: str | None = None
    media: list[str] = Field(default_factory=list)


class SourceProject(ProjectBase):
    tabs: list[SourceTab]
    # 화면에 탭으로 보이지 않고 안내 챗봇만 쓰는 md. 첫 탭의 첫 섹션 위치를 빌린다.
    notes: list[MarkdownFileName] = Field(default_factory=list)


class SourceCatalog(CamelModel):
    """카탈로그 원본. 관리자 화면에서 JSON 으로 편집한다."""

    profile: Profile
    careers: list[Career]
    projects: list[SourceProject]
    skills: list[SkillGroup]


class PortfolioSource(CamelModel):
    """수집 입력. 평소에는 DB 원본, 처음 옮길 때는 CLI 가 디렉터리에서 읽어 넘긴다."""

    catalog: SourceCatalog
    # 파일명 → markdown
    files: dict[str, str]


class ProjectSummary(ProjectBase):
    tabs: list[Tab]


class Portfolio(CamelModel):
    profile: Profile
    careers: list[Career]
    projects: list[ProjectSummary]
    skills: list[SkillGroup]


class SectionRead(CamelModel):
    anchor: str
    level: int
    title: str
    body: str


class TabDetail(Tab):
    sections: list[SectionRead]


class ProjectDetail(ProjectBase):
    tabs: list[TabDetail]


class SourceFileRead(CamelModel):
    """원본 md 하나 = 프로젝트의 탭이나 노트 하나. `source` 는 기억 문서의 source 와 같다."""

    file: str
    source: str
    kind: Literal["tab", "note"]
    # md 첫 줄의 `# 제목`. 노트를 목록에 보일 때 쓴다.
    title: str | None = None
    project_id: str
    project_title: str
    # 노트는 탭이 아니라 비어 있다.
    tab_id: str | None
    tab_label: str | None


class SourceFileContent(SourceFileRead):
    content: str


class SourceFileUpdate(CamelModel):
    content: str = Field(min_length=1)


class MediaRead(CamelModel):
    # `medias/` 아래 경로. md·카탈로그에서는 `medias/{path}` 로 쓴다.
    path: str
    size: int
    # 이 파일을 가리키는 원본. md 파일명, 카탈로그면 "catalog". 비어 있으면 아무도 안 쓴다.
    references: list[str] = Field(default_factory=list)


class IngestResult(CamelModel):
    projects: int
    documents: int
    sections: int
    chunks: int


class SectionLocation(CamelModel):
    """다른 모듈(guide)이 화면 위치를 검증할 때 쓰는 내부 값."""

    anchor: str
    project_id: str
    project_title: str
    tab: str
    tab_label: str
    title: str
    body: str
    plain: str
