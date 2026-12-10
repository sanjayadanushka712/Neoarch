"""
NeoArch - Entry point

A modern Arch Linux package management frontend.
"""

import os
import sys

_USER_TAG = os.getuid() if hasattr(os, "getuid") else os.environ.get(
    "USERNAME", "user")
_INSTANCE_SERVER_NAME = f"neoarch-instance-{_USER_TAG}"


def _notify_running_instance(timeout_ms=500):
    """Ask an already running NeoArch to raise its window.

    Returns ``True`` when another instance answered.  The single-instance
    guard keeps repeated launches from stacking up hidden Python processes.
    """
    from PyQt6.QtNetwork import QLocalSocket

    socket = QLocalSocket()
    socket.connectToServer(_INSTANCE_SERVER_NAME)
    if not socket.waitForConnected(timeout_ms):
        return False
    socket.write(b"show")
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return True


def _start_instance_server():
    """Listen for single-instance activation requests.

    Returns ``None`` when another instance already owns the socket.
    """
    from PyQt6.QtNetwork import QLocalServer

    server = QLocalServer()
    if server.listen(_INSTANCE_SERVER_NAME):
        return server
    # Somebody may have won a simultaneous startup race.
    if _notify_running_instance():
        return None
    # No live owner: clean up a stale socket left by a previous crash.
    QLocalServer.removeServer(_INSTANCE_SERVER_NAME)
    if server.listen(_INSTANCE_SERVER_NAME):
        return server
    return None


def _activate_window(window):
    """Restore and focus *window* from a second launch request."""
    try:
        window.showNormal()
    except Exception:
        try:
            window.show()
        except Exception:
            pass
    for method in ("raise_", "activateWindow"):
        try:
            getattr(window, method)()
        except Exception:
            pass


def _bind_instance_server(server, window):
    """Activate *window* whenever another NeoArch process starts."""
    def _handle_connection():
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            if connection is not None:
                try:
                    connection.readAll()
                except Exception:
                    pass
                connection.deleteLater()
        _activate_window(window)

    server.newConnection.connect(_handle_connection)
    if server.hasPendingConnections():
        _handle_connection()


def _parse_args(argv):
    """Return (start_minimized, error) for the supported CLI options."""
    minimized = False
    for arg in argv:
        if arg in ("--help", "-h"):
            print("NeoArch - Elevate Your Arch Experience")
            print("Usage: python -m neoarch [--minimized]")
            print("A graphical package manager for Arch Linux with AUR support.")
            print("  --minimized  Start hidden in the system tray.")
            return None, None
        if arg in ("--minimized", "--tray"):
            minimized = True
            continue
        return None, f"Unknown option: {arg}"
    return minimized, None


def main():
    minimized, error = _parse_args(sys.argv[1:])
    if error:
        print(error)
        print("Use --help for usage information.")
        sys.exit(1)
    if minimized is None:
        sys.exit(0)

    if os.geteuid() == 0:
        print("Do not run this application as root.")
        sys.exit(1)

    from PyQt6.QtWidgets import QApplication

    from neoarch.frontend.main_window import ArchPkgManagerUniGetUI
    from neoarch.resources.paths import APP_NAME

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)

    # Only one GUI instance may own the tray icon and settings.  A second
    # launch asks the running instance to show itself and exits immediately.
    instance_server = _start_instance_server()
    if instance_server is None:
        # Another instance may own the socket; ask it to show itself.  If the
        # socket is simply unavailable, keep going without the guard rather
        # than refusing to start.
        if _notify_running_instance():
            sys.exit(0)

    window = ArchPkgManagerUniGetUI()
    if instance_server is not None:
        # Keep a reference so the local server lives for the whole session.
        setattr(window, "_instance_server", instance_server)
        _bind_instance_server(instance_server, window)
    start_hidden = minimized or bool(
        window.settings.get('start_minimized', False))
    if start_hidden and window.tray_icon is not None:
        window.show_tray_notice()
        app.processEvents()
    else:
        window.show()

        # Make sure the very first mapped frame is complete (content + border
        # painted together) before the window manager fades the window in.
        app.processEvents()
        window.repaint()

    window.check_authentication_tools()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
