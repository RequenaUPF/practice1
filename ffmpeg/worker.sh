#!/bin/bash
# FFmpeg worker (ex 5). The API talks to this container through the shared volume:
#   1. the API writes  /data/jobs/<id>.job  (first line: ffmpeg or ffprobe (S2),
#      then the arguments, one per line)
#   2. this loop claims it (rename to .running: atomic, so several workers can share the queue),
#      runs the program and writes stdout to <id>.out (ffprobe's JSON), stderr to <id>.log
#      and the exit code to <id>.rc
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
        prog="${args[0]}"
        args=("${args[@]:1}")
        case "$prog" in      # only these two programs, never a command taken from the file
            ffmpeg)  cmd=(ffmpeg -nostdin -y -hide_banner) ;;
            ffprobe) cmd=(ffprobe) ;;
            *)       echo "unknown program" > "$id.log"; echo 127 > "$id.rc"
                     rm -f "$id.running"; continue ;;
        esac
        timeout "${JOB_TIMEOUT:-60}" "${cmd[@]}" "${args[@]}" > "$id.out" 2> "$id.log"
        echo $? > "$id.rc.tmp" && mv "$id.rc.tmp" "$id.rc"   # .rc appears complete or not at all
        rm -f "$id.running"
    done
    sleep 0.05
done
