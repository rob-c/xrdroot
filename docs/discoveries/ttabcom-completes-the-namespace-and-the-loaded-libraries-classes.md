`TTabCom::Hook` completes the class names ROOT's prompt knows from the live interpreter table and the dictionaries loaded libraries register, so xrdroot builds its catalogue from the classes in `xrdroot.pyroot` and the ROOT libraries `gSystem` records as loaded.

## What the completer leaves out and adds

A class exported under two names is listed once, under the first spelling sorted, so the `TH1D` alias `TH1K` is not a second completion. `TObjLink` and `TObjOptLink` are xrdroot implementation helpers rather than global C++ class names, so the completer hides them. Loading `libGed` registers `TH1Editor` in ROOT; xrdroot has no C++ dictionaries, so the completer watches the library name `gSystem.GetLibraries()` reports and adds the class names that library owns. Completion itself returns `len(prefix)`; `gTabCom` starts null, as it does in batch ROOT.
