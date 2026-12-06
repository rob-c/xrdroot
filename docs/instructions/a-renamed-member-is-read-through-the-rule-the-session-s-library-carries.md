# A renamed member is read through the rule the session's library carries

`#pragma read` is rootcling's schema-evolution rule. When a member moves to
another name between the schema a file was written with and the class a session
declares, the read that fills the class consults the rules the *dictionary*
carries — roottest's cms-00 rename trio writes a `Flow` with `charged` and
`neutral` (`execWriteRename.cxx`) and reads it back through one that declares
`sumCharged` and `sumNeutral` (`execReadRename1.cxx`), and the data survives
the move only because the macro's two rules say where it went.

The chain here, each step the same one a dictionary's other knowledge takes:

1. **Parse** — `pycint.library.translate.rename_rules` reads the pragma off the
   build's text, the same way `#pragma extra_include` is read: the one pass a
   dictionary and a compile share is the pass that defines `__ROOTCLING__`,
   which is what guards the pragma in a macro. A rule registers when it moves
   **one member of one class and no more**: both classes the same one (the read
   knows the class it fills, not the class the file was written with), the
   `source` naming exactly one member (`float charged` → `charged`), the
   `target` a member of its own (no `m_d.m_punit` chains), and the `code` the
   move itself — `{ sumCharged = onfile.charged; }` or no code at all. A rule
   that does more — arithmetic (`10*onfile.m_unit`), a call, several sources —
   registers *nothing* and changes nothing, exactly as before.
2. **Store** — the rule travels in the library's manifest
   (`Library.rules`), beside the classes and enumerations it declares, so a
   cached library is as good as a fresh translation; the manifest's version was
   bumped so a library written before the field existed rebuilds.
3. **Register** — loading the library (`loading._ruled`) hands the rules to the
   schema evolution (`pyroot.core.declared.note_renames`), keyed by the class's
   bare name — the same name a translation gives a namespaced class
   (`LHCb::Track` → `Track`).
4. **Consult** — `declared._fill` pairs a member of the class with the row the
   file holds by name first, then by its dimensioned spelling, and only then
   asks the rules (`_moved_from`): a rule fires when the row holds the member
   the file was written with and does not hold the one the class declares now —
   the members themselves are the guard, which is the same test ROOT makes of
   a rule. The on-file version a rule's `version=` names is not carried by a
   row, so the range is not consulted; the shape a version guard would matter
   for — two rules moving different members of one class across versions — is
   the general rule engine's, not the move's.

The one shape the trio needs is the move. What is still open is the rest of the
121 `#pragma read` lines the corpus declares: the `<read>` and `<ioread>` forms
of a genreflex selection file, the LinkDef parse, rules with code that computes
or calls, and the split-branch read's own pairing (`bind.py` pairs the file's
*columns* with the class's members, which a renamed member needs its rule in
too, once a write splits a container member as ROOT's does).

The trio's own fidelity gap is priced as its own row: ROOT's `holder.` branch
*splits* the vector member (`holder.obj` and a member-wise column per member
of `Electron`), where this kit writes one whole record — every test of the
trio reads the kit's own shape and passes, but a file written here is not the
one ROOT writes.
