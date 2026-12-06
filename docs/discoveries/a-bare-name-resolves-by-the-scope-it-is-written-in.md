---
title: "A bare name resolves by the scope it is written in"
kind: "discovery"
summary: "A namespace's class and a global one may share a bare name, and each is its own - the member of a global class means the global one, as rootcling's own dictionary says"
tags: [namespaces, scope, pycxx, declared-classes]
created: "2026-12-06T04:12:00.000Z"
updated: "2026-12-06T04:12:00.000Z"
---
A bare class name means the class the scope it is written in can see: a namespace's
class belongs to a use inside that namespace, and a global class of the same bare name
is what a member written at global scope means. The translator's flat bare-to-qualified
rewrite could not tell the two apart, and `cms-00`'s dump printed the wrong class for
every `ClassAIns` its objects held.

## The collision the flat rewrite could not see

`roottest`'s `io/datamodelevolution/cms-00` model declares two classes named
`ClassAIns`: `CMS::ClassAIns`, and a global `::ClassAIns` that differs from it - the
global one holds an extra `m_cache` member. `ClassA::m_d` is written with the bare
spelling at global scope, so it means the global class; the flat rewrite handed it
`CMS::ClassAIns` instead, and both classes' layouts collapsed into one emitted under
the namespace's name.

Measured on the 6.40 oracle, with the model's own dictionary built by `rootcling`:

```text
ClassA name: ClassA
[mem] m_d true=ClassAIns full=ClassAIns
ClassAIns name: ClassAIns
```

`TDataMember::GetTrueTypeName()` answers the *spelled* name, and the `TClass` the dumper
walks is the global one. The translator now keys each class by the scope it is declared
in - `(namespace, name)` - so both classes keep their own members, and a member's bare
spelling resolves by the use site: inside the declaring namespace, to the namespace's
class; anywhere else, to the bare name, which is the global class's own.

## The seam

`pycxx`'s `Program.declared_classes` holds one `ClassInfo` per scope, and
`Program.qualified_as(name, where)` answers a bare name for a use at namespace scope
`where`: the qualified name when the use is inside the namespace that declared it, the
bare name when it is not. `_layout` derives a class's own file-facing name from the
namespace it is declared in, and a file's branch class name - the qualified
`LHCb::Track` of `cms-00`'s `ltrack.` - resolves back to the bare name the session
declared it by when the branch is read whole.
