import subprocess
import sys
from pathlib import Path

RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
APP_NAME = 'BookBeacon'
LEGACY_APP_NAME = 'BookOrbit RPC'


def startup_supported() -> bool:
    return sys.platform == 'win32'


def startup_command() -> str:
    executable = Path(sys.executable)
    if getattr(sys, 'frozen', False):
        return subprocess.list2cmdline([str(executable), '--startup'])
    pythonw = executable.with_name('pythonw.exe')
    if pythonw.is_file():
        executable = pythonw
    return subprocess.list2cmdline([str(executable), '-m', 'bookbeacon', '--gui', '--startup'])


def get_startup_status() -> bool:
    if sys.platform != 'win32':
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            try:
                winreg.QueryValueEx(key, APP_NAME)
            except FileNotFoundError:
                winreg.QueryValueEx(key, LEGACY_APP_NAME)
    except FileNotFoundError:
        return False
    return True


def set_startup_status(enabled: bool) -> None:
    if sys.platform != 'win32':
        return
    import winreg

    if enabled:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, startup_command())
            try:
                winreg.DeleteValue(key, LEGACY_APP_NAME)
            except FileNotFoundError:
                pass
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                for name in (APP_NAME, LEGACY_APP_NAME):
                    try:
                        winreg.DeleteValue(key, name)
                    except FileNotFoundError:
                        pass
        except FileNotFoundError:
            pass
