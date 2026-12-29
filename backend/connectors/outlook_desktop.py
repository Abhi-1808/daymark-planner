"""Read-only bridge to a running Classic Outlook profile."""

import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class DesktopOutlookError(RuntimeError):
    pass


def classic_outlook_installed():
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Outlook.Application\CLSID"):
            return True
    except OSError:
        return False


def desktop_request(action, *, account="", runner=subprocess.run, **arguments):
    if sys.platform != "win32" or not classic_outlook_installed():
        raise DesktopOutlookError("Classic Outlook for Windows is required. New Outlook does not support the local connector.")
    if not find_spec("win32com"):
        raise DesktopOutlookError("Install Daymark's desktop requirements to enable Classic Outlook.")
    try:
        result = runner([sys.executable, "-m", "backend.connectors.outlook_desktop_worker"],
                        cwd=ROOT, input=json.dumps({"action": action, "account": account, **arguments}),
                        capture_output=True, text=True, encoding="utf-8", timeout=45,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (subprocess.TimeoutExpired, OSError):
        raise DesktopOutlookError("Classic Outlook did not respond. Open it and check for a permission prompt.") from None
    try:
        data = json.loads(result.stdout)
        if not isinstance(data, dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise DesktopOutlookError("Classic Outlook returned an incomplete response.") from None
    if result.returncode or "error" in data:
        message = data.get("error")
        allowed = ("Classic Outlook", "Open Classic Outlook", "Choose a Bennett", "Install Daymark", "The Outlook",
                   "Outlook returned", "Choose a bounded", "Unsupported Outlook")
        raise DesktopOutlookError(message if isinstance(message, str) and message.startswith(allowed)
                                  else "Classic Outlook could not refresh. Open it and check for a permission prompt.")
    return data
