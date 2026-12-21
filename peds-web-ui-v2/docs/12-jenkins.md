# Jenkins와 Harbor 배포

대상은 shsm0520/P-XDV의 main이다. 기존 ottercopy와 분리해 프로젝트 pxdv, 경로 /opt/docker/pxdv, 루프백 포트 8085를 사용한다. 실제 포트와 인증서, Harbor 권한은 현장에서 확인한다. Jenkinsfile에는 자격 증명 ID와 내부 주소가 있으므로 공개 포크에 반영하기 전 공개 범위를 검토한다.

## 1. Web VM 최초 준비

192.168.0.10에서 nicona로 실행한다. 기존 비밀번호를 덮어쓰지 않는다. 로그인에는 Harbor의 읽기 전용 계정을 권장한다.

```bash
sudo install -d -m 750 -o nicona -g "$(id -gn)" /opt/docker/pxdv
cd /opt/docker/pxdv
umask 077
if [ ! -e .env ]; then
    secret=$(openssl rand -hex 32) && printf 'PXDV_DB_PASSWORD=%s\n' "$secret" > .env
    unset secret
fi
test -s .env && chmod 600 .env
docker login reg.yangdongi.com
docker compose version
docker info --format '{{.ServerVersion}}'
ss -ltn 'sport = :8085'
```

처음 실행 전 8085가 비어 있어야 한다. DB 볼륨이 생성되면 .env 교체만으로 PostgreSQL 계정 비밀번호가 바뀌지 않는다. 배포 전에 별도 DB 백업을 유지한다.

## 2. Jenkins

- Linux agents 노드에서 Bash, Python 3, Git, Docker BuildKit, Buildx, Docker Compose v2.17 이상과 SSH/SCP를 준비한다. 에이전트와 VM은 같은 CPU 아키텍처를 사용한다.
- 에이전트의 Jenkins 실행 계정이 배포 키를 읽고, 검증된 VM 호스트 키를 known_hosts에서 확인할 수 있어야 한다. VM에 curl과 flock이 필요하다.
- Jenkins에서 별도 Pipeline 작업을 만들고 Pipeline script from SCM → Git → https://github.com/shsm0520/P-XDV.git → github → */main → Script Path를 peds-web-ui-v2/Jenkinsfile로 지정한다.
- Harbor용 Username with password 자격 증명 ID가 Jenkinsfile 설정과 일치하고 library 프로젝트에 push할 수 있어야 한다. 신뢰한 main에서만 배포 자격 증명을 사용한다.
- 한 Pipeline에서 VM 점검, 빌드, AQI 검사, Harbor push, SSH 배포를 순서대로 진행한다. 최초 실행과 webhook 실행 모두 검사 통과 시 자동 배포한다. 배포와 복구 명령은 Jenkinsfile에 포함되어 있다.

## 3. 결과 확인과 복구

빌드 번호와 커밋으로 네 이미지에 같은 태그를 붙인다. pxdv-db는 초기화 SQL이 포함된 PostgreSQL 이미지다. 실제 데이터는 VM의 pxdv_pgdata 볼륨에 유지된다. 초기화 SQL은 빈 볼륨에서만 실행한다.

```bash
cd /opt/docker/pxdv
docker compose -p pxdv ps
curl -fsS http://127.0.0.1:8085/api/healthz
```

다른 PC에서 확인하려면 다음 터널을 유지한 채 http://127.0.0.1:8085 를 연다.

```bash
ssh -L 8085:127.0.0.1:8085 nicona@192.168.0.10
```

기동이나 HTTP 검사 실패 시 직전 compose.yaml로 서비스를 다시 시작한다. 최초 배포 실패 시 서비스만 중지하고 DB 볼륨은 남긴다. 성공한 배포의 직전 파일은 compose.previous.yaml에 보관한다. 이미지 복구는 DB 데이터 변경을 되돌리지 않는다. SSH 단절 등으로 작업이 중간에 종료되면 VM에서 compose.yaml의 태그와 실행 상태를 대조한다. 인증 없는 연구용 UI이므로 외부 공개 전 접근 제어를 구성한다.
