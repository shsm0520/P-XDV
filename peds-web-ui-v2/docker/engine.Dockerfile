FROM ubuntu:22.04 AS build
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends build-essential autoconf automake libtool flex bison libpq-dev libreadline-dev pkg-config libfl-dev
WORKDIR /build
COPY . .
RUN find . -type f -exec sed -i 's/\r$//' {} + && mkdir -p m4 && autoreconf -fi
RUN ./configure --disable-oracle --disable-monetdb --disable-java --disable-sqlite --disable-debug --prefix=/opt/gprom CPPFLAGS=-I/usr/include/postgresql
RUN make -C src -j4 && make -C src install
FROM ubuntu:22.04
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 libreadline8 && rm -rf /var/lib/apt/lists/*
COPY --from=build /opt/gprom /opt/gprom
ENV LD_LIBRARY_PATH=/opt/gprom/lib
USER nobody
ENTRYPOINT ["/opt/gprom/bin/gprom"]
