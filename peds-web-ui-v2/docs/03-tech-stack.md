# 03 · 기술 선택

| 영역 | 초기 선택 | 사용 범위 |
|---|---|---|
| 화면 | React, TypeScript, Vite, React Router | SPA와 공유 가능한 탐색 경로 |
| 상태 | Redux Toolkit, React Redux | RTK Query와 UI 상태 |
| 표현 | Tailwind CSS, TanStack Table, ECharts | 서버 페이지, 동적 열, 집계 차트 |
| 서버 | FastAPI, Pydantic | 요청 검증, OpenAPI, SSE |
| 저장 | PostgreSQL, psycopg, SQLAlchemy, Alembic | COPY, 결과 조회, 메타데이터 마이그레이션 |
| 분석 | 독립 Python Worker, 기존 C 엔진 | PostgreSQL 작업 큐와 SQL 재작성 |
| 배포 | Docker Compose, Nginx | 단일 로컬 진입점 |
| 개발 | pnpm, uv | 잠금 파일을 커밋해 빌드 재현 |

## 의존성 추가 기준

- 폼은 React 상태로 시작한다. shadcn/ui는 실제 쓰는 컴포넌트만 추가한다.
- CSV는 스트리밍 COPY로 시작한다. 복잡한 전처리가 확인되면 Polars를 검토한다.
- 장시간 작업은 PostgreSQL에 기록한다. 작업량과 대기 시간 측정 후 Redis와 Celery 도입 여부를 결정한다.
- 첫 AI 연동은 선택형 SDK 하나와 읽기 도구로 제한한다. 최적화 솔버, 벡터 DB, 에이전트 프레임워크는 보류한다.
- 도구 버전은 첫 빌드가 통과한 조합으로 고정한다. 테스트는 pytest, Vitest, 핵심 사용자 흐름에 Playwright를 사용한다.
