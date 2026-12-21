# 10 · 로컬 Docker 배포 계획

현재 [호환 데모](../README.md)는 frontend, backend, worker, db를 실행한다. 아래 서비스 경계는 React 전환 후 목표다.

```sh
cd peds-web-ui-v2
docker compose up -d --build
docker compose ps
docker compose logs worker
docker compose down
```

## 서비스 경계

- web은 빌드된 React와 Nginx를 제공한다. 로컬 127.0.0.1:3000만 공개하고 /api를 api 서비스로 전달한다. SSE 경로는 프록시 버퍼링을 끈다.
- db는 PostgreSQL과 영속 볼륨을 사용한다. 상태 검사가 통과하면 migrate가 Alembic을 실행한다. 마이그레이션 완료 후 api와 worker를 시작한다.
- worker의 빌드 컨텍스트는 저장소 루트다. Dockerfile은 V2 아래 두고 필요한 엔진 소스만 복사한다. 로컬 설정, 업로드, 토큰, Git 이력은 이미지에 넣지 않는다.
- 최초 샘플은 명시적 데모 작업으로 등록한다. 같은 버전을 다시 등록해도 중복되지 않아야 한다. 새 볼륨과 기존 볼륨에서 모두 시험한다.

## 엔진 이미지 실험

1. Linux 빌드 단계에 GNU 빌드 도구, Autotools, Libtool, Flex, Bison, libpq 개발 헤더를 준비한다. Git 원본 LF를 유지하고 복사된 스크립트의 CRLF와 실행 권한을 검사한다.
2. autogen.sh와 configure 도움말로 PostgreSQL 빌드 옵션을 확인한다. 추적된 기존 Makefile에 의존하지 않고 깨끗한 빌드에서 생성한다.
3. 실행 단계에 CLI, 설정, 필요한 공유 라이브러리를 복사한다. DB 연결은 서비스명 db를 사용한다. 기존 [SQL 파일](../../hammingFunctions/createHammingFunctions.sql)에는 데모 외 테이블 변경도 있어 전체를 자동 실행하지 않는다.
4. PostgreSQL에서 bit_count(int8send(10::bigint # 15::bigint))가 2인지 점검한 뒤 [엔진 비교 실험](06-engine-integration.md)을 수행한다.

## 배포 판정

Linux amd64에서 시작해 Windows Docker Desktop Linux 컨테이너와 macOS arm64를 각각 검증한다. 재시작 후 동일 분석 ID와 합계가 유지되어야 한다. 검증된 이미지에 커밋 태그를 붙여 GHCR 배포를 준비한다. 배포 전에는 로컬 빌드를 기준으로 한다.
