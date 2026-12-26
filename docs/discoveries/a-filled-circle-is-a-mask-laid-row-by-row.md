# A filled circle is a mask laid row by row

ROOT's `TASImage::DrawCircle` builds an `ASDrawTool` brush and calls libAfterImage's `asim_circle`. Its filled-disc path flood-fills inside the outline, which made smoke tests depend on the brush alpha: issue 23014 showed the fill leaking through the anti-aliased rim for most alphas and hanging at or below `0x8C`. xrdroot instead computes a distance mask over the image and lays each contiguous row run with `fill_rectangle(over=True)`, so transparency is blended per pixel and can never escape the geometry.

## What the method does

A negative `thick` means a filled disc of radius `r`; any other value draws a ring `max(thick, 1)` wide around that radius. The mask is clipped to the image, the colour is parsed by `colour`, and alpha is applied by the existing `blend` arithmetic in `fill_rectangle`. With no picture loaded it emits `Warning in <TASImage::DrawCircle>: no image`, matching `PutPixel` and `DrawLine`.

## Why the tests use the circle geometry

The three ROOT gtests draw opaque, high-alpha and semi-transparent circles at `(32, 32)` with radius 16 on a 64×64 image and check the four corners unchanged and the centre changed. They fail before the fix with `UnsupportedFeatureError: TASImage::DrawCircle is not supported yet`; the mask implementation passes all three, and the xrdroot test also covers the outline mode, zero thickness and the no-image warning.

```mermaid
flowchart LR
    A[DrawCircle x y r text thick] --> B[Distance mask over the image]
    B -->|thick < 0| C[Disc: distance <= r²]
    B -->|otherwise| D[Ring: r-half < distance <= r+half]
    C --> E[Row runs through fill_rectangle over=True]
    D --> E
    E --> F[Copy alpha-blended pixels back]
```
