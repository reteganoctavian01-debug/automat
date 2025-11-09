#!/usr/bin/env python3
"""
Instalează scheduler-ul să pornească automat la boot
Funcționează pe Windows, Linux și macOS
"""

import os
import sys
import platform
from pathlib import Path

SYSTEM = platform.system()

def install_windows():
    """Creează un shortcut în Startup folder pentru Windows"""
    import winreg
    from win32com.client import Dispatch
    
    # Găsește Startup folder
    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
    )
    startup_folder = winreg.QueryValueEx(key, "Startup")[0]
    
    # Creează shortcut
    shell = Dispatch('WScript.Shell')
    shortcut_path = Path(startup_folder) / "AuditAutomator.lnk"
    shortcut = shell.CreateShortCut(str(shortcut_path))
    
    # Setează target și working directory
    project_root = Path(__file__).parent
    venv_python = project_root / "venv" / "Scripts" / "pythonw.exe"  # pythonw = fără consolă
    
    shortcut.Targetpath = str(venv_python)
    shortcut.Arguments = str(project_root / "scheduler.py")
    shortcut.WorkingDirectory = str(project_root)
    shortcut.IconLocation = "shell32.dll,13"
    shortcut.Description = "Audit Automator Daily Scheduler"
    shortcut.save()
    
    print(f"✅ Windows: Created startup shortcut at {shortcut_path}")
    print("   The scheduler will start automatically at next boot.")

def install_linux():
    """Creează un systemd service pentru Linux"""
    project_root = Path(__file__).parent
    venv_python = project_root / "venv" / "bin" / "python"
    
    service_content = f"""[Unit]
Description=Audit Automator Scheduler
After=network.target

[Service]
Type=simple
User={os.getenv('USER')}
WorkingDirectory={project_root}
ExecStart={venv_python} {project_root}/scheduler.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
"""
    
    service_path = Path.home() / ".config" / "systemd" / "user" / "audit-automator.service"
    service_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(service_path, 'w') as f:
        f.write(service_content)
    
    # Enable service
    os.system("systemctl --user daemon-reload")
    os.system("systemctl --user enable audit-automator.service")
    os.system("systemctl --user start audit-automator.service")
    
    print(f"✅ Linux: Created systemd service at {service_path}")
    print("   Use 'systemctl --user status audit-automator' to check status")

def install_macos():
    """Creează un LaunchAgent pentru macOS"""
    project_root = Path(__file__).parent
    venv_python = project_root / "venv" / "bin" / "python"
    
    plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.audit.automator</string>
    <key>ProgramArguments</key>
    <array>
        <string>{venv_python}</string>
        <string>{project_root}/scheduler.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{project_root}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
</dict>
</plist>"""
    
    plist_path = Path.home() / "Library" / "LaunchAgents" / "com.audit.automator.plist"
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(plist_path, 'w') as f:
        f.write(plist_content)
    
    # Load the agent
    os.system(f"launchctl load {plist_path}")
    
    print(f"✅ macOS: Created LaunchAgent at {plist_path}")
    print("   The scheduler will start automatically at login")

def main():
    print(f"\n🚀 Installing Audit Automator auto-start for {SYSTEM}...\n")
    
    if SYSTEM == "Windows":
        try:
            install_windows()
        except ImportError:
            print("⚠️  Please install pywin32: pip install pywin32")
    elif SYSTEM == "Linux":
        install_linux()
    elif SYSTEM == "Darwin":  # macOS
        install_macos()
    else:
        print(f"❌ Unsupported system: {SYSTEM}")
        sys.exit(1)
    
    print("\n✅ Installation complete!")
    print("📌 You can also run the scheduler manually: python scheduler.py")

if __name__ == "__main__":
    main()