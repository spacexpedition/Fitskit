"""fitskit accounts: sign up, confirm email, sign in, forgot password; required by both apps."""

import json
import time

import pytest
from typer.testing import CliRunner

from fitskit.cli import app


class FakeFirebase:
    """Stands in for Firebase Authentication's REST API."""

    def __init__(self):
        self.users = {}  # email -> dict
        self.sent = []  # (kind, email)
        self.calls = []

    def __call__(self, method, data):
        from fitskit.auth import AuthError, MESSAGES
        self.calls.append((method, data))
        if method == "signUp":
            if data["email"] in self.users:
                raise AuthError(MESSAGES["EMAIL_EXISTS"])
            self.users[data["email"]] = {"password": data["password"], "verified": False, "name": "",
                                         "id": f"id{len(self.users)}"}
            return {"idToken": "tok:" + data["email"], "localId": self.users[data["email"]]["id"]}
        if method == "signInWithPassword":
            u = self.users.get(data["email"])
            if u is None or u["password"] != data["password"]:
                raise AuthError(MESSAGES["INVALID_LOGIN_CREDENTIALS"])
            return {"idToken": "tok:" + data["email"], "localId": u["id"]}
        email = data.get("email") or data.get("idToken", "").split(":", 1)[-1]
        if method == "update":
            self.users[email]["name"] = data["displayName"]
            return {}
        if method == "lookup":
            u = self.users[email]
            return {"users": [{"email": email, "emailVerified": u["verified"], "displayName": u["name"]}]}
        if method == "sendOobCode":
            self.sent.append((data["requestType"], email))
            return {}
        raise AssertionError(method)


@pytest.fixture
def fb(tmp_path, monkeypatch, real_auth):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FITSKIT_FIREBASE_API_KEY", "test-key")
    fake = FakeFirebase()
    monkeypatch.setattr(real_auth, "_post", fake)
    # a build leaves the real key next to auth.py; look in an empty folder instead
    monkeypatch.setattr(real_auth, "__file__", str(tmp_path / "auth.py"))
    return real_auth, fake


def test_sign_up_confirm_sign_in(fb):
    auth, fake = fb
    assert auth.sign_up("Ann", "ann@example.org", "longenough") is None  # must confirm email first
    assert fake.sent == [("VERIFY_EMAIL", "ann@example.org")]
    with pytest.raises(auth.AuthError, match="confirm your email"):
        auth.sign_in("ann@example.org", "longenough")
    fake.users["ann@example.org"]["verified"] = True
    with pytest.raises(auth.AuthError, match="wrong email or password"):
        auth.sign_in("ann@example.org", "wrong-one")
    user = auth.sign_in("ann@example.org", "longenough")
    assert user.name == "Ann" and auth.current_user().email == "ann@example.org"
    text = auth.session_file().read_text()
    assert "longenough" not in text and "tok:" not in text  # never the password or a token
    assert set(json.loads(text)) == {"email", "name", "sub", "signed_in", "expires", "note", "once"}
    assert 29 < (user.expires - time.time()) / 86400 <= 30
    with pytest.raises(auth.AuthError, match="already an account"):
        auth.sign_up("Ann", "ann@example.org", "longenough")
    assert auth.logout() and auth.current_user() is None


def test_unconfirmed_sign_in_when_resend_is_refused(fb, monkeypatch):
    """Firebase limits confirmation emails; the user must still be told to confirm, not 'too many tries'."""
    auth, fake = fb
    auth.sign_up("Ann", "ann@example.org", "longenough")

    def limited(method, data):
        if method == "sendOobCode":
            raise auth.AuthError(auth.MESSAGES["TOO_MANY_ATTEMPTS_TRY_LATER"])
        return fake(method, data)

    monkeypatch.setattr(auth, "_post", limited)
    with pytest.raises(auth.AuthError, match="confirm your email"):
        auth.sign_in("ann@example.org", "longenough")


def test_checks_before_asking_the_service(fb):
    auth, fake = fb
    for args, msg in ((("", "a@b.co", "longenough"), "your name"), (("A", "not-an-email", "longenough"), "email"),
                      (("A", "a@b.co", "short"), "longer password")):
        with pytest.raises(auth.AuthError, match=msg):
            auth.sign_up(*args)
    assert fake.calls == []
    auth.reset_password("ann@example.org")
    assert fake.sent == [("PASSWORD_RESET", "ann@example.org")]


def test_allow_list_session_days_and_no_verification(fb, monkeypatch, tmp_path):
    auth, fake = fb
    monkeypatch.delenv("FITSKIT_FIREBASE_API_KEY")
    (tmp_path / "home").mkdir(parents=True, exist_ok=True)
    (tmp_path / "home" / "auth_config.json").write_text(json.dumps(
        {"firebase_api_key": "k", "allowed_domains": ["school.edu"], "require_verified_email": False,
         "session_days": 0}))
    with pytest.raises(auth.AuthError, match="allowed accounts"):
        auth.sign_up("Ann", "ann@example.org", "longenough")
    user = auth.sign_up("Kid", "kid@school.edu", "longenough")  # no email check: signed in at once
    assert user is not None and auth.current_user().email == "kid@school.edu"
    auth.end_run_session()  # session_days 0: forgotten when the app closes
    assert auth.current_user() is None
    auth.save_session("old@school.edu", "Old", "1", days=-1)
    assert auth.current_user() is None  # expired


def test_not_set_up(fb, monkeypatch):
    auth, _ = fb
    monkeypatch.delenv("FITSKIT_FIREBASE_API_KEY")
    with pytest.raises(auth.AuthError, match="no account service set up"):
        auth.sign_in("a@b.co", "x")


def test_cli_accounts(fb):
    auth, fake = fb
    r = CliRunner().invoke(app, ["sample", "x"])
    assert r.exit_code == 1 and "fitskit login" in r.output and "fitskit signup" in r.output
    assert CliRunner().invoke(app, ["manual", "--path"]).exit_code == 0  # works without an account
    assert CliRunner().invoke(app, ["info", "--help"]).exit_code == 0
    r = CliRunner().invoke(app, ["signup"], input="Ann\nann@example.org\nlongenough\nlongenough\n")
    assert r.exit_code == 0 and "confirmation link" in r.output
    fake.users["ann@example.org"]["verified"] = True
    r = CliRunner().invoke(app, ["login"], input="ann@example.org\nlongenough\n")
    assert r.exit_code == 0 and "Signed in as Ann" in r.output
    r = CliRunner().invoke(app, ["account"])
    assert r.exit_code == 0 and "ann@example.org" in r.output
    r = CliRunner().invoke(app, ["reset-password", "ann@example.org"])
    assert r.exit_code == 0 and ("PASSWORD_RESET", "ann@example.org") in fake.sent
    assert "Signed out" in CliRunner().invoke(app, ["logout"]).output and auth.current_user() is None


def test_window_app_dialog(fb):
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from fitskit.qt.main import make_app
    from fitskit.qt.signin import SignInDialog
    auth, fake = fb
    app_ = make_app()

    def wait(cond):
        t0 = time.time()
        while not cond() and time.time() - t0 < 10:
            QApplication.processEvents()
            time.sleep(0.02)

    d = SignInDialog()
    d.show()
    d.tabs.setCurrentIndex(1)
    assert d.go_button.text() == "Create account"
    d.up_name.setText("Ann")
    d.up_email.setText("ann@example.org")
    d.up_password.setText("longenough")
    d.up_password2.setText("different!")
    d.go_button.click()
    assert "different" in d.status.text()
    d.up_password2.setText("longenough")
    d.go_button.click()
    wait(lambda: d.tabs.currentIndex() == 0 and d._thread is None)
    assert "confirmation link" in d.status.text() and d.in_email.text() == "ann@example.org"
    fake.users["ann@example.org"]["verified"] = True
    d.in_password.setText("longenough")
    d.go_button.click()
    wait(lambda: d.user is not None)
    assert d.result() == 1 and auth.current_user().name == "Ann"
    auth.logout()
    d2 = SignInDialog()
    d2.in_email.setText("ann@example.org")
    d2.in_password.setText("nope-nope")
    d2.go_button.click()
    wait(lambda: "wrong" in d2.status.text().lower())
    assert d2.user is None and "wrong email or password" in d2.status.text().lower()
    d2.reject()
    app_.processEvents()
