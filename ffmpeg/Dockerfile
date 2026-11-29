# FFmpeg container (ex 2): its only job is running ffmpeg.
# Ubuntu 24.04's ffmpeg (6.1) already ships the libraries used in S1 ex 1:
# libx264, libx265, libaom, libsvtav1, libopenjpeg.
FROM ubuntu:24.04
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
