"""Small sign-in/registration screen shown before opening the dashboard."""

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from speed_tracker.infrastructure.paths import get_default_profile_path
from speed_tracker.infrastructure.profiles import Profile, ProfileError, register_profile, sign_in


class ProfileDialog(QDialog):
    def __init__(self, path: Path | None = None) -> None:
        super().__init__()
        self.profile: Profile | None = None
        self.setWindowTitle("Speed Tracker — Profile")
        self.setMinimumWidth(530)
        layout = QVBoxLayout(self)
        heading = QLabel("Your personal speed history")
        heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        layout.addWidget(heading)
        note = QLabel("One local database per profile. No cloud account is required.")
        note.setWordWrap(True)
        layout.addWidget(note)

        fields = QFormLayout()
        self.path = QLineEdit(str(path or get_default_profile_path()))
        picker = QPushButton("Browse…")
        picker.clicked.connect(self._browse)
        path_layout = QHBoxLayout()
        path_layout.addWidget(self.path)
        path_layout.addWidget(picker)
        holder = QWidget()
        holder.setLayout(path_layout)
        fields.addRow("Profile file", holder)
        self.username = QLineEdit()
        self.username.setMaxLength(64)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMaxLength(256)
        fields.addRow("Username", self.username)
        fields.addRow("Password", self.password)
        self.confirmation = QLineEdit()
        self.confirmation.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirmation.setMaxLength(256)
        fields.addRow("Confirm (new only)", self.confirmation)
        layout.addLayout(fields)

        self.message = QLabel(
            "New profile: choose an unused .db filename and a password (8+ characters)."
        )
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QHBoxLayout()
        self.login_button = QPushButton("Sign in")
        self.login_button.setDefault(True)
        self.login_button.clicked.connect(self._login)
        self.create_button = QPushButton("Create profile")
        self.create_button.clicked.connect(self._create)
        self.adopt_button = QPushButton("Protect old history…")
        self.adopt_button.clicked.connect(self._adopt)
        for button in (self.login_button, self.create_button, self.adopt_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.username.setFocus()

    def _browse(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Open local profile",
            str(Path(self.path.text()).parent),
            "SQLite (*.db *.sqlite3)",
        )
        if filename:
            self.path.setText(filename)

    def _authenticate(self, *, create: bool = False, adopt: bool = False) -> None:
        try:
            if not self.path.text().strip():
                raise ProfileError("Enter or choose a profile file.")
            path = Path(self.path.text())
            username, password = self.username.text(), self.password.text()
            if create and self.confirmation.text() != password:
                raise ProfileError("Passwords do not match.")
            self.profile = (
                register_profile(path, username, password, adopt=adopt)
                if create
                else sign_in(path, username, password)
            )
        except ProfileError as exc:
            self.message.setText(str(exc))
            self.password.clear()
            self.confirmation.clear()
            self.password.setFocus()
            return
        self.password.clear()
        self.confirmation.clear()
        self.accept()

    def _login(self) -> None:
        self._authenticate()

    def _create(self) -> None:
        self._authenticate(create=True)

    def _adopt(self) -> None:
        answer = QMessageBox.question(
            self,
            "Protect existing history",
            "Attach this account to the existing unprotected database? "
            "Only continue if the history belongs to you.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._authenticate(create=True, adopt=True)
