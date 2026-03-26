import os
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter, QColor, QPen, QIcon
from PySide6.QtCore import Qt

def generate_icon(path):
    size = 256
    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    scale = size / 32.0
    orange = QColor("#FF6B00")
    pen = QPen(orange, 2.0 * scale)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    # Outer ring
    p.drawEllipse(int(3 * scale), int(3 * scale), int(26 * scale), int(26 * scale))

    # Crosshair
    cx = size // 2
    s4  = int(4  * scale)
    s12 = int(12 * scale)
    s20 = int(20 * scale)
    s28 = int(28 * scale)

    p.drawLine(cx, s4,  cx, s12)
    p.drawLine(cx, s20, cx, s28)
    p.drawLine(s4,  cx, s12, cx)
    p.drawLine(s20, cx, s28, cx)

    p.end()
    px.save(path, "PNG")
    print(f"Generated icon: {path}")

def generate_desktop_file(project_dir, icon_path):
    # Detect the current python executable (should be the venv one)
    python_exec = sys.executable
    main_script = os.path.join(project_dir, "main.py")
    
    desktop_content = f"""[Desktop Entry]
Name=ED Surface Navigator
Comment=Surface navigation overlay for Elite Dangerous
Exec={python_exec} {main_script}
Icon={icon_path}
Terminal=false
Type=Application
Categories=Utility;
StartupWMClass=ed-nav
"""
    
    apps_dir = os.path.expanduser("~/.local/share/applications")
    os.makedirs(apps_dir, exist_ok=True)
    
    desktop_path = os.path.join(apps_dir, "ed-nav.desktop")
    with open(desktop_path, "w") as f:
        f.write(desktop_content)
    
    # Make it executable
    os.chmod(desktop_path, 0o755)
    print(f"Generated launcher: {desktop_path}")
    print("\nYou can now find 'ED Surface Navigator' in your application menu!")

if __name__ == "__main__":
    # We need a QApplication to use QPixmap/QPainter
    app = QApplication(sys.argv)
    
    project_dir = os.path.abspath(os.path.dirname(__file__))
    icon_path = os.path.join(project_dir, "icon.png")
    
    generate_icon(icon_path)
    generate_desktop_file(project_dir, icon_path)
