"""Properties dock: what exists right now — the vessel, the device, the deployment."""
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

NONE = "—"


class PropertiesView(QTreeWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.setHeaderLabels(["", ""])
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.refresh()

    def sections(self) -> dict[str, list[tuple[str, str]]]:
        s = self.session
        vessel = [("file", s.source_path.name if s.source_path else NONE),
                  ("points", str(s.surface.n_points) if s.surface is not None else NONE),
                  ("open ends", str(len(s.ends)) if s.surface is not None else NONE),
                  ("paths", str(len(s.vessel.paths)) if s.vessel is not None else NONE)]
        p = s.placement
        if p is None:
            device = [("rated size", NONE), ("wires", NONE), ("deployed length", NONE)]
        else:
            d = p.device
            device = [("rated size", f"{d.diameter:.2f} × {d.length:.0f} mm"),
                      ("wires", f"{d.n_wires} × {d.wire_diameter * 1000:.0f} µm"),
                      ("deployed length", f"{p.s_end - p.s_start:.1f} mm")]
        dep = s.deployment
        if dep is None:
            deployment = [("checks", NONE), ("coverage", NONE), ("time", NONE)]
        else:
            failing = [c.name for c in dep.checks if c.passed is False]
            deployment = [("checks", "all pass" if not failing else "failing: " + ", ".join(failing)),
                          ("coverage", NONE if dep.coverage is None else f"{dep.coverage:.1%}"),
                          ("time", f"{sum(dep.timings.values()):.1f} s")]
        return {"Vessel": vessel, "Device": device, "Deployment": deployment}

    def refresh(self) -> None:
        self.clear()
        for title, rows in self.sections().items():
            head = QTreeWidgetItem([title, ""])
            font = head.font(0)
            font.setBold(True)
            head.setFont(0, font)
            self.addTopLevelItem(head)
            for k, v in rows:
                self.addTopLevelItem(QTreeWidgetItem([f"  {k}", v]))
        self.resizeColumnToContents(0)
