FROM postgres:17-alpine
COPY aqi.sql /docker-entrypoint-initdb.d/aqi.sql
