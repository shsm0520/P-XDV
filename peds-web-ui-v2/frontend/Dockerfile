FROM nginx:alpine
COPY nginx.conf.template /etc/nginx/nginx.conf.template
COPY 40-select-latest-version.sh /docker-entrypoint.d/40-select-latest-version.sh
RUN chmod +x /docker-entrypoint.d/40-select-latest-version.sh
COPY versions/ /usr/share/nginx/html/
