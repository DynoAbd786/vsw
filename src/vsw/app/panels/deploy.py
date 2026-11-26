from PySide6.QtWidgets import QLabel, QPushButton

from vsw.app.panels import Panel
from vsw.app.session import Step


class DeployPanel(Panel):
    title = "5. Deploy"
    help = "Expands the stent against the wall on the GPU, lays the braid and runs every check."

    def __init__(self, window):
        super().__init__(window)
        self.deploy_button = QPushButton("Deploy")
        self.deploy_button.clicked.connect(self.deploy)
        self.replay_button = QPushButton("Replay expansion")
        self.replay_button.clicked.connect(self.replay)
        self.layout_.addWidget(self.deploy_button)
        self.layout_.addWidget(self.replay_button)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.layout_.addWidget(self.status)
        self.layout_.addStretch(1)

    def deploy(self) -> None:
        def done(dep):
            self.viewer.play_expansion(dep.expansion.frames, on_finished=lambda: self.viewer.show_result(dep))
            self.window_.go_to(Step.INSPECT)

        self.window_.start_job(self.session.deploy, done)

    def replay(self) -> None:
        dep = self.session.deployment
        if dep is not None:
            self.viewer.play_expansion(dep.expansion.frames, on_finished=lambda: self.viewer.show_result(dep))

    def refresh(self) -> None:
        s, busy = self.session, self.window_.busy
        self.deploy_button.setEnabled(s.placement is not None and not busy)
        self.replay_button.setEnabled(s.deployment is not None and not busy)
        dep = s.deployment
        self.status.setText("" if dep is None else
                            ("All checks pass." if dep.passed else "Some checks fail; see Inspect.") +
                            f" {sum(dep.timings.values()):.1f} s.")
