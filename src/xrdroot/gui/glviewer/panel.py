"""The controls beside the 3-D viewer: ROOT's viewer editor, and what ROOT's lacks.

ROOT's viewer has its settings in the editor at its side (``TGLViewerEditor``): the
style, the colours, the guides, the clip. These are those, with ROOT's names - the
cameras as the viewer's Camera menu names them - and beyond them the controls that
make a detector easier to look into: pull it apart, make it see-through, choose how
deep to show it, set it turning, and hide or isolate the piece picked.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

__all__ = ["Panel", "CAMERA_NAMES", "STYLE_NAMES", "AXES_NAMES", "CLIP_NAMES"]

#: The cameras, as ``TGLSAViewer``'s Camera menu names them, in ``ECameraType``'s order.
CAMERA_NAMES = (
    "Perspective (Floor XOZ)", "Perspective (Floor YOZ)", "Perspective (Floor XOY)",
    "Orthographic (XOY)", "Orthographic (XOZ)", "Orthographic (ZOY)", "Orthographic (ZOX)",
    "Orthographic (XnOY)", "Orthographic (XnOZ)", "Orthographic (ZnOY)", "Orthographic (ZnOX)",
)  # fmt: skip

#: ``TGLRnrCtx::EStyle``, as the editor names the styles.
STYLE_NAMES = ("Fill", "Outline", "Wireframe")

#: ``TGLUtil::EAxesType``: no axes, axes along the scene's edges, or through the origin.
AXES_NAMES = ("No axes", "Axes on the edges", "Axes at the origin")

#: The clips the panel offers: none, a plane across one axis, or a box cut out of the middle.
CLIP_NAMES = ("No clip", "Plane across x", "Plane across y", "Plane across z", "Box")

#: The width of the panel, in pixels: ROOT's editor's.
WIDTH = 230


class Panel:
    """The viewer's controls, each changing the view it is given."""

    def __init__(self, view: Any) -> None:
        from PySide6 import QtWidgets

        self.view = view
        self.widgets = QtWidgets
        self.widget = QtWidgets.QWidget()
        self.widget.setFixedWidth(WIDTH)
        self.widget.setObjectName("GLViewerPanel")
        self._layout = QtWidgets.QVBoxLayout(self.widget)
        self._layout.setContentsMargins(6, 6, 6, 6)
        for build in (self._style, self._camera, self._guides, self._clip, self._looks,
                      self._picking):  # fmt: skip
            self._layout.addWidget(build())
        self._layout.addStretch(1)

    def _box(self, title: str) -> tuple[Any, Any]:
        box = self.widgets.QGroupBox(title)
        return box, self.widgets.QVBoxLayout(box)

    def _combo(self, names: tuple[str, ...], changed: Callable[[int], None]) -> Any:
        made = self.widgets.QComboBox()
        made.addItems(list(names))
        made.currentIndexChanged.connect(changed)
        return made

    def _slider(self, low: int, high: int, value: int, changed: Callable[[int], None]) -> Any:
        from PySide6 import QtCore

        made = self.widgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        made.setRange(low, high)
        made.setValue(value)
        made.valueChanged.connect(changed)
        return made

    def _button(self, text: str, clicked: Callable[[], None]) -> Any:
        made = self.widgets.QPushButton(text)
        made.clicked.connect(lambda *_: clicked())
        return made

    # -- the sections -------------------------------------------------------------

    def _style(self) -> Any:
        box, layout = self._box("Style")
        self.styles = [self.widgets.QRadioButton(name) for name in STYLE_NAMES]
        for index, button in enumerate(self.styles):
            button.toggled.connect(lambda on, index=index: on and self.view.apply(style=index))
            layout.addWidget(button)
        self.styles[0].setChecked(True)
        return box

    def _camera(self) -> Any:
        box, layout = self._box("Camera")
        self.cameras = self._combo(CAMERA_NAMES, self.view.camera)
        layout.addWidget(self.cameras)
        layout.addWidget(self._button("Reset camera", self.view.reset_camera))
        self.rotating = self.widgets.QCheckBox("Turn round")
        self.rotating.toggled.connect(lambda on: self.view.rotate(on))
        layout.addWidget(self.rotating)
        return box

    def _guides(self) -> Any:
        box, layout = self._box("Guides")
        self.dark = self.widgets.QCheckBox("Dark background")
        self.dark.toggled.connect(self._dark_changed)
        self.axes = self._combo(AXES_NAMES, lambda index: self.view.apply(axes=index))
        self.reference = self.widgets.QCheckBox("Marker at the origin")
        self.reference.toggled.connect(
            lambda on: self.view.apply(reference=[0.0, 0.0, 0.0] if on else None)
        )
        for widget in (self.dark, self.axes, self.reference):
            layout.addWidget(widget)
        return box

    def _clip(self) -> Any:
        box, layout = self._box("Clip")
        self.clips = self._combo(CLIP_NAMES, lambda _index: self._clip_changed())
        self.clip_at = self._slider(0, 100, 50, lambda _value: self._clip_changed())
        layout.addWidget(self.clips)
        layout.addWidget(self.clip_at)
        return box

    def _looks(self) -> Any:
        box, layout = self._box("Look inside")
        self.explode = self._slider(0, 100, 0, lambda v: self.view.apply(explode=v / 100))
        self.opacity = self._slider(5, 100, 100, lambda v: self.view.apply(opacity=v / 100))
        self.depth = self.widgets.QSpinBox()
        self.depth.setRange(1, 30)
        self.depth.setValue(3)
        self.depth.valueChanged.connect(self.view.depth_asked)
        for label, widget in (("Pull apart", self.explode), ("Opacity", self.opacity),
                              ("Depth shown", self.depth)):  # fmt: skip
            layout.addWidget(self.widgets.QLabel(label))
            layout.addWidget(widget)
        return box

    def _picking(self) -> Any:
        box, layout = self._box("Picked")
        self.picked = self.widgets.QLabel("Click a piece to pick it")
        self.picked.setWordWrap(True)
        layout.addWidget(self.picked)
        row = self.widgets.QHBoxLayout()
        for text, act in (("Hide", self.view.hide_picked), ("Isolate", self.view.isolate_picked),
                          ("Show all", self.view.show_all)):  # fmt: skip
            row.addWidget(self._button(text, act))
        layout.addLayout(row)
        layout.addWidget(self._button("Save picture…", self._save))
        return box

    # -- what the controls do -----------------------------------------------------

    def _dark_changed(self, on: bool) -> None:
        self.view.apply(background="#000000" if on else "#ffffff",
                        foreground="#ffffff" if on else "#000000")  # fmt: skip

    def _clip_changed(self) -> None:
        self.view.apply(clip=clip_of(self.clips.currentIndex(), self.clip_at.value() / 100,
                                     self.view.extent))  # fmt: skip

    def _save(self) -> None:
        chosen, _filter = self.widgets.QFileDialog.getSaveFileName(
            self.widget, "Save the viewer's picture", "viewer.png",
            "Pictures (*.png *.jpg *.webp *.svg)",
        )
        if chosen:
            self.view.picture(chosen)

    # -- showing what the view has --------------------------------------------------

    def show_settings(self) -> None:
        """The controls set to the view's settings, without each telling the view again."""
        settings = self.view.settings
        quiet = [self.dark, self.axes, self.reference, self.explode, self.opacity, *self.styles]
        for widget in quiet:
            widget.blockSignals(True)
        self.styles[int(settings["style"])].setChecked(True)
        self.dark.setChecked(_dark(settings["background"]))
        self.axes.setCurrentIndex(int(settings["axes"]))
        self.reference.setChecked(settings["reference"] is not None)
        self.explode.setValue(round(100 * float(settings["explode"])))
        self.opacity.setValue(round(100 * float(settings["opacity"])))
        for widget in quiet:
            widget.blockSignals(False)

    def show_camera(self) -> None:
        self.cameras.blockSignals(True)
        self.cameras.setCurrentIndex(self.view.camera_type)
        self.cameras.blockSignals(False)

    def show_rotating(self, on: bool) -> None:
        self.rotating.blockSignals(True)
        self.rotating.setChecked(on)
        self.rotating.blockSignals(False)

    def show_depth(self, depth: int) -> None:
        self.depth.blockSignals(True)
        self.depth.setValue(int(depth))
        self.depth.blockSignals(False)

    def show_picked(self, path: str) -> None:
        self.picked.setText(path or "Click a piece to pick it")


def _dark(colour: str) -> bool:
    """Whether a ``#rrggbb`` background is dark, by its brightness."""
    red, green, blue = (int(colour[at: at + 2], 16) for at in (1, 3, 5))
    return 0.3 * red + 0.59 * green + 0.11 * blue < 128


def clip_of(kind: int, at: float, extent: tuple[list[float], list[float]]) -> dict[str, Any]:
    """The page's clip for a choice of the panel's: a plane across an axis at fraction ``at``
    of the scene - cutting away what is beyond it - or a box of that fraction of the scene
    cut out of its middle."""
    low, high = extent
    if 1 <= kind <= 3:
        axis = kind - 1
        normal = [1.0 if each == axis else 0.0 for each in range(3)]
        return {"type": 1, "data": [*normal, -(low[axis] + at * (high[axis] - low[axis])), 0, 0]}
    if kind == 4:
        pairs = list(zip(low, high, strict=True))
        return {"type": 2, "data": [*((lo + hi) / 2 for lo, hi in pairs),
                                    *(at * (hi - lo) for lo, hi in pairs)]}  # fmt: skip
    return {"type": 0, "data": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]}
