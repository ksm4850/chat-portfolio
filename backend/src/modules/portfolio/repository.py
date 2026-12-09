from collections.abc import Mapping, Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.database import BaseRepository
from src.modules.portfolio.models import PortfolioCatalog, PortfolioFile, PortfolioSection

CATALOG_ID = 1


class CatalogRepository(BaseRepository[PortfolioCatalog]):
    model = PortfolioCatalog


class FileRepository(BaseRepository[PortfolioFile]):
    model = PortfolioFile

    async def read_all(self, session: AsyncSession) -> dict[str, str]:
        rows = await session.execute(select(PortfolioFile.name, PortfolioFile.content))
        return {name: content for name, content in rows}

    async def save_all(self, session: AsyncSession, files: Mapping[str, str]) -> None:
        """있으면 내용만 바꾸고 없으면 넣는다. 넘기지 않은 파일은 그대로 둔다."""
        if not files:
            return
        statement = insert(PortfolioFile).values(
            [{"name": name, "content": content} for name, content in files.items()]
        )
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[PortfolioFile.name],
                set_={"content": statement.excluded.content, "updated_at": func.now()},
                where=PortfolioFile.content != statement.excluded.content,
            )
        )


class SectionRepository(BaseRepository[PortfolioSection]):
    model = PortfolioSection

    async def delete_all(self, session: AsyncSession) -> None:
        await session.execute(delete(PortfolioSection))

    async def list_ordered(
        self, session: AsyncSession, project_id: str | None = None
    ) -> Sequence[PortfolioSection]:
        statement = select(PortfolioSection).order_by(
            PortfolioSection.project_id, PortfolioSection.tab, PortfolioSection.position
        )
        if project_id is not None:
            statement = statement.where(PortfolioSection.project_id == project_id)
        return (await session.execute(statement)).scalars().all()
