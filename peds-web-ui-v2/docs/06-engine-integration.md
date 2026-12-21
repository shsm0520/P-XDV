# 06 · 엔진 연동 검증

기준 커밋은 f882bc5다. Windows Docker Desktop의 Linux amd64에서 Ubuntu 22.04 빌드와 PostgreSQL 17 Alpine을 사용했다. [AQI 입력](../docker/aqi.sql)과 [회귀 검사](../docker/smoke.sh)는 새 볼륨 및 기존 볼륨에서 같은 집계 결과를 냈다.

| county | year | Total_IG | Total_Price |
|---|---:|---:|---:|
| Jackson | 2021 | 7 | 75 |
| Colbert | 2021 | 4 | 75 |
| Jefferson | 2022 | 7 | 75 |
| Colbert | 2022 | 36 | 137.5 |
| Autauga | 2022 | 5 | 62.5 |

IGEXPL TOP 10은 10개 패턴과 전체 평균 85를 반환했다. 두 CLI 호출 모두 종료 코드는 0이지만 모델 검사기에서 county 중복 ERROR를 출력했다. Colbert 2022는 판매자에만 존재하며 기본 제시가 100을 초과한다. 두 현상의 원인과 의도된 가격 정책은 검토가 필요하다. 테스트는 기존 출력의 집계 재현만 확인한다. 두 쿼리는 아직 별도로 실행한다.

## 현재 코드에서 확인한 경계

- [실행 스크립트](../../scripts/eig_run.sh)는 설정 파일과 인자를 조합해 CLI를 실행한다. [V1 서버](../../peds-web-ui/server.js)는 고정 경로와 암 데이터 예제를 사용한다. V2는 구조화된 입력에서 쿼리를 생성한다.
- [IG 재작성 코드](../../src/provenance_rewriter/ig_rewrites/ig_main.c#L5719)는 priceProj 이후 분기한다. IG OF는 최종 금액을 반올림하고 IGEXPL은 원래 priceProj로 패턴을 생성한다. priceProj는 실행 계획상의 노드다. 두 번 실행할 때 공유되는 DB 테이블은 없다.
- [패턴 생성 함수](../../src/provenance_rewriter/ig_rewrites/ig_main.c#L1530)는 자식 연산자를 요구하고 총계와 CUBE에 필요한 열을 추린다. 저장 결과를 읽을 때 컬럼 순서, 내부 이름, 타입, 필요한 연산자 속성을 복원해야 한다.
- [실행 옵션](../../src/configuration/option.c#L497)에 SQL 출력 모드가 있다. 로그와 분리된 재작성 SQL을 얻을 수 있는지 확인한다.

## 실험 순서

1. 고정 AQI 입력으로 다음 두 쿼리를 각각 실행한다. 출력 스키마, 값, SQL, 엔진 버전을 기준 자료로 저장한다. 이 두 호출은 비교 실험에만 사용한다.

```sql
IG OF (SELECT * FROM owned o FULL OUTER JOIN shared s
  ON (o.county = s.county AND o.year = s.year));
IGEXPL TOP 10 OF (SELECT * FROM owned o FULL OUTER JOIN shared s
  ON (o.county = s.county AND o.year = s.year));
```

2. 우선 Worker에서 기존 CLI의 출력 SQL을 수집한다. 반올림 전 투영이 독립적으로 노출되지 않으면 작은 엔진 확장으로 가격 저장용 SQL과 저장 관계를 읽는 설명용 SQL을 각각 생성한다. 생성된 SQL 문자열을 정규식으로 분해하지 않는다.
3. Worker가 CREATE TABLE AS로 반올림 전 가격을 저장한다. 일반 조회에는 V1 반올림 규칙을 적용하고 설명 쿼리는 저장 관계를 읽는다. stdout에 전체 결과를 쌓지 않는다.
4. 실행 계획과 쿼리 기록으로 설명 단계의 원본 JOIN 재실행 여부를 확인한다. 웹에서 페이지 이동과 필터링 후 엔진 호출 수도 대조한다.

## 통과 기준

- 중복 키, 양쪽 미매칭, NULL, 동일 값, 1023 초과 정수, 가격 열 누락·0, 빈 입력을 포함한다. 지원하지 않는 입력은 오류로 기록한다.
- 행 순서와 무관하게 중복 개수, IG, 표시 가격을 대조한다. 패턴의 차원, 점수, 순위, 설명을 비교한다. 동점은 순서와 K 경계의 차이를 별도 보고한다.
- 전체 평균과 패턴 순위가 표시용 반올림 때문에 달라지지 않아야 한다. 불일치가 남으면 재사용 기능을 완료로 표시하지 않는다.
