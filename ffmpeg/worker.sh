#!/bin/bash
# FFmpeg worker (ex 5). The API talks to this container through the shared volume:
#   1. the API writes  /data/jobs/<id>.job  (ffmpeg arguments, one per line)
#   2. this loop claims it (rename to .running: atomic, so several workers can share the queue),
#      runs ffmpeg and writes the stderr to <id>.log and the exit code to <id>.rc
#   3. the API waits for <id>.rc, reads the result and deletes the files.
# Input and output files live in /data/work/<request>/, which both containers see.
JOBS="${JOBS_DIR:-/data/jobs}"
mkdir -p "$JOBS"
echo "ffmpeg worker watching $JOBS"
while true; do
    for job in "$JOBS"/*.job; do
        [ -e "$job" ] || continue
        id="${job%.job}"
        mv "$job" "$id.running" 2>/dev/null || continue      # another worker took it
        mapfile -t args < "$id.running"
        timeout "${JOB_TIMEOUT:-60}" ffmpeg -nostdin -y -hide_banner "${args[@]}" \
            > /dev/null 2> "$id.log"
        echo $? > "$id.rc.tmp" && mv "$id.rc.tmp" "$id.rc"   # .rc appears complete or not at all
        rm -f "$id.running"
    done
    sleep 0.05
done
