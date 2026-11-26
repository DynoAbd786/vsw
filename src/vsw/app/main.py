"""`vsw-app`: the desktop app."""
import argparse
import sys

import vsw.app  # noqa: F401  (chooses the Qt binding)
from PySide6.QtWidgets import QApplication


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vsw-app")
    parser.add_argument("--open", help="vessel surface to load at start")
    args = parser.parse_args(argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    from vsw.app.hybrid import HybridWindow
    from vsw.app.session import Session
    from vsw.app.viewer import Viewer
    w = HybridWindow(Session(), Viewer())
    w.show()
    if args.open:
        w.handle_drop([args.open])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
