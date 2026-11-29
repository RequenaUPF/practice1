# FFmpeg container (ex 2, reviewed in ex 9): its only job is running ffmpeg.
# Ubuntu 24.04's ffmpeg (6.1) already ships the libraries used in S1 ex 1:
# libx264, libx265, libaom, libsvtav1, libopenjpeg.
FROM ubuntu:24.04
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app \
    && mkdir /data && chown app /data
# Job loop used by docker-compose (ex 5). `docker run <image> -version` still runs plain ffmpeg.
COPY worker.sh /usr/local/bin/worker.sh
USER app
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
