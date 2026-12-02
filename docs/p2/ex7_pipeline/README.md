# P2 ex 7 - AI pipeline: issue -> agent -> PR -> AI review -> Marc decides

| Step | Who | How |
|---|---|---|
| 1. Issue | Marc | [`issue.md`](issue.md) pasted as a GitHub issue |
| 2. Implementation + PR | Claude Code (GitHub Action) | [`.github/workflows/ai-implement.yml`](../../../.github/workflows/ai-implement.yml), triggered by the label `ai-implement` |
| 3. Automatic review | Gemini (GitHub Action) | [`.github/workflows/ai-review.yml`](../../../.github/workflows/ai-review.yml), on every PR |
| 4. Merge or not | Marc | reads the diff, the CI output and the review |

## Set up (once)
1. Repo -> Settings -> Secrets and variables -> Actions: add `ANTHROPIC_API_KEY` and
   `GEMINI_API_KEY`.
2. Settings -> Actions -> General -> Workflow permissions: "Read and write" + "Allow GitHub
   Actions to create and approve pull requests".
3. Create the label `ai-implement`.

## Run
1. New issue with the content of `issue.md`, add label `ai-implement`.
2. Wait for the PR (Actions tab shows the agent's log: save it as `agent_log.md` here).
3. The review comment appears on the PR.

## What is already done (local run of the pipeline)
- Step 2 done locally: branch **`ai/issue-1-dash`** (commit "Ex7 (P2, closes #1)"), log in
  [`evidence/p2/ex7/agent_log.md`](../../../evidence/p2/ex7/agent_log.md), 149 tests green,
  real MPD in [`evidence/p2/ex7/manifest.mpd.txt`](../../../evidence/p2/ex7/manifest.mpd.txt).
- Step 3 ready: [`review_prompt.md`](review_prompt.md) (paste in Gemini), or push the branch and
  open the PR so `ai-review.yml` runs.
- To turn the local branch into the real PR:
  ```bash
  git push -u origin ai/issue-1-dash
  gh pr create --base main --head ai/issue-1-dash --title "Add MPEG-DASH output (POST /video/dash)" --body "Closes #1. Implemented by Claude Code (log: evidence/p2/ex7/agent_log.md)."
  ```

## Result (fill in after running it)
- Issue: <link>
- PR: <link>
- AI review: <link to the comment>
- **Decision (Marc): MERGE / DO NOT MERGE**, because:
  - ...
