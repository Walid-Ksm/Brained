FROM golang:1.24-alpine AS build
WORKDIR /source
ADD https://codeload.github.com/minio/minio/tar.gz/refs/tags/RELEASE.2025-09-07T16-13-09Z /tmp/minio.tar.gz
RUN tar -xzf /tmp/minio.tar.gz --strip-components=1 -C /source \
    && CGO_ENABLED=0 go build -p 2 -trimpath -ldflags="-s -w" -o /minio .

FROM alpine:3.21
COPY --from=build /minio /usr/local/bin/minio
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 9000
ENTRYPOINT ["/usr/local/bin/minio"]
