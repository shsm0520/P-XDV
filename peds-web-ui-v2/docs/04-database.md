# 04 · PostgreSQL 데이터 모델

아래는 논리 설계다. 메타데이터는 고정 테이블에, 데이터셋과 분석 행은 타입이 있는 별도 관계에 둔다.

| 관계 | 주요 필드와 제약 |
|---|---|
| projects | id, name, created_at |
| dataset_versions | id, project_id, content_hash, schema_json, import_options, relation_id, row_count. 등록 후 불변 |
| analyses | id, project_id, analysis_key, buyer_version, seller_version, config_json, engine_revision, status, published_attempt. UNIQUE(project_id, analysis_key) |
| attempts | analysis_id, attempt_no, lease_until, stage, started_at, finished_at, error_code. 복합 PK |
| artifacts | analysis_id, attempt_no, kind, relation_id, columns_json, row_count. 종류별 한 건 |
| patterns | analysis_id, attempt_no, rank, dimensions_json, metrics_json, explanation. 순위별 한 건 |
| summaries | analysis_id, attempt_no, total_rows, total_ig, total_price, stored_k |
| selections | id, analysis_id, mode, filter_snapshot, revision |
| selection_rows | selection_id, row_id, included. 복합 PK |

## 데이터 계약

- 분석 키는 순서를 고정한 JSON의 SHA-256이다. 구매자와 판매자 버전, 순서가 보존된 통합 규칙, 가격 설정, 패턴 정책, 엔진 및 결과 형식 버전을 포함한다. 화면 필터와 조회용 K는 제외한다. 저장 한도는 패턴 정책에 포함한다.
- 관계 이름은 서버가 생성한다. 원본 컬럼명은 표시용으로 보관하고 내부 ID를 물리 컬럼에 매핑한다. 중복 이름과 예약어를 테스트한다.
- 결과 저장 시 분석 내 고유한 row_id를 한 번 부여한다. 동일 JOIN 키의 여러 행도 구분한다. 기본 인덱스는 row_id, 가격 정렬에는 (total_price, row_id)를 검토한다.
- 가격 원본은 엔진 정밀도를 유지한다. 합계는 반올림 전 값을 합산한 뒤 표시 단계에서 반올림하는 안을 V1과 대조한다. API는 가격을 문자열로 보낸다. NULL과 0을 구별한다.
- 모든 조회는 published_attempt에 한정한다. 참조 중인 원본은 삭제를 막고, 실패한 시도의 임시 관계와 만료된 업로드부터 정리한다.
