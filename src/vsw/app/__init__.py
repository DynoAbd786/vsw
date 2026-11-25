"""Desktop app (PySide6 / Qt6). The Qt binding is chosen before pyvistaqt or qtpy is imported."""
import os

os.environ.setdefault("QT_API", "pyside6")
