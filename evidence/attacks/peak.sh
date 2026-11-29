#!/bin/bash
# peak.sh reset|show  -> max memory of each api/ffmpeg container (cgroup v1)
cd "$(dirname "$0")/../.."
for id in $(docker compose ps -q); do
  n=$(docker inspect -f '{{.Name}}' $id); f=/sys/fs/cgroup/memory/docker/$id/memory.max_usage_in_bytes
  if [ "$1" = reset ]; then echo 0 > $f; else echo "$n peak: $(( $(cat $f) / 1048576 )) MiB"; fi
done
