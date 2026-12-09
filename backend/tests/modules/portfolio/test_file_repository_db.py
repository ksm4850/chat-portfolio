from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text

from src.core.config import Settings
from src.core.container import AppContainer
from src.infrastructure.database import Database
from src.modules.portfolio.repository import FileRepository

pytestmark = pytest.mark.integration

PREFIX = "zz-it-"


@pytest.fixture
async def database() -> AsyncIterator[Database]:
    container = AppContainer(
        settings=Settings(environment="local", jwt_secret_key="integration-test-secret")
    )
    database = container.infrastructure().database()
    try:
        await database.ping()
    except Exception as exc:
        await database.dispose()
        pytest.skip(f"실제 DB를 쓸 수 없다: {type(exc).__name__}")
    yield database
    async with database.transaction() as session:
        await session.execute(
            text("DELETE FROM portfolio_files WHERE name LIKE :p"), {"p": f"{PREFIX}%"}
        )
    await database.dispose()


async def _ours(database: Database, repository: FileRepository) -> dict[str, str]:
    async with database.read() as session:
        files = await repository.read_all(session)
    return {name: content for name, content in files.items() if name.startswith(PREFIX)}


async def test_save_all_upserts_and_keeps_others(database: Database) -> None:
    repository = FileRepository()
    async with database.transaction() as session:
        await repository.save_all(session, {f"{PREFIX}a.md": "a1", f"{PREFIX}b.md": "b1"})
    async with database.transaction() as session:
        await repository.save_all(session, {f"{PREFIX}a.md": "a2"})
        await repository.save_all(session, {})

    assert await _ours(database, repository) == {f"{PREFIX}a.md": "a2", f"{PREFIX}b.md": "b1"}
