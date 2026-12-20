APP_STYLE = """
QWidget { background: #f4f7fb; color: #172033; font-size: 13px; }
QMainWindow, QDialog { background: #f4f7fb; }
QGroupBox { background: #ffffff; border: 1px solid #d9e1ec; border-radius: 10px; margin-top: 14px; padding: 14px 12px 12px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; color: #2457a6; }
QPushButton { background: #2457a6; color: white; border: none; border-radius: 7px; padding: 8px 14px; font-weight: 600; }
QPushButton:hover { background: #316bc2; }
QPushButton:pressed { background: #1b4282; }
QPushButton:disabled { background: #b8c4d4; color: #f7f9fc; }
QPushButton[variant="secondary"] { background: #e8eef7; color: #2457a6; border: 1px solid #c9d7e8; }
QPushButton[variant="danger"] { background: #b42318; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit { background: white; border: 1px solid #c8d3e1; border-radius: 6px; padding: 6px 8px; min-height: 20px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus { border: 1px solid #2457a6; }
QTableWidget { background: white; border: 1px solid #d9e1ec; border-radius: 8px; gridline-color: #e7edf5; selection-background-color: #dce9fb; selection-color: #172033; }
QHeaderView::section { background: #eaf0f8; color: #334155; border: none; border-bottom: 1px solid #d9e1ec; padding: 8px; font-weight: 600; }
QTabWidget::pane { border: 1px solid #d9e1ec; border-radius: 10px; background: #f4f7fb; top: -1px; }
QTabBar::tab { background: #e7edf5; color: #526174; padding: 10px 18px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 3px; font-weight: 600; }
QTabBar::tab:selected { background: white; color: #2457a6; border: 1px solid #d9e1ec; border-bottom: 2px solid white; }
QProgressBar { background: #e4eaf2; border: none; border-radius: 6px; height: 10px; text-align: center; color: #2457a6; font-size: 11px; }
QProgressBar::chunk { background: #2f7ed8; border-radius: 6px; }
QStatusBar { background: #ffffff; border-top: 1px solid #d9e1ec; }
QTextEdit { background: white; border: 1px solid #d9e1ec; border-radius: 8px; padding: 8px; }
QCheckBox { spacing: 7px; }
QCheckBox::indicator { width: 17px; height: 17px; border-radius: 4px; border: 1px solid #aebccd; background: white; }
QCheckBox::indicator:checked { background: #2457a6; border-color: #2457a6; }
"""
