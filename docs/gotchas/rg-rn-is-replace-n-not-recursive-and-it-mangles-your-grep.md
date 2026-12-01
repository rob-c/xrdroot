---
title: "rg -rn is rg --replace \\\"n\\\", not recursive grep"
kind: "gotcha"
summary: "rg's -r is --replace: `rg -rn \"SetLogy\" src/` rewrites every match as \"n\" in the display and looks like tampering; the flag is -n, and -rln replaces with \"ln\"."
tags: [rg, ripgrep, replace, grep, tooling, display-mangling]
created: "2026-11-30T20:33:05.959Z"
updated: "2026-11-30T20:33:05.959Z"
---
`rg -rn "pattern" PATH` does not mean "recursive with line numbers". rg's `-r` is `--replace`: the command replaces every match with the literal string "n" in the **displayed output only** — the files are untouched, but `def SetTimeDisplay` prints as `def Setn`, `"fTimeDisplay"` as `"fn"`, `each time` as `each n`, and `GetLogy()` as `n()`. It looks like a prompt injection or a tampered file, and sends you down a rabbit hole of distrust. The same trap with more flags: `rg -rln` replaces with "ln", `rg -rf` with "f".

## The giveaway

Only the replaced output is mangled. `printf "time TimeDisplay Logy\n"` through the same shell comes through byte-exact, and a plain `busybox sed -n` on the same file shows the true text. If a grep result looks like words were eaten, check the flags before doubting the file.

## The right spellings

```text
rg -rn  "SetLogy" src/   # WRONG: --replace "n" — mangles every match in the display
rg -n   "SetLogy" src/   # right: line numbers only
rg -ln  "SetLogy" src/   # files-with-matches + line numbers, no replacement
rg -rl  ...              # also wrong: replaces matches with "l"
```

I hit it twice in one session: once reading `TAxis::SetTimeDisplay` (spent a turn checking whether the tool output was tampered with before spotting the flag), and once with `rg -rln` hunting for `Stack(...)` constructions — the results looked corrupted again before I recognised the same cause.
