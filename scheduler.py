#!/usr/bin/env python3
"""
Scheduler universal pentru Audit Automator
Rulează zilnic la 08:30 pe orice sistem (Windows/Linux/Mac)
"""

import os
import sys
import time
import schedule
import subprocess
from datetime import datetime
from pathlib import Path

# Detectează sistemul de operare
import platform
SYSTEM = platform.system()

# Configurare
SCHEDULE_TIME = "08:30"  # Ora de rulare zilnică
SCRIPT_TO_RUN = "run_daily.py"  # Scriptul principal

def get_project_root():
    """Găsește rădăcina proiectului"""
    return Path(__file__).parent

def run_audit():
    """Rulează pipeline-ul de audit"""
    print(f"\n{'='*60}")
    print(f"[{datetime.now()}] Starting daily audit run...")
    print(f"{'='*60}")
    
    project_root = get_project_root()
    script_path = project_root / SCRIPT_TO_RUN
    
    # Determină interpretorul Python corect
    if sys.platform == "win32":
        # Windows: folosește python din venv
        venv_python = project_root / "venv" / "Scripts" / "python.exe"
        if venv_python.exists():
            python_cmd = str(venv_python)
        else:
            python_cmd = sys.executable
    else:
        # Linux/Mac: folosește python din venv
        venv_python = project_root / "venv" / "bin" / "python"
        if venv_python.exists():
            python_cmd = str(venv_python)
        else:
            python_cmd = sys.executable
    
    # Creează folderul de logs dacă nu există
    logs_dir = project_root / "logs"
    logs_dir.mkdir(exist_ok=True)
    
    # Numele fișierului de log cu dată
    log_file = logs_dir / f"audit_{datetime.now().strftime('%Y%m%d')}.log"
    
    try:
        # Rulează scriptul
        with open(log_file, 'a', encoding='utf-8') as log:
            log.write(f"\n{'='*60}\n")
            log.write(f"[{datetime.now()}] Starting audit run\n")
            log.write(f"{'='*60}\n")
            
            result = subprocess.run(
                [python_cmd, str(script_path)],
                cwd=str(project_root),
                capture_output=True,
                text=True,
                encoding='utf-8'
            )
            
            log.write(result.stdout)
            if result.stderr:
                log.write(f"\nERRORS:\n{result.stderr}")
            
            log.write(f"\n[{datetime.now()}] Audit run completed with code {result.returncode}\n")
        
        print(f"[{datetime.now()}] Audit completed. Check {log_file}")
        
    except Exception as e:
        print(f"[{datetime.now()}] ERROR: {e}")
        with open(log_file, 'a', encoding='utf-8') as log:
            log.write(f"\n[{datetime.now()}] ERROR: {e}\n")

def check_next_run():
    """Afișează următoarea rulare programată"""
    jobs = schedule.get_jobs()
    if jobs:
        next_run = jobs[0].next_run
        print(f"⏰ Next run scheduled at: {next_run}")

def main():
    """Main scheduler loop"""
    print(f"""
╔══════════════════════════════════════════════════════════╗
║         AUDIT AUTOMATOR - UNIVERSAL SCHEDULER           ║
╠══════════════════════════════════════════════════════════╣
║ System: {SYSTEM:<49}║
║ Schedule: Daily at {SCHEDULE_TIME:<38}║
║ Script: {SCRIPT_TO_RUN:<49}║
║ Project: {str(get_project_root()):<48}║
╚══════════════════════════════════════════════════════════╝
    """)
    
    # Programează rularea zilnică
    schedule.every().day.at(SCHEDULE_TIME).do(run_audit)
    
    print(f"✅ Scheduler started successfully!")
    check_next_run()
    print(f"\n💡 Keep this window open for daily runs at {SCHEDULE_TIME}")
    print("Press Ctrl+C to stop\n")
    
    # Optional: rulează imediat la prima pornire (pentru test)
    if "--run-now" in sys.argv:
        print("Running immediately (--run-now flag detected)...")
        run_audit()
    
    # Loop infinit care verifică și execută task-urile
    try:
        while True:
            schedule.run_pending()
            time.sleep(60)  # Verifică la fiecare minut
            
            # Afișează un heartbeat la fiecare oră
            if datetime.now().minute == 0:
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] Scheduler running... ", end="")
                check_next_run()
                
    except KeyboardInterrupt:
        print("\n\n⛔ Scheduler stopped by user")
        sys.exit(0)

if __name__ == "__main__":
    main()