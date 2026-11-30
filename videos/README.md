# videos/

Put Big Buck Bunny here (it is **not** in git, see `.gitignore`):

1. Download `bbb_sunflower_1080p_30fps_normal.mp4.zip` from the official site
   (https://peach.blender.org/download/ -> https://download.blender.org/demo/movies/BBB/).
2. Unzip it here, so you have `videos/bbb_sunflower_1080p_30fps_normal.mp4`.

`docker compose` mounts this folder read-only at `/videos` in both containers. Any video in
it can be used by name: `-F source=bbb_sunflower_1080p_30fps_normal.mp4`.
Saving an endpoint's output here (`-o videos/bbb_20s_4tracks.mp4`) makes it usable as a
`source` too.
