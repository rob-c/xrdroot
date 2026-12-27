# A closed canvas window must deliver its deferred deletes

A `CanvasWindow` that is merely hidden keeps both its `QMainWindow` and its
`QWebEngineView` alive, and Qt's event loop can later walk into the
half-destroyed web engine - the worker segfaults seen in CI. Dropping a view
from `centralWidget` does not destroy it either: it stays a child of the
window with its renderer attached. `deleteLater()` only schedules destruction;
the event must be delivered (`QCoreApplication.sendPostedEvents(None,
QEvent.Type.DeferredDelete)`) while the application is still alive. On raster
switches the old view is therefore blanked, hidden, deleted and its event
delivered; on `close()` the window goes the same way, and a second close is a
no-op.

## What to do

- Use `_release_view(view)` before replacing the interactive view with the
  raster label, and from `close()`.
- Detach the raster `QLabel` with `setParent(None)` before making the web view
  central: `QMainWindow.setCentralWidget` deletes the previous central widget,
  so a later `setPixmap` would raise on the dead label.
- Keep `close()` idempotent with `self._closed`; tests and `qt.OPEN` may call
  it twice.
