# 05 · HTTP 계약 초안

기본 경로는 /api/v2다. 아래의 {id}는 분석 ID다.

| 메서드와 경로 | 동작 |
|---|---|
| POST /projects/{projectId}/datasets | CSV를 스트리밍으로 등록하고 버전 ID 반환 |
| POST /projects/{projectId}/analyses | 새 작업 또는 기존 분석 반환. 대기·실행 중 202, 완료 200 |
| GET /analyses/{id} | 상태, 단계, 저장 K, 오류 코드 |
| GET /analyses/{id}/events | SSE로 상태 변경 전달 |
| POST /analyses/{id}/cancel | 취소 요청. 반복 요청 허용 |
| POST /analyses/{id}/retry | 실패·취소된 분석의 새 시도 생성 |
| GET /analyses/{id}/summary | 전체 행 수, 총 IG, 총 가격 |
| GET /analyses/{id}/patterns?k=10 | 저장 순위 조회 |
| POST /analyses/{id}/rows/query | 필터, 정렬, 투영, 커서로 조회 |
| POST /analyses/{id}/selections | 선택 조건 저장 |
| GET /analyses/{id}/selections/{selectionId}/summary | 선택 범위 합계 |

## 분석 생성 요청 예시

```json
{"buyerVersion":"b1","sellerVersion":"s1","join":{"type":"full","keys":[["county","county"],["year","year"]]},"patternLimit":10}
```

## 행 조회 요청과 응답 예시

```json
{"fields":["year","total_price"],"filters":[{"field":"year","op":"eq","value":2025}],"sort":[{"field":"total_price","direction":"desc"}],"limit":100,"cursor":null}
```

```json
{"columns":[{"id":"year","type":"integer","role":"integrated"},{"id":"total_price","type":"decimal","role":"price"}],"rows":[{"id":"17","values":[2025,"12.50"]}],"nextCursor":null}
```

행의 values 순서는 columns와 일치한다. 큰 정수 ID도 문자열로 보낸다. 기본 100행, 최대 500행으로 시작하고 폭이 넓으면 바이트 한도에 맞춰 페이지를 줄인다. 한 행도 담기 어려우면 필드 축소를 요청한다.

커서는 결과 버전, 필터·정렬 해시, 마지막 정렬값과 row_id를 포함한다. NULL은 마지막으로 정렬한다. 서버가 컬럼과 연산자를 허용 목록으로 검증하고 값은 바인딩한다.

미완료 결과는 409 RESULT_NOT_READY, 변경된 커서는 409 CURSOR_STALE, 저장 범위를 넘는 K는 422 PATTERN_LIMIT과 한도를 반환한다. 오류에는 추적용 requestId를 넣고 내부 SQL은 제외한다.
