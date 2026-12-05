---
title: "A daemon thread cannot be joined at interpreter exit: close its socket from atexit"
kind: "gotcha"
summary: "A daemon server thread cannot be joined while the interpreter finalises: stop its socket from an atexit hook and poll with handle_request instead of socketserver.shutdown()."
tags: [threads, shutdown, atexit, http.server, tests]
created: "2026-12-04T18:37:27.671Z"
updated: "2026-12-04T18:37:27.671Z"
---
A Python process that started a `THttpServer` hung for 90 seconds at interpreter exit, after the program had already finished: dropping the server in a live interpreter was fine, but the exit-time stop waited for the server's daemon thread, which CPython no longer schedules once finalisation begins. Close the socket from an `atexit` hook instead, and never call `socketserver`'s `shutdown()` from a destructor.

## What happens

`THttpServer` keeps a `weakref.WeakSet` of the servers alive, stops them all from an `atexit` hook (registered at import), and `_Server.stop()` skips its `thread.join()` when `sys.is_finalizing()` is true. The answering loop is `handle_request()` with `timeout = 0.1`, not `serve_forever()`, so the loop looks at a `threading.Event` ten times a second and the join ends immediately; `BaseServer.shutdown()` would block on an event that a frozen daemon thread never sets.

```mermaid
sequenceDiagram
    participant P as program
    participant A as atexit hook
    participant T as answering thread
    P->>A: exit (modules still whole)
    A->>T: stopping.set(), join(5s)
    T-->>A: loop returns within 0.1 s
    A->>A: server_close() frees the port
    Note over P: __del__ afterwards finds _terminated and does nothing
```

## How to notice it

The script has already printed its last line when the hang happens, so a check that only reads stdout sees "ok" while the process leaves with 128+SIGALRM (or is killed by `timeout`). Run an acceptance check as a subprocess and look at its return code, not only at what it printed.
