"""The sign-in screen: fitskit needs an account (email + password) before the window app opens.
Two tabs: "Sign in" for returning users, "Create account" for new ones."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .. import auth
from .style import set_role
from .worker import start


class SignInDialog(QDialog):
    """Modal. Accepted once someone is signed in; Quit rejects it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread = None
        self.user = None
        self.setWindowTitle("fitskit: sign in")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 18)
        logo = QLabel()
        from .main import app_icon
        logo.setPixmap(app_icon().pixmap(52, 52))
        logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        title = QLabel("Welcome to fitskit")
        set_role(title, "title")
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)

        self.tabs = QTabWidget()
        # --- sign in
        tab_in = QWidget()
        f = QFormLayout(tab_in)
        self.in_email = QLineEdit(placeholderText="you@example.com")
        self.in_password = QLineEdit(echoMode=QLineEdit.Password)
        f.addRow("Email", self.in_email)
        f.addRow("Password", self.in_password)
        self.forgot = QToolButton(text="Forgot password?", autoRaise=True)
        self.forgot.clicked.connect(self.forgot_password)
        f.addRow("", self.forgot)
        self.in_password.returnPressed.connect(self.sign_in)
        self.tabs.addTab(tab_in, "Sign in")
        # --- create account
        tab_up = QWidget()
        g = QFormLayout(tab_up)
        self.up_name = QLineEdit(placeholderText="Your name")
        self.up_email = QLineEdit(placeholderText="you@example.com")
        self.up_password = QLineEdit(echoMode=QLineEdit.Password,
                                     placeholderText=f"at least {auth.MIN_PASSWORD} characters")
        self.up_password2 = QLineEdit(echoMode=QLineEdit.Password)
        g.addRow("Name", self.up_name)
        g.addRow("Email", self.up_email)
        g.addRow("Password", self.up_password)
        g.addRow("Password again", self.up_password2)
        self.up_password2.returnPressed.connect(self.sign_up)
        self.tabs.addTab(tab_up, "Create account")
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.status)
        note = QLabel("fitskit keeps only your name and email on this computer, never your password. "
                      "You stay signed in, so it also works offline later.")
        note.setWordWrap(True)
        set_role(note, "muted")
        lay.addWidget(note)
        row = QHBoxLayout()
        self.quit_button = QPushButton("Quit")
        self.quit_button.setAutoDefault(False)
        self.quit_button.clicked.connect(self.reject)
        row.addWidget(self.quit_button)
        row.addStretch(1)
        self.go_button = QPushButton("Sign in")
        set_role(self.go_button, "primary")
        self.go_button.setDefault(True)
        self.go_button.clicked.connect(self._go)
        row.addWidget(self.go_button)
        lay.addLayout(row)
        self.in_email.setFocus()
        if auth.client_config() is None:
            self._say(auth.NOT_SET_UP, "danger")
            self.go_button.setEnabled(False)

    # ---------------------------------------------------------------- helpers --
    def _say(self, msg, role="muted"):
        self.status.setText(msg[:1].upper() + msg[1:] if msg else "")
        set_role(self.status, role)

    def _tab_changed(self, i):
        self.go_button.setText("Sign in" if i == 0 else "Create account")
        self._say("")
        (self.in_email if i == 0 else self.up_name).setFocus()

    def _go(self):
        self.sign_in() if self.tabs.currentIndex() == 0 else self.sign_up()

    def _busy(self, busy, text=""):
        for w in (self.go_button, self.tabs, self.forgot):
            w.setEnabled(not busy)
        if busy:
            self._say(text)

    def _run(self, fn, done, busy_text):
        self._busy(True, busy_text)
        self._thread = start(self, lambda progress: fn(), lambda *_: None, done,
                             lambda m: self._say(m, "danger"), self._ended)

    def _ended(self):
        self._thread = None
        self._busy(False)

    # ---------------------------------------------------------------- actions --
    def sign_in(self):
        email, pw = self.in_email.text(), self.in_password.text()
        self._run(lambda: auth.sign_in(email, pw), self._signed_in, "Signing in…")

    def _signed_in(self, user):
        self.user = user
        self.accept()

    def sign_up(self):
        if self.up_password.text() != self.up_password2.text():
            self._say("The two passwords are different.", "danger")
            return
        name, email, pw = self.up_name.text(), self.up_email.text(), self.up_password.text()
        self._run(lambda: (auth.sign_up(name, email, pw), email), self._signed_up, "Creating your account…")

    def _signed_up(self, result):
        user, email = result
        if user is not None:
            return self._signed_in(user)
        self.tabs.setCurrentIndex(0)
        self.in_email.setText(email)
        self.in_password.clear()
        self.in_password.setFocus()
        self._say(f"Account created. We've emailed a confirmation link to {email}: open it (check the spam "
                  "folder too), then sign in here.", "ok")

    def forgot_password(self):
        email = self.in_email.text()
        self._run(lambda: (auth.reset_password(email), email), self._reset_sent, "Sending…")

    def _reset_sent(self, result):
        self._say(f"If {result[1]} has an account, a link to choose a new password is on its way.", "ok")

    def reject(self):
        if self._thread is not None:
            self._thread.wait(3000)
        super().reject()


def ensure_signed_in(parent=None) -> bool:
    """True if someone is signed in, asking for it first if needed."""
    if auth.current_user() is not None:
        return True
    dlg = SignInDialog(parent)
    ok = dlg.exec() == QDialog.Accepted
    QApplication.processEvents()
    return ok and auth.current_user() is not None
