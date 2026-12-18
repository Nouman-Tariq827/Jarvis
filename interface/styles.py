from __future__ import annotations

DARK_QSS = """
QWidget {
    background-color: #0b1220;
    color: #d7e6f5;
    font-family: "Segoe UI";
    font-size: 10pt;
}
QMainWindow {
    background-color: #0b1220;
}
#Title {
    color: #7df9ff;
    font-size: 24pt;
    font-weight: 700;
    letter-spacing: 4px;
}
#Subtitle {
    color: #7ea3c4;
    font-size: 9pt;
    letter-spacing: 2px;
}
#StatusOnline {
    color: #35f2a6;
    font-weight: 600;
    padding: 4px 10px;
    border: 1px solid #1f6a54;
    border-radius: 10px;
    background-color: #0f2a24;
}
#StatusOffline {
    color: #ff8f8f;
    font-weight: 600;
    padding: 4px 10px;
    border: 1px solid #6a2a2a;
    border-radius: 10px;
    background-color: #2a1215;
}
QFrame#Panel {
    background-color: #111b2e;
    border: 1px solid #1f3657;
    border-radius: 10px;
}
QTextEdit, QLineEdit {
    background-color: #0a1322;
    border: 1px solid #2a466d;
    border-radius: 8px;
    padding: 8px;
    selection-background-color: #1f5f99;
}
QTextEdit:focus, QLineEdit:focus {
    border: 1px solid #4dd8ff;
}
QPushButton {
    background-color: #152942;
    border: 1px solid #2f5e8e;
    border-radius: 8px;
    padding: 8px 14px;
    color: #e8f4ff;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1b3658;
    border: 1px solid #57d7ff;
}
QPushButton:pressed {
    background-color: #0f2036;
}
QPushButton:disabled {
    color: #6f86a0;
    background-color: #121b2a;
    border: 1px solid #26364c;
}
QPushButton#MicActive {
    background-color: #4a1520;
    border: 1px solid #ff6b7a;
    color: #ffd9dd;
}
QLabel#SectionLabel {
    color: #8ec7ff;
    font-weight: 600;
}
QLabel#ErrorLabel {
    color: #ffb0b0;
    background-color: #2a1215;
    border: 1px solid #6a2a2a;
    border-radius: 6px;
    padding: 6px;
}
QLabel#InfoLabel {
    color: #9cc8ea;
}
QScrollBar:vertical {
    background: #0b1220;
    width: 10px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #2e567f;
    border-radius: 5px;
    min-height: 20px;
}
"""
