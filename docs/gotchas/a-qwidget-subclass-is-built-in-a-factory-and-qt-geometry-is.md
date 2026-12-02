---
title: "A QWidget subclass is built in a factory, and Qt's geometry is QtCore's"
kind: "gotcha"
summary: "A painted QWidget's class is made in a factory to keep Qt out of import time; QRectF/QPointF/QSize are then QtCore's and the paint QtGui's, and the class statement needs a mypy ignore."
tags: [qt, pyside6, gui, mypy, painting]
created: "2026-12-02T09:55:49.115Z"
updated: "2026-12-02T09:55:49.115Z"
---
The workbench's plot (`gui/qtbench/plot.py`) must import without Qt, so its `QWidget` subclass cannot be written at module scope: the class is built on the first call and `PlotWidget()` is a factory that returns an instance of it. Painting then reaches two Qt modules, and taking a type from the wrong one is an `AttributeError` at paint time rather than anything mypy can see.

## Which module owns what

- `QtCore`: `QPoint`, `QPointF`, `QRect`, `QRectF`, `QSize`, and the `Qt` namespace itself (`Qt.MouseButton`, `Qt.AlignmentFlag`, `Qt.TextFlag`, `Qt.PenStyle`, `Qt.BrushStyle`).
- `QtGui`: `QColor`, `QPen`, `QBrush`, `QFont`, `QPolygonF`, `QLinearGradient`, `QImage`, `QPainter`, `QPalette`.

The symptom is `AttributeError: module 'PySide6.QtGui' has no attribute 'QRectF'`, raised from inside `paintEvent`, which Qt reports as "Error calling Python override of QWidget::paintEvent()" and then paints nothing. Text flags are their own enum too: `Qt.TextFlag.TextWordWrap`, not `Qt.AlignmentFlag.TextWordWrap`, and `drawText(QRectF, int, str)` wants `int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap)`.

```mermaid
flowchart LR
    A["PlotWidget(parent)"] --> B["_plot_class()"]
    B --> C{"_CLASS empty?"}
    C -->|yes| D["qt_modules() then class _Plot(QWidget)"]
    D --> E["_CLASS.append(_Plot)"]
    C -->|no| F["the class already made"]
    E --> G["instance; isinstance(x, QWidget) holds"]
    F --> G
    G --> H["paint helpers: _qt() gives (QtCore, QtGui)"]
```

## The class statement needs an ignore

PySide6 ships no stubs and `pyproject.toml` sets `ignore_missing_imports`, so the base is `Any` and strict mypy refuses to subclass it. `gui/browser/qt.py`'s `event_filter` carries the same mark for its `QObject`:

```python
    class _Plot(widgets.QWidget):  # type: ignore[misc, name-defined]
```

Building the class once and keeping it in a module-level list means `isinstance` works, a `QVBoxLayout` accepts the instance, and a second call is free. Every method's body is still type-checked, so the ignore buys nothing but the base class.

## 100 % branch coverage punishes a guard

A branch that cannot happen - `if bars is None` after `plot.empty` has already excluded it - has no test to reach it and fails the package's coverage gate. Write the shape so the impossible case cannot be expressed (pick the primary bars with a one-line conditional, clamp with `min`/`max`), rather than guarding it and adding `# pragma: no cover`. A single-line conditional expression or an `or` costs no branch; a multi-line `if` does.
