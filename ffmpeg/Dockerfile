# FFmpeg container (ex 2, reviewed in ex 9; P2: static build with libvmaf).
#
# P2 ex 3 needs VMAF, and Ubuntu 24.04's ffmpeg (6.1) is NOT built with libvmaf. So the
# binaries come from BtbN's static GPL builds (https://github.com/BtbN/FFmpeg-Builds), which
# include libvmaf (with its built-in models), libx264, libx265, libvpx (VP8/VP9), libaom and
# libsvtav1 (AV1), libopus and libmp3lame. Pinned to the 7.1 release branch.
# Check after building:  docker compose run --rm --entrypoint ffmpeg ffmpeg -filters | grep vmaf
FROM ubuntu:24.04 AS download
ARG FFMPEG_URL=https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n7.1-latest-linux64-gpl-7.1.tar.xz
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL "$FFMPEG_URL" -o /tmp/ffmpeg.tar.xz \
    && mkdir /ffmpeg && tar -xJf /tmp/ffmpeg.tar.xz -C /ffmpeg --strip-components=1

FROM ubuntu:24.04
COPY --from=download /ffmpeg/bin/ffmpeg /ffmpeg/bin/ffprobe /usr/local/bin/
RUN useradd --uid 10001 --create-home app \
    && mkdir /data && chown app /data
# Job loop used by docker-compose (ex 5). `docker run <image> -version` still runs plain ffmpeg.
COPY worker.sh /usr/local/bin/worker.sh
USER app
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
