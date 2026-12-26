`TPluginHandler::LoadPlugin()` returns `0` on success and `-1` when no plugin library can be loaded; a file reader that finds a handler and gets `-1` must fall back to its built-in reader rather than treat the class as unknown.

## Why the fallback matters

`gROOT->GetPluginManager()->FindHandler("TFile", ...)` is present even when no remote plugin exists, so `gFile` and `TFileTests` call `handler->LoadPlugin()` before asking for `TFileRemote` or `TFileNetx`. Answering `-1` keeps those tests on the local implementation and avoids trying to open a network transport this kit does not provide.
