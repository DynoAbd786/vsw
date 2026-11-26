"""Light and dark themes (Fusion style). Dark is the default, like the original FVD sim app. Both are explicit
palettes, so "light" is light even on a dark desktop."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

DARK = {
    QPalette.Window: "#202226", QPalette.WindowText: "#e4e6eb", QPalette.Base: "#16181b",
    QPalette.AlternateBase: "#24272c", QPalette.ToolTipBase: "#2b2e34", QPalette.ToolTipText: "#e4e6eb",
    QPalette.Text: "#e4e6eb", QPalette.Button: "#2a2d33", QPalette.ButtonText: "#e4e6eb",
    QPalette.BrightText: "#ff6b6b", QPalette.Link: "#6aa6ff", QPalette.Highlight: "#3b6fd1",
    QPalette.HighlightedText: "#ffffff", QPalette.PlaceholderText: "#8a8f98", QPalette.Mid: "#8a8f98",
}
DISABLED = {QPalette.Text: "#6b7078", QPalette.WindowText: "#6b7078", QPalette.ButtonText: "#6b7078"}
# Explicit light colours: Qt's standard palette follows the system, which may itself be dark.
LIGHT = {
    QPalette.Window: "#efeff1", QPalette.WindowText: "#1d1f23", QPalette.Base: "#ffffff",
    QPalette.AlternateBase: "#f4f4f6", QPalette.ToolTipBase: "#ffffdc", QPalette.ToolTipText: "#1d1f23",
    QPalette.Text: "#1d1f23", QPalette.Button: "#e6e6e9", QPalette.ButtonText: "#1d1f23",
    QPalette.BrightText: "#b00020", QPalette.Link: "#1f5fbf", QPalette.Highlight: "#3b6fd1",
    QPalette.HighlightedText: "#ffffff", QPalette.PlaceholderText: "#7a7f88", QPalette.Mid: "#8a8f98",
}
LIGHT_DISABLED = {QPalette.Text: "#a0a4ab", QPalette.WindowText: "#a0a4ab", QPalette.ButtonText: "#a0a4ab"}


def apply_theme(dark: bool) -> None:
    app = QApplication.instance()
    app.setStyle("Fusion")
    pal = QPalette()
    for role, colour in (DARK if dark else LIGHT).items():
        pal.setColor(role, QColor(colour))
    for role, colour in (DISABLED if dark else LIGHT_DISABLED).items():
        pal.setColor(QPalette.Disabled, role, QColor(colour))
    app.setPalette(pal)
