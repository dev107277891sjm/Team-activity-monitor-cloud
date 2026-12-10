$ErrorActionPreference = "Stop"
python -m pip install -r requirements.txt
python -m PyInstaller --clean --onefile --name TeamActivityAgent agent_entry.py
python -m PyInstaller --clean --onefile --name TeamActivityService service_entry.py
Write-Host "Build output is in client/dist. Test on a clean Windows 10/11 VM before distribution."
