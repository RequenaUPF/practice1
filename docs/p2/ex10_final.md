# P2 ex 10 - The final video + reflection

## The video (3 minutes)
- File: `Lab4/video_final/monster_api_p2.mp4` (3:00, 720p, made by the agent: see
  [`ex10_video/`](ex10_video/README.md)). Silent on purpose: add your voice-over or music.
- Link: **https://youtu.be/znt1JDag85M** (YouTube, unlisted, channel of Marc's UPF account; 720p copy
  compressed to 3.6 MB for the upload, same content)
- Format: trailer + tutorial in 4 chapters (GUI demo, Codec Wars with a 2x2 codec comparison
  at 500 kbps, ladder + HLS quality switching, the AI pipeline) + the bug that almost won.

Material the API already produces for it (all reproducible with the README commands):
the GUI at `/ui/` (upload -> codec -> progress -> play), the HLS player switching quality
(`evidence/p2/ex5/`), the Codec Wars chart (`evidence/p2/ex3/codec_wars.png`), the GitHub
issue -> agent PR -> AI review flow (ex 7).

## Reflection: what would I use AI for in a real job, and what not?

> Marc's ideas, explained by him in Catalan and structured and translated into English by
> Claude (the professor allowed AI use in class, 2 December 2026). The opinions are his; the
> two examples from the labs that support them were added by Claude.

Across the four labs (S1 without AI, P1 with prompts, S2 with coding agents, P2 with AI
pipelines) my conclusion is that AI is most useful for **writing and running code and
automations**, and least useful for **setting up and configuring the environment** that the
code runs in.

**What I would use AI for.**

- **Writing code, always reviewed.** In all four labs the AI wrote code much faster than I
  could, and most of it worked, but not all of it. In P2 it produced a clean table and chart
  from a broken quality metric (H.265 and AV1 stuck at ~31 dB at every bitrate), and only a
  check on the numbers caught it. So in a real job the AI writes the code and a person reviews
  it and verifies the results.
- **Orchestrators and automations.** More than using AI as a chat, I would use it to build
  orchestrators and agents that run on their own or when a trigger fires: for example, a video
  is uploaded or opened and that call starts the transcoding, the encoding ladder and the
  packaging, with no one pressing buttons. The pipeline of ex 7 (a GitHub issue, an agent that
  implements it, a second AI that reviews the pull request) is that idea applied to the code
  itself.

**What I would do by hand.**

- **Configuring the environment: Docker, containers, the ecosystem.** Making sure that
  everything is installed, built and configured correctly is very manual and tedious, and in
  my experience AI is not ready for it yet. In P2 the AI wrote a Dockerfile with an ffmpeg that
  includes libvmaf, but it could never build or test it, so VMAF was never measured. That
  part I would do myself, so that I know the ecosystem really works.

**In short:** AI for the execution side, meaning code, automations and agents, with a person
reviewing what it produces; people for setting up and configuring the ecosystem, and for
checking that the results are true.
