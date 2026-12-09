"""안내 캐릭터의 기억 청크를 유사도순으로 검색해 JSON 으로 출력한다.

다른 로컬 세션(자소서 작성 등)이 내 정보를 찾을 때 쓴다. 질의를 여러 개 주면 합쳐서 찾는다.

uv run python -m src.interfaces.cli.search_knowledge "질문" ["다른 표현" ...] [--limit 8]
"""

import argparse
import asyncio
import json
import logging
import sys

from src.interfaces.cli.runtime import app_container
from src.modules.knowledge.schema import SearchHit


async def search_knowledge(queries: list[str], limit: int) -> list[SearchHit]:
    async with app_container() as container:
        # 로그 핸들러가 stdout 이라 INFO 로그가 JSON 출력에 섞이지 않게 끈다.
        logging.disable(logging.INFO)
        slug = container.settings().guide_character_slug
        character = await container.character.service().get_by_slug(slug)
        return await container.knowledge.service().search_any(character.id, queries, limit=limit)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("queries", nargs="+")
    parser.add_argument("--limit", type=int, default=8)
    args = parser.parse_args()

    hits = asyncio.run(search_knowledge(args.queries, args.limit))
    output = [
        {"title": hit.title, "score": round(hit.score, 3), "content": hit.content} for hit in hits
    ]
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
