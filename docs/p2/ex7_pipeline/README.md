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

## Result (fill in after running it)
- Issue: <link>
- PR: <link>
- AI review: <link to the comment>
- **Decision (Marc): MERGE / DO NOT MERGE**, because:
  - ...
