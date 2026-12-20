"""Flat colors shared by the desktop window and its controls."""

WINDOW_STYLE = """
QMainWindow, QWidget#ppeContent {
    background: #F1F5F9;
    color: #172B42;
}
QLabel { color: #172B42; }
QLabel#alertStatus {
    background: #E2E8F0;
    color: #334155;
    border-radius: 4px;
    padding: 4px 8px;
}
QLabel#alertStatus[alertLevel="notice"], QLabel#latestAlert[alertLevel="notice"] {
    background: #DBEAFE;
    color: #1E40AF;
}
QLabel#alertStatus[alertLevel="warning"], QLabel#latestAlert[alertLevel="warning"] {
    background: #FEF3C7;
    color: #854D0E;
}
QLabel#alertStatus[alertLevel="critical"], QLabel#latestAlert[alertLevel="critical"] {
    background: #FEE2E2;
    color: #991B1B;
}
QLabel#latestAlert {
    background: #E2E8F0;
    border-radius: 4px;
    padding: 6px 8px;
}
QLabel#fieldHelp { color: #475569; }
QTabWidget::pane { background: #F1F5F9; border: 1px solid #CBD5E1; top: -1px; }
QTabBar::tab {
    background: #E2E8F0;
    color: #334155;
    border: 1px solid #CBD5E1;
    padding: 8px 9px;
    margin-right: 2px;
}
QTabBar::tab:hover:!selected { background: #D8E6F4; }
QTabBar::tab:selected {
    background: #1D4D78;
    color: #FFFFFF;
    border-color: #1D4D78;
}
QTabBar::tab:disabled { color: #64748B; }
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    margin-top: 10px;
    padding: 5px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: #1D4D78;
}
QPushButton {
    background: #FFFFFF;
    color: #18354F;
    border: 1px solid #9CB1C7;
    border-radius: 4px;
    padding: 4px 10px;
    min-height: 22px;
}
QPushButton:hover { background: #E9F3FD; border-color: #44749E; }
QPushButton:pressed { background: #D3E6F7; }
QPushButton:disabled { background: #E2E8F0; border-color: #CBD5E1; color: #64748B; }
QPushButton#saveRecognitionSettings {
    background: #1D4D78;
    color: #FFFFFF;
    border-color: #1D4D78;
}
QPushButton#saveRecognitionSettings:hover { background: #25608F; }
QLineEdit, QPlainTextEdit, QComboBox, QAbstractSpinBox {
    background: #FFFFFF;
    color: #172B42;
    border: 1px solid #B8C7D8;
    border-radius: 4px;
    padding: 3px 5px;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {
    border-color: #3475AC;
}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {
    background: #E2E8F0;
    color: #64748B;
}
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F7FAFC;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    selection-background-color: #205787;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background: #E7EFF7;
    color: #18354F;
    border: 0;
    border-right: 1px solid #CBD5E1;
    border-bottom: 1px solid #CBD5E1;
    padding: 5px;
}
QProgressBar {
    background: #E2E8F0;
    border: 1px solid #B8C7D8;
    border-radius: 4px;
    color: #172B42;
    text-align: center;
}
QProgressBar::chunk { background: #8AB5D7; }
QStatusBar { background: #E7EFF7; color: #18354F; }
"""
