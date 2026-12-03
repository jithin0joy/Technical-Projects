from __future__ import annotations

import sys
from PySide6.QtWidgets import QApplication
from smartmouse.edition import product_name
from smartmouse.icon import app_icon
from smartmouse.ui.main_window import SmartMouseWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(product_name())
    app.setOrganizationName("SmartMouse")
    app.setOrganizationDomain("smartmouse.local")
    app.setWindowIcon(app_icon())
    window = SmartMouseWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
