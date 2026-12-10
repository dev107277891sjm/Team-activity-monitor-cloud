$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt

# The capture and service binaries are background processes. Enrollment remains a console app.
python -m PyInstaller --clean --onefile --noconsole --name TeamActivityAgent agent_entry.py
python -m PyInstaller --clean --onefile --noconsole --hidden-import win32timezone --hidden-import win32service --hidden-import win32serviceutil --hidden-import win32event --name TeamActivityService service_entry.py
python -m PyInstaller --clean --onefile --name TeamActivityEnroll enroll_entry.py

Write-Host "Build output is in dist. Test all three executables on a clean Windows 10/11 VM before distribution."
