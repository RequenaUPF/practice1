set -e
ENC="-r 30 -c:v libx264 -crf 20 -preset veryfast -pix_fmt yuv420p -an"
still(){ # name dur
  ffmpeg -v error -y -framerate 30 -i cards/$1.png -vf "format=yuv420p,loop=-1:1,trim=duration=$2,fade=t=in:d=0.4,fade=t=out:st=$(python3 -c "print($2-0.4)"):d=0.4" $ENC sc/tmp.mp4 && mv sc/tmp.mp4 sc/$3.mp4; }
rec(){ # start dur bar out
  ffmpeg -v error -y -ss $1 -t $2 -i gui.webm -i cards/bar_$3.png -filter_complex "[0:v]fps=30,scale=1280:720,setsar=1[v];[v][1:v]overlay=0:H-70,format=yuv420p,fade=t=in:d=0.3,fade=t=out:st=$(python3 -c "print($2-0.3)"):d=0.3" $ENC sc/tmp.mp4 && mv sc/tmp.mp4 sc/$4.mp4; }
still 01_title 6 a01; still 02_timeline 9 a02; still 03_ch1 4 a03
rec 0 26 conv a04; rec 26 8 res a05
still 05_ch2 4 a06
ffmpeg -v error -y -i grid_raw.mp4 -i cards/bar_grid.png -filter_complex "[0:v][1:v]overlay=0:H-70,format=yuv420p,fade=t=in:d=0.3,fade=t=out:st=9.2:d=0.3" -t 9.5 $ENC sc/tmp.mp4 && mv sc/tmp.mp4 sc/a07.mp4
still 07_chart 12 a08; still 08_numbers 12 a09; still 09_ch3 4 a10; still 10_ladder 10 a11
rec 34 16 hls a12; rec 50 14 switch a13
still 11_ch4 4 a14; still 12_pipeline 12 a15; still 13_bug 14 a16; still 14_stats 9 a17; still 15_outro 7 a18
ls sc/a*.mp4 | sed "s/^/file '/; s/$/'/" | sed "s#file 'sc/#file '#" > sc/list.txt
cd sc && ffmpeg -v error -y -f concat -safe 0 -i list.txt -c copy ../concat.mp4 && cd ..
ffmpeg -v error -y -i concat.mp4 -f lavfi -i anullsrc=r=48000:cl=stereo -map 0:v -map 1:a -c:v copy -c:a aac -b:a 64k -shortest -movflags +faststart monster_api_p2.mp4
