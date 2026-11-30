"""Guarded privilege escalation helpers for npm operations.

npm lifecycle scripts run with whatever privileges npm itself has.  Silently
re-running an npm command under sudo therefore executes third-party scripts as
root and leaves root-owned files behind.  These helpers make that escalation an
explicit, blocking user choice instead of an automatic fallback.
"""

import threading

__all__ = [
    "npm_permission_hint",
    "confirm_npm_system_escalation",
    "log_npm_manual_command",
]


def npm_permission_hint() -> str:
    """User-facing guidance for npm EACCES failures."""
    return (
        "npm cannot write to its global prefix. Check Settings ▸ General ▸ "
        "'Use npm user mode' and the npm prefix (~/.npm-global). "
        "NeoArch did not retry with sudo."
    )


def _log(app, message: str) -> None:
    """Write to either the main window's log() or log_signal."""
    try:
        log = getattr(app, "log", None)
        if callable(log):
            log(message)
            return
        emit = getattr(getattr(app, "log_signal", None), "emit", None)
        if callable(emit):
            emit(message)
    except Exception:
        pass


def confirm_npm_system_escalation(app, operation: str, packages) -> bool:
    """Ask before running npm with sudo for system-prefix packages.

    Safe to call from a worker thread: the dialog is created on the GUI thread
    via ``app.ui_call`` and this function waits for the answer.  When the app
    has no ``ui_call`` signal, or the dialog cannot be shown, escalation is
    denied so npm is never silently run as root.

    Args:
        app: Main window-like object exposing ``ui_call`` and logging.
        operation: Operation name for the prompt ("update" or "uninstall").
        packages: Iterable of package names requiring sudo.

    Returns:
        True only when the user explicitly accepts the escalation.
    """
    names = ", ".join(str(p) for p in packages) or "selected package(s)"
    title = "Confirm npm system privileges"
    message = (
        f"NeoArch needs administrator privileges to {operation} these "
        f"system-prefix npm packages:\n\n{names}\n\n"
        "npm lifecycle scripts will run as root and may create root-owned "
        "files. Continue only if you trust these packages.\n\n"
        "Choose No to skip them and run the command manually."
    )

    ui_call = getattr(app, "ui_call", None)
    if ui_call is None:
        _log(app, "Skipping sudo npm: no UI confirmation is available.")
        return False

    answer = {"accepted": False}
    done = threading.Event()

    def prompt():
        try:
            from neoarch.frontend.components.dark_dialogs import dark_confirm
            answer["accepted"] = bool(
                dark_confirm(app, title, message, danger=True))
        except Exception as exc:
            _log(app, f"Could not show npm privilege prompt: {exc}")
        finally:
            done.set()

    # Tests and direct GUI callers already run on the main thread.
    if threading.main_thread() is threading.current_thread():
        prompt()
        return answer["accepted"]

    emit = getattr(ui_call, "emit", None)
    if not callable(emit):
        _log(app, "Skipping sudo npm: no UI confirmation is available.")
        return False

    try:
        emit(prompt)
    except Exception as exc:
        _log(app, f"Skipping sudo npm: could not request confirmation: {exc}")
        return False

    if not done.wait(timeout=120):
        _log(app, "Skipping sudo npm: confirmation timed out.")
        return False
    return answer["accepted"]


def log_npm_manual_command(app, operation: str, packages) -> None:
    """Explain how to perform a skipped system-prefix npm operation manually."""
    names = " ".join(str(p) for p in packages)
    _log(app, (
        f"Skipped sudo npm {operation} for system-prefix package(s): "
        f"{names}. If you trust them, run manually: "
        f"sudo npm {operation} -g {names}"
    ))
