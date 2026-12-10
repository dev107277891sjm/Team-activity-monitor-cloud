$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt

# Background capture and service executables have no console window.
python -m PyInstaller --clean --onefile --noconsole --hidden-import win32crypt --collect-all PySide6 --name TeamActivityAgent agent_entry.py
python -m PyInstaller --clean --onefile --noconsole --hidden-import win32crypt --hidden-import win32timezone --hidden-import win32service --hidden-import win32serviceutil --hidden-import win32event --name TeamActivityService service_entry.py

# Enrollment is interactive and must retain its console for secure getpass input.
python -m PyInstaller --clean --onefile --name TeamActivityEnroll enroll_entry.py

Write-Host "Build output is in dist. Test all three executables on a clean Windows 10/11 VM before distribution."
