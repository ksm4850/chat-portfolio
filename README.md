# portfolio

채팅으로 질문하면 AI가 포트폴리오 자료로 답하면서, 답변이 흘러나오는 동시에 화면(프로젝트 탭 이동, 섹션 형광펜)을 함께 움직이는 포트폴리오 안내 서비스.

- 배포주소: https://portfolio.sangmyeong.dev

```
방문자 질문 → 사용량 확인(Redis) → 기억 검색(OpenAI 임베딩 + pgvector) → LLM 스트리밍(AG-UI)
           → 답변 속 위치 표시 [[show:anchor|quote]] 를 서버가 검증해 navigate·highlight 툴 이벤트로 변환
```

LLM 을 쓸 수 없으면(일일 한도 초과, 실패) 검색 1위 섹션을 여는 폴백으로 답한다. 프론트는 두 경로를 구분하지 않는다.

## 구조

| 폴더 | 내용 |
|---|---|
| `backend/` | FastAPI. RAG(pgvector + OpenAI 임베딩), AG-UI run, 포트폴리오 수집·콘텐츠 API, 관리자 API, 사용량 제한, Langfuse 추적 |
| `frontend/` | 방문자 화면. Vite + React + shadcn. 채팅 + 화면 제어, 직접 보기 모드, GA4 |
| `admin/` | 관리자 화면. 대시보드, 캐릭터·지식 관리, 검색·채팅 테스트, 포트폴리오 원본 편집, 대화 로그 |
| `contracts/` | 프론트·백엔드 계약 (AG-UI 이벤트, 툴 스키마 `tools.json`, 위치 표시 규칙) |
| `content/sample/` | 샘플 카탈로그·md·미디어. 테스트와 프론트 mock 이 쓴다 |
| `content/portfolio/medias/` | 실제 이미지·동영상 (git 제외, 관리자 화면에서 올린다) |

포트폴리오 원본(카탈로그·탭·노트 md)은 DB 에 두고 관리자 화면에서 고친다. 저장하면 화면 섹션과 챗봇 기억 청크를 다시 수집한다.

## 기술 스택

| 영역 | 사용 |
|---|---|
| 백엔드 | Python 3.14, FastAPI, SQLAlchemy(asyncpg), Alembic, dependency-injector, uv |
| 저장소 | PostgreSQL 17 + pgvector, Redis |
| AI | OpenAI(운영 LLM·임베딩 `text-embedding-3-small`), 로컬은 `claude -p` 도 가능, Deepgram STT |
| 프론트 | Vite, React 19, TypeScript, Tailwind v4, shadcn, zustand, `@ag-ui/client` |
| 관측 | Langfuse(run 별 검색·생성 trace), GA4, DeepEval(답변 품질 eval) |

## 로컬 실행

```bash
cp backend/.env.example backend/.env.local   # OPENAI_API_KEY 등 채우기
docker compose up --build
```

| 주소                                                       | 내용                                    |
| -------------------------------------------------------- | ------------------------------------- |
| [http://localhost:5173](http://localhost:5173)           | 방문자 화면 (`?debug` 로 이벤트 로그)            |
| [http://localhost:5175](http://localhost:5175)           | 관리자 화면 (계정은 `create_superuser` 로 만든다) |
| [http://localhost:8000/docs](http://localhost:8000/docs) | API 문서 (local 에서만)                    |
| 5433 / 6380                                              | PostgreSQL / Redis                    |

개별 실행은 각 폴더 README 를 따른다.

- 백엔드: `backend/README.md` (`cd backend && make run`)
- 프론트: `frontend/README.md` (`pnpm dev`, 백엔드 없이 `pnpm dev:mock`)
- 관리자: `admin/README.md` (`pnpm dev`)
