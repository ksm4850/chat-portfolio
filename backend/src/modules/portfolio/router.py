from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends, Form, UploadFile, status
from fastapi.responses import FileResponse

from src.core.container import AppContainer
from src.modules.portfolio.schema import (
    IngestResult,
    MediaRead,
    Portfolio,
    ProjectDetail,
    SourceCatalog,
    SourceFileContent,
    SourceFileRead,
    SourceFileUpdate,
)
from src.modules.portfolio.service import MEDIA_MAX_BYTES, PortfolioService

router = APIRouter(tags=["portfolio"])
admin_router = APIRouter(tags=["admin: portfolio"])


@router.get("")
@inject
async def read_portfolio(
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> Portfolio:
    """프로필·경력·프로젝트 목록·기술. 프로젝트의 탭 본문은 상세 API 로 받는다."""
    return await service.get_portfolio()


@router.get("/medias/{path:path}", response_class=FileResponse)
@inject
async def read_media(
    path: str,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> FileResponse:
    """원본의 `medias/{path}` 이미지·동영상.

    md·카탈로그의 `medias/...` 경로를 이 주소로 바꿔 쓴다.
    """
    return FileResponse(
        await service.media_file(path),
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/projects/{project_id}")
@inject
async def read_project(
    project_id: str,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> ProjectDetail:
    """탭별 섹션(markdown 원문).

    섹션 DOM 에 `data-anchor` 를 붙이면 화면 제어가 그 위치를 찾는다.
    """
    return await service.get_project(project_id)


@admin_router.get("/files")
@inject
async def list_source_files(
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> list[SourceFileRead]:
    """카탈로그에 등록된 탭·노트 원본 md."""
    return await service.list_source_files()


@admin_router.get("/files/{file}")
@inject
async def read_source_file(
    file: str,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> SourceFileContent:
    return await service.read_source_file(file)


@admin_router.put("/files/{file}")
@inject
async def update_source_file(
    file: str,
    payload: SourceFileUpdate,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> IngestResult:
    """원본 md 를 저장하고 포트폴리오 전체를 다시 수집한다(화면 섹션 + 기억 청크)."""
    return await service.update_source_file(file, payload.content)


@admin_router.get("/catalog")
@inject
async def read_catalog(
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> SourceCatalog:
    """프로필·경력·프로젝트(탭·노트 파일)·기술 원본."""
    return await service.read_catalog()


@admin_router.put("/catalog")
@inject
async def update_catalog(
    payload: SourceCatalog,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> IngestResult:
    """카탈로그를 저장하고 다시 수집한다. 새로 가리킨 md 는 빈 문서로 만든다."""
    return await service.update_catalog(payload)


@admin_router.get("/medias")
@inject
async def list_media(
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> list[MediaRead]:
    return await service.list_media()


@admin_router.post("/medias", status_code=status.HTTP_201_CREATED)
@inject
async def upload_media(
    file: UploadFile,
    directory: str = Form("", alias="dir"),
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> MediaRead:
    """`medias/{dir}/` 아래에 새 파일로 올린다. 같은 이름이 있으면 `-1` 을 붙인다.

    파일명의 공백·특수문자는 `-` 로 바꾼다. 응답의 `path` 를 md 에 `medias/{path}` 로 쓴다.
    """
    data = await file.read(MEDIA_MAX_BYTES + 1)
    return await service.upload_media(directory, file.filename or "", data)


@admin_router.put("/medias/{path:path}")
@inject
async def replace_media(
    path: str,
    file: UploadFile,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> MediaRead:
    """`medias/{path}` 에 저장한다. 같은 경로가 있으면 덮어쓴다(교체)."""
    # 한도를 한 바이트 넘겨 읽어 큰 파일을 메모리에 다 올리지 않고 거른다.
    return await service.save_media(path, await file.read(MEDIA_MAX_BYTES + 1))


@admin_router.delete("/medias/{path:path}", status_code=status.HTTP_204_NO_CONTENT)
@inject
async def delete_media(
    path: str,
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> None:
    await service.delete_media(path)


@admin_router.post("/ingest")
@inject
async def reingest(
    service: PortfolioService = Depends(Provide[AppContainer.portfolio.service]),
) -> IngestResult:
    """DB 원본을 다시 수집한다. `make ingest-portfolio` 와 같다."""
    return await service.reingest()
