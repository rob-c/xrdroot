---
title: "A late workflow completion notice is a stale prompt, not news"
kind: "gotcha"
summary: "A background workflow's completion notice can arrive after its work is already harvested — treat notices as prompts to re-check workflow_control status, not as news; the repository and results.json win."
tags: [workflow, background-runs, completion-notice, polling, campaign]
created: "2026-12-19T17:31:53.819Z"
updated: "2026-12-19T17:31:53.819Z"
---
A background workflow's completion notice can arrive long after the work it
describes is already in hand. Wave 1 of the gtest/tree campaign delivered its
"16 agents finished" message only after every lane's commits had been polled,
read, merged, tested and integrated — a message that reads like news can
describe a state that was superseded minutes ago.

## What happens

The run's result is delivered back into the conversation when the whole
workflow finishes, but a long multi-lane run may have been harvested piecemeal
before that: lanes' branches were merged (`fix/gtree-l08`, `-l14`, `-l16`,
`ios-base-state`), the suite rerun, and the next wave launched — all while the
completion notice for the first wave was still in flight. When it landed, its
"lane 02 done" summary described commits (`a658d57` and friends) that were
already merged and counted in the post-merge rerun.

## What to do

Treat a late notice as a prompt to re-check status, not as new information.
The status call is checkable at any moment while a run is live or after it
ends; the notification is a courtesy. If a completion summary contradicts
what the repository and the results files say, the repository wins.
