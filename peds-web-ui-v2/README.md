# P-XDV Web V2

[Jenkins · Harbor · Web VM 배포 가이드](docs/12-jenkins.md)

**설계 초안 · 2026-12-17** · [기준 엔진](../src/provenance_rewriter/ig_rewrites/ig_main.c) f882bc5

같은 조건의 분석을 한 번 실행하고, 저장한 결과에서 필요한 행과 집계만 가져온다. 첫 검증 과제는 반올림 전 가격 결과를 저장해 일반 조회와 패턴 설명이 공유할 수 있는지 확인하는 것이다.

## V1 호환 화면 실행

이 폴더에서 `docker compose up -d --build`를 실행하고 [로컬 화면](http://127.0.0.1:3000)을 연다. 신뢰하는 단일 사용자의 로컬 데모를 가정한다. 종료는 `docker compose down`이다.

기존 HTML과 CSS를 복사한 frontend가 Nginx에서 동작한다. UI 버전은 `frontend/versions/v1/`, `v2/`, ... 형태로 관리하며, 컨테이너 시작 시 `index.html`이 있는 가장 큰 숫자 버전이 자동으로 `/`에 직접 서빙된다. 각 버전은 `/v1/`, `/v2/` 등으로도 직접 접근할 수 있고 `/versions.json`에서 최신 버전과 전체 목록을 확인할 수 있다. 새 버전을 추가할 때는 내부 정적 에셋은 상대 경로(`./...`), 백엔드 호출은 `/api/...`를 사용한다. backend는 FastAPI로 스키마와 CSV 등록을 처리하고 worker가 GProM의 출력 SQL을 PostgreSQL에서 실행한다. engine은 빌드와 개별 검사에만 사용한다.

- 기본 AQI 쿼리로 Execute SQL Query, Valuate Data, Generate Explanation을 각각 실행한다. 결과는 최대 100행, K는 1~50이다. 지원 문법은 단순 SELECT와 등호 조건의 JOIN 한 개다.
- UTF-8 CSV는 최대 5 MB, 24열, 1만 행이다. 소문자 영문으로 시작하는 식별자에 역할별 _owned 또는 _shared가 붙는다. 정수와 문자열만 추론하며 기존 테이블은 덮어쓰지 않는다.
- 임시 API는 GET /api/schemas, POST /api/upload/{side}/{table}, POST /api/run이다. run은 query, mode(query, price, explain), k를 받아 columns, rows, truncated, warning을 반환한다.
- 현재는 요청마다 동기 실행한다. 아래 설계 문서의 React 화면, 비동기 작업, 결과 재사용은 후속 단계다.

## 엔진만 검증

Docker Desktop의 Linux 엔진 또는 Linux Docker에서 실행한다.

```sh
docker compose up -d --wait db
docker compose run --rm --build --entrypoint sh engine /smoke.sh
docker compose down
```

최초 생성된 볼륨에만 별도 aqi DB를 만든다. 기존 볼륨을 유지하며 새로 실험하려면 모든 명령에 같은 프로젝트명 옵션을 사용한다. 예시는 `docker compose -p pxdv-fresh up -d --wait db`다. 로컬 데모용 계정을 사용하며 호스트에 DB 포트를 공개하지 않는다.

[검증 기준과 알려진 문제](docs/06-engine-integration.md) · [기존 V1](../peds-web-ui/)

## 문서 목록

- [01 · 제품 범위](docs/01-overview.md)
- [02 · 실행 구조와 중복 방지](docs/02-architecture.md)
- [03 · 기술 선택](docs/03-tech-stack.md)
- [04 · PostgreSQL 데이터 모델](docs/04-database.md)
- [05 · HTTP 계약 초안](docs/05-api.md)
- [06 · 엔진 연동 검증](docs/06-engine-integration.md)
- [07 · 화면 상태 관리](docs/07-state-management.md)
- [08 · 선택형 AI 도우미](docs/08-ai-integration.md)
- [09 · 화면과 사용자 행동](docs/09-ui-specification.md)
- [10 · 로컬 Docker 배포 계획](docs/10-deployment.md)
- [11 · 구현 순서와 완료 조건](docs/11-roadmap.md)
