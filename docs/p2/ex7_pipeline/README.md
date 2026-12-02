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

## Result
| Step | Link |
|---|---|
| 1. Issue | [#1 Add MPEG-DASH output next to HLS](https://github.com/RequenaUPF/practice1/issues/1) |
| 2. Agent implementation + PR | [PR #2](https://github.com/RequenaUPF/practice1/pull/2), branch `ai/issue-1-dash`, log [`agent_log.md`](../../../evidence/p2/ex7/agent_log.md) |
| 3. Second AI review | **GitHub Copilot** (not Claude): verdict **REQUEST CHANGES**, 11 findings. Posted on the PR; verbatim copy in [`review_copilot.md`](../../../evidence/p2/ex7/review_copilot.md) (on the branch until merged) |
| 2b. Agent's answer | commit "Ex7 (P2, #1) review round": 7 findings accepted, 1 partly, 3 rejected with evidence ([`review_triage.md`](../../../evidence/p2/ex7/review_triage.md)); 154 tests green |
| 4. Decision | **MERGE**, justified in the [PR comment "Decision (step 4)"](https://github.com/RequenaUPF/practice1/pull/2) |
| Follow-up | [#3](https://github.com/RequenaUPF/practice1/issues/3): two pre-existing defects the agent found, kept out of the PR |

Why the second reviewer is Copilot and not the Gemini Action: the Gemini workflow needs a
`GEMINI_API_KEY` secret that is not configured (the job skips cleanly without it), and the
agent's attempts to send the diff to Gemini from Marc's browser were blocked by its sandbox.
Copilot Chat read PR #2, issue #1 and AI_CONTEXT.md by itself through GitHub.

**Decision: MERGE**, because:
1. Every acceptance criterion of issue #1 holds and is tested.
2. Copilot's 3 "blockers" were test gaps, not bugs; they are closed with tests on the real
   output (every DASH segment of every rung starts with an I frame; audio set content; one
   rung; no audio), not with arguments.
3. The 3 rejected findings are contradicted by checkable facts (PROMPTS.md entry on `main`,
   existing `segment_s` limits, partial packages never published).
4. Small and isolated (4 files, reuses the ladder of ex 4-5), CI green, 154 tests pass.

Lesson: the second AI found real gaps the implementer missed, but 3 of its 11 findings were
wrong because it only read the diff. Neither AI alone is enough; tests on the real output and
a human decide.

> The decision was taken by the agent on Marc's explicit delegation ("fes-ho tot tu",
> 2 Dec 2026). The merge itself is one click on PR #2 ("Merge pull request"): the agent's
> sandbox did not allow it to press it.
