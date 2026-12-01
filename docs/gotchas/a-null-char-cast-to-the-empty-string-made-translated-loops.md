---
title: "A null char* cast to the empty string made translated loops never end"
kind: "gotcha"
summary: "char_pointer used to fold None into \"\", so translated while-assign loops over char* spun forever on a phantom empty entry."
tags: [char_pointer, pycxx, translation, loops, null]
created: "2026-12-01T11:50:37.055Z"
updated: "2026-12-01T11:50:37.055Z"
---
A translated `while ((direntry = (char *)gSystem->GetDirEntry(dirp)))` never ended: the loop spun on an empty entry until the harness killed it. The cause is one line — `char_pointer(None)` returned `""`.

## What happens

`pycxx` emits `(x := char_pointer(...)) is not None` for a `char*`-typed while-assign — the null test is right in C. But `char_pointer`, the runtime stand-in for `(char *)`, folded `None` into `""` so the *cast* never produced null, and `"" is not None` is true forever. The loop then read a phantom empty entry, and `importCode.C` recursed into `dirname + "/" + ""`, ending at a `mkdir` of no name.

## What to do

A null `char*` must stay `None` through the cast (commit 8da4a8fa): consumers of text already treat `None` as the empty string — `cstr` does, and `printf` answers glibc's `(null)` for one, which is what the codebase was built for. When a translated loop over a `char*` source never ends, check whether the cast is erasing the null before blaming the iterator.
