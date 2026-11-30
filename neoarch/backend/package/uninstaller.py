"""Package uninstallation orchestrator.

Handles removal of packages from pacman, AUR, Flatpak, and npm sources
using appropriate commands for each.
"""

import os
import shutil
import subprocess
from threading import Thread
from PyQt6.QtCore import QTimer

from neoarch.backend.workers import CommandWorker
from neoarch.backend import sys_utils
from neoarch.backend.package.npm_privilege import (
    confirm_npm_system_escalation, log_npm_manual_command)

__all__ = ["uninstall_packages"]


def uninstall_packages(app, packages_by_source: dict):
    """Uninstall packages from multiple sources.

    Args:
        app: Main window instance (provides signals and UI state).
        packages_by_source: Dict mapping source names to package name lists.
    """
    def uninstall():
        app._last_operation = "uninstall"
        app.log("Uninstallation thread started")
        total = sum(len(pkgs) for pkgs in packages_by_source.values())
        done = 0
        skipped_npm = []

        def emit_progress(msg, inc=None):
            nonlocal done
            if inc:
                done += inc
            pct = int((done / total) * 100) if total > 0 else -1
            try:
                app.progress_update.emit(msg, pct)
            except Exception:
                pass

        try:
            for source, pkgs in packages_by_source.items():
                if not pkgs:
                    continue
                emit_progress(f"Uninstalling from {source}...", 0)
                cnt = len(pkgs)
                if source in ('pacman', 'AUR'):
                    cmd = ["pacman", "-R", "--noconfirm"] + pkgs
                    app.log(f"Running: {' '.join(cmd)}")
                    worker = CommandWorker(cmd, sudo=True)
                    worker.output.connect(app.log)
                    worker.error.connect(app.log)
                    worker.run()
                    emit_progress(f"Completed {source} uninstall", cnt)
                elif source == 'Flatpak':
                    cmd = ["flatpak", "uninstall", "-y", "--noninteractive"] + pkgs
                    app.log(f"Running: {' '.join(cmd)}")
                    worker = CommandWorker(cmd, sudo=False)
                    worker.output.connect(app.log)
                    worker.error.connect(app.log)
                    worker.run()
                    emit_progress(f"Completed {source} uninstall", cnt)
                elif source == 'npm':
                    def _build_user_env():
                        if not sys_utils.npm_user_mode_enabled():
                            return None
                        e = os.environ.copy()
                        try:
                            npm_prefix = os.path.join(os.path.expanduser('~'), '.npm-global')
                            os.makedirs(npm_prefix, exist_ok=True)
                            e['npm_config_prefix'] = npm_prefix
                            e['NPM_CONFIG_PREFIX'] = npm_prefix
                            e['PATH'] = os.path.join(npm_prefix, 'bin') + os.pathsep + e.get('PATH', '')
                        except Exception:
                            pass
                        return e

                    def _list_installed(env=None):
                        try:
                            r = subprocess.run([shutil.which("npm") or "npm", "ls", "-g", "--depth=0", "--json"], capture_output=True, text=True, env=env, timeout=30, check=False)
                            if r.returncode == 0 and r.stdout and r.stdout.strip():
                                import json
                                data = json.loads(r.stdout)
                                deps = (data.get('dependencies') or {}) if isinstance(data, dict) else {}
                                return set(deps.keys())
                        except Exception:
                            pass
                        return set()

                    def _npm_root_writable(env=None):
                        try:
                            r = subprocess.run([shutil.which("npm") or "npm", "root", "-g"], capture_output=True, text=True, env=env, timeout=10, check=False)
                            root = (r.stdout or '').strip()
                            return bool(root) and os.access(root, os.W_OK)
                        except Exception:
                            return False

                    user_env = _build_user_env()
                    # With user mode off there is no user prefix to query; all
                    # targets belong to the system prefix branch below.
                    user_pkgs = _list_installed(env=user_env) if user_env else set()
                    targets = [p for p in pkgs if p in user_pkgs]
                    if targets:
                        cmd = ["npm", "uninstall", "-g"] + targets
                        app.log(f"Running: {' '.join(cmd)} (user)")
                        worker = CommandWorker(cmd, sudo=False, env=user_env)
                        worker.output.connect(app.log)
                        worker.error.connect(app.log)
                        worker.run()

                    sys_env = os.environ.copy()
                    sys_pkgs = _list_installed(env=sys_env)
                    targets_sys = [p for p in pkgs if p in sys_pkgs and p not in targets]
                    if targets_sys:
                        sudo_needed = not _npm_root_writable(env=sys_env)
                        if sudo_needed and not confirm_npm_system_escalation(
                                app, "uninstall", targets_sys):
                            skipped_npm.extend(f"{p} (npm)" for p in targets_sys)
                            log_npm_manual_command(app, "uninstall", targets_sys)
                        else:
                            cmd = ["npm", "uninstall", "-g"] + targets_sys
                            app.log(f"Running: {' '.join(cmd)} ({'sudo' if sudo_needed else 'no-sudo'})")
                            worker = CommandWorker(cmd, sudo=sudo_needed, env=sys_env)
                            worker.output.connect(app.log)
                            worker.error.connect(app.log)
                            worker.run()
                    emit_progress(f"Completed {source} uninstall", cnt)
            try:
                app.progress_update.emit("Uninstall complete!", 100)
            except Exception:
                pass
            removed = [
                f"{pkg} ({src})"
                for src, pkgs in packages_by_source.items()
                for pkg in pkgs
                if f"{pkg} ({src})" not in skipped_npm
            ]
            summary = "Removed: " + (", ".join(removed) or "nothing")
            if skipped_npm:
                summary += (
                    ". Skipped (needs sudo): " + ", ".join(skipped_npm)
                    + ". See console for the manual command."
                )
            app.show_message.emit("Uninstallation Complete", summary)
            try:
                app.installation_progress.emit("success", False)
            except Exception:
                pass
            QTimer.singleShot(0, app.load_installed_packages)
        except Exception as e:
            app.log(f"Error in uninstallation thread: {str(e)}")
    Thread(target=uninstall, daemon=True).start()
