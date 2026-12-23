---
title: "An escaped-PID notice can be Apple's own system services"
kind: "gotcha"
summary: "An escaped-PID warning can name Apple's SetStoreUpdateService system services; check the path before pkill."
tags: [zombies, escaped-pids, busybox-run, process-hygiene]
created: "2026-12-21T02:37:15.172Z"
updated: "2026-12-21T02:37:15.172Z"
---
The zombie check (`ps aux | rg 'xrdroot run'`) and busybox run's escaped-process warning can both name Apple's own system services. A pytest run under the managed busybox wrapper reported `escaped_pids=…:SetStoreUpdateS`; those PIDs were macOS `CascadeSets.framework` `SetStoreUpdateService` XPC services that the system had spawned during the run window, not anything the test suite started. The check that matters is the `xrdroot run` pattern; never `pkill -f` on a short name an escaped-PID notice prints, because the notice matches substrings of system service names and killing those hits Apple's services rather than test debris.

## How to read an escaped-PID notice

`escaped_pids` from the wrapper means a process left the command's process group and survived. Verify what it is before killing: `ps -p <pid> -o comm=` and check it lives under the worktree or venv. Apple XPC paths (`/System/Library/PrivateFrameworks/…`) are never test debris; the system respawns them anyway.
