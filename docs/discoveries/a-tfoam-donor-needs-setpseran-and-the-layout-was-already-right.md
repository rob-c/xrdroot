---
title: "A TFoam donor needs SetPseRan, and the layout was already right"
kind: "discovery"
summary: "TFoam's winfo layout already matches ROOT exactly; a donor needs SetPseRan or Initialize truncates the file, and the real bug is the writer emitting 82 bytes of ROOT's 208."
tags: [tfoam, donor, streamer, writer, root-oracle]
created: "2026-11-29T16:06:53.306Z"
updated: "2026-11-29T16:06:53.306Z"
---
The `TFoam` blocker was never the streamer layout: `winfo.INFOS["TFoam"]` already carries ROOT's exact checksum `588353754`, version 2 and all 42 elements, matching a fresh harvest byte for byte. Two things were wrong instead — ROOT refuses to produce a donor without a random generator, and xrdroot's *writer* emits 82 bytes where ROOT's dictionary expects 208.

```bash
# 1. a donor only appears once TFoam has a random generator
cat > mk2.C <<'EOF'
class Rho3 : public TFoamIntegrand { public: Double_t Density(Int_t, Double_t*) override { return 1.0; } };
void mk2() {
   TFile out("foam2.root", "RECREATE");
   TFoam *f = new TFoam("FoamX");
   f->SetkDim(2);
   f->SetRho(new Rho3());
   f->SetPseRan(new TRandom3(42));      // without this: "Random number generator not set"
   f->Initialize();
   f->Write("FoamX");
   out.Close();
}
EOF
~/.local/root-oracle/bin/root -l -b -q mk2.C && ls -l foam2.root      # 41619 bytes, KEY: TFoam FoamX;1

# 2. the remaining gap, seen from ROOT reading our file
~/.local/root-oracle/bin/root -l -b -q -e 'TFile f("/tmp/fx.root"); auto *fo=(TFoam*)f.Get("FoamX"); printf("%s\n", fo->GetName());'
# Error in <TBufferFile::CheckByteCount>: object of class TFoam read too few bytes: 82 instead of 208
```

```mermaid
flowchart TD
    A["new TFoam(name)"] --> B["SetkDim, SetRho"]
    B --> C{"SetPseRan called?"}
    C -->|"no"| D["Initialize errors, file truncated at ~214 bytes"]
    C -->|"yes"| E["donor 41619 bytes with KEY: TFoam"]
    E --> F["harvest matches winfo.INFOS exactly"]
    F --> G["writer emits 82 of 208 bytes -> remaining bug"]
```

## What is left

`TFoam::Write` already returns 1 and puts the key in the file; ROOT finds the key and then reads too few bytes. So the work is in the writer's per-element handling of `TFoam` — the pointer array `fCells` (stype 501), the artificial `fCellsAct` (300), the counted `fPrimAcu`/`fMCvect`/`fRvec`/`fAlpha` (48) and the `TObject*` members `fMCMonit`/`fHistEdg`/`fHistDbg`/`fHistWt`/`fPseRan` (64) — not in `winfo`. Confirm with `tools/io_matrix` and re-check the byte count against ROOT after each member is written.
