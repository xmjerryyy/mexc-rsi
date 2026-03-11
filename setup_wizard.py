
import sys
import os
import shutil
import subprocess
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QPushButton, 
                             QFileDialog, QLabel, QMessageBox, QLineEdit, QHBoxLayout)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt

class Installer(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()
        self.setFixedSize(500, 250)

    def initUI(self):
        self.setWindowTitle('MEXC Quantum Terminal Installer')
        try:
            self.setWindowIcon(QIcon(self.resource_path("app_icon.ico")))
        except:
            pass
        
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        self.label = QLabel("Welcome to MEXC Quantum Terminal Setup")
        self.label.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.label)
        
        layout.addWidget(QLabel("Please select the installation directory:"))
        
        path_layout = QHBoxLayout()
        self.path_input = QLineEdit()
        default_path = os.path.join(os.environ['USERPROFILE'], 'Documents', 'MEXC_Quantum_Terminal')
        self.path_input.setText(default_path)
        path_layout.addWidget(self.path_input)
        
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self.browse_folder)
        path_layout.addWidget(browse_btn)
        layout.addLayout(path_layout)
        
        self.install_btn = QPushButton('Install Now')
        self.install_btn.setStyleSheet("""
            QPushButton {
                background-color: #0078D7;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)
        self.install_btn.clicked.connect(self.install)
        layout.addWidget(self.install_btn)
        
        self.setLayout(layout)

    def resource_path(self, relative_path):
        try:
            base_path = sys._MEIPASS
        except Exception:
            base_path = os.path.abspath(".")
        return os.path.join(base_path, relative_path)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Installation Directory")
        if folder:
            self.path_input.setText(os.path.join(folder, 'MEXC_Quantum_Terminal'))

    def create_shortcut_powershell(self, target, shortcut_path, icon_path):
        """Create shortcut using PowerShell to avoid win32com dependencies"""
        ps_script = f"""
        $WshShell = New-Object -comObject WScript.Shell
        $Shortcut = $WshShell.CreateShortcut("{shortcut_path}")
        $Shortcut.TargetPath = "{target}"
        $Shortcut.WorkingDirectory = "{os.path.dirname(target)}"
        $Shortcut.IconLocation = "{icon_path}"
        $Shortcut.Save()
        """
        # Run PowerShell command
        subprocess.run(["powershell", "-Command", ps_script], check=True, creationflags=subprocess.CREATE_NO_WINDOW)

    def install(self):
        target_dir = self.path_input.text()
        if not target_dir:
            QMessageBox.warning(self, "Error", "Please select a valid installation directory.")
            return

        try:
            if not os.path.exists(target_dir):
                os.makedirs(target_dir)

            exe_name = "MEXC_Quantum_Terminal.exe"
            ico_name = "favicon.ico"
            
            src_exe = self.resource_path(exe_name)
            src_ico = self.resource_path(ico_name)
            
            dst_exe = os.path.join(target_dir, exe_name)
            dst_ico = os.path.join(target_dir, ico_name)
            
            shutil.copy2(src_exe, dst_exe)
            if os.path.exists(src_ico):
                shutil.copy2(src_ico, dst_ico)
            
            # Create Shortcut via PowerShell
            desktop = os.path.join(os.environ['USERPROFILE'], 'Desktop')
            lnk_path = os.path.join(desktop, "MEXC Quantum Terminal.lnk")
            icon_target = dst_ico if os.path.exists(dst_ico) else dst_exe
            
            self.create_shortcut_powershell(dst_exe, lnk_path, icon_target)
            
            QMessageBox.information(self, "Success", f"Installation Complete!\n\nLocation: {target_dir}\nShortcut created on Desktop.")
            self.close()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Installation failed: {str(e)}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = Installer()
    ex.show()
    sys.exit(app.exec())
