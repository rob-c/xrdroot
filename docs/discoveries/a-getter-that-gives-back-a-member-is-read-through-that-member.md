---
title: "A getter that gives back a member is read through that member, not guessed"
kind: "discovery"
summary: "A declared class's getter that returns one of its own members is learned by identity and kept in Whole.calls, so GetHistogram().GetXaxis() resolves instead of being guessed."
tags: [formula, trees, draw, declared-classes, roottest]
created: "2026-12-24T17:20:49.779Z"
updated: "2026-12-24T17:20:49.779Z"
---
A ROOT formula may read a whole-object branch through a getter that gives back one of the object's own members — `Event::GetHistogram()` returns `fH`, so `GetHistogram().GetXaxis().GetXmax()` is `fH.fXaxis.fXmax`. The formula layer now learns which member each getter gives back, by identity, so the rest of the name is read off that member instead of guessed.

```mermaid
flowchart LR
    E["GetHistogram()<br/>.GetXaxis().GetXmax()"] --> M["Whole.member()"]
    M --> W["written(): getter spellings"]
    M --> TC["through_calls(): calls map"]
    TC -->|"GetHistogram → fH"| S["_spelled(fH, GetXaxis, GetXmax)"]
    S --> P["fH.fXaxis.fXmax in paths"]
    M --> A["answered(): the old guess"]
    D["declared._given_by<br/>make object, call, compare by identity"] --> C["Answered.gives"]
    C --> L["learned() fills Whole.calls"]
```

## How it is decided

`xrdroot/pyroot/core/declared.py::_given_by` asks the class once per method whose return type is not a number: make the object from one sampled entry's record, call the method, then look for the member of the `_fills_of` table that `is` the returned object. A method that builds a fresh object (`All()` returning a `std::vector` by value), hands back an element (`&fAxes.front()`), or cannot be asked of the sample (an empty collection) reports no member.

`Answered` carries that answer as its third field `gives`; `formula/objects.py` stores the non-empty ones in `Whole.calls` (method name → member path) and `Whole.member()` rewrites the call into the member before it consults its guessing fallback (`answered()`). A getter that gives a member back is **not** offered as a column of its own — an object is not a number to bin.

## Why the guess was not enough

`Whole.answered()` guesses the method's member from what follows it: it tries each object the expression has reached and keeps the one holding the rest of the name. That finds `fH.fXaxis.fXmax` for an `Event` that has no other `TH1F` member, and it silently picks the wrong member when it has. It also fails outright (a `FormulaError`, or an `UnsupportedFeatureError` naming the "getter that names a member" rule) whenever the rest of the chain contains another getter that spells no member — which is exactly the roottest `treeformula/event` case, 34 tests plus the 27 in `tree/fastcloningeventtree`.

## Boundaries

The discovery is per declared class and cached with `_METHODS_OF`, so it costs one call per object-returning method the first time a class is consulted, and nothing afterwards. Nothing here needs the file: a session that declares no class has an empty `calls` and behaves exactly as before.
