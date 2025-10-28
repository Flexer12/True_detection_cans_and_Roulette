from PyQt6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
import os


class RouletteItem(QWidget):
    def __init__(self, content, is_image=False, parent=None):
        super().__init__(parent)
        self.content = content
        self.is_image = is_image
        self.is_eliminated = False
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        self.setLayout(layout)

        if self.is_image and os.path.exists(self.content):
            pixmap = QPixmap(self.content)
            if not pixmap.isNull():
                pixmap = pixmap.scaled(80, 80, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
                self.label = QLabel()
                self.label.setPixmap(pixmap)
                self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                layout.addWidget(self.label)
        else:
            self.label = QLabel(str(self.content))
            self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.label.setWordWrap(True)
            self.update_style()
            layout.addWidget(self.label)

        self.setFixedSize(100, 100)

    def update_style(self):
        if self.is_eliminated:
            self.label.setStyleSheet("""
                QLabel {
                    background-color: #e74c3c;
                    border: 2px solid #c0392b;
                    border-radius: 10px;
                    padding: 10px;
                    font-size: 12px;
                    min-height: 60px;
                    min-width: 80px;
                    color: white;
                    text-decoration: line-through;
                }
            """)
        else:
            self.label.setStyleSheet("""
                QLabel {
                    background-color: #f0f0f0;
                    border: 2px solid #ccc;
                    border-radius: 10px;
                    padding: 10px;
                    font-size: 12px;
                    min-height: 60px;
                    min-width: 80px;
                }
            """)

    def set_eliminated(self, eliminated):
        self.is_eliminated = eliminated
        self.update_style()
        self.setVisible(not eliminated)


class RouletteWheel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.current_position = 0
        self.is_spinning = False
        self.spin_timer = QTimer()
        self.spin_timer.timeout.connect(self.rotate_step)
        self.spin_duration = 0
        self.spin_speed = 50

        self.init_ui()

    def init_ui(self):
        self.main_layout = QHBoxLayout()
        self.main_layout.setSpacing(5)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.setLayout(self.main_layout)

        self.items_container = QWidget()
        self.items_layout = QHBoxLayout()
        self.items_layout.setSpacing(5)
        self.items_layout.setContentsMargins(0, 0, 0, 0)
        self.items_container.setLayout(self.items_layout)

        self.main_layout.addWidget(self.items_container)

        self.setFixedHeight(120)

    def add_item(self, content, is_image=False):
        item = RouletteItem(content, is_image)
        self.items.append(item)
        self.items_layout.addWidget(item)

    def clear_items(self):
        for i in reversed(range(self.items_layout.count())):
            widget = self.items_layout.itemAt(i).widget()
            if widget is not None:
                widget.setParent(None)
        self.items = []
        self.current_position = 0

    def get_active_items(self):
        return [item for item in self.items if not item.is_eliminated]

    def eliminate_item(self, item):
        item.set_eliminated(True)

    def reset_elimination(self):
        for item in self.items:
            item.set_eliminated(False)

    def start_spin(self, duration=3000):
        active_items = self.get_active_items()
        if len(active_items) <= 1:
            return False, "Недостаточно активных участников для вращения!"

        if self.is_spinning:
            return False, "Рулетка уже крутится!"

        self.is_spinning = True
        self.spin_duration = duration
        self.spin_timer.start(self.spin_speed)
        return True, ""

    def rotate_step(self):
        if self.spin_duration <= 0:
            self.stop_spin()
            return

        # Получаем только активные элементы для отображения
        active_items = [item for item in self.items if not item.is_eliminated]

        if len(active_items) > 0:
            # Находим первый активный элемент и перемещаем его в конец
            for i in range(self.items_layout.count()):
                widget = self.items_layout.itemAt(i).widget()
                if widget in active_items:
                    self.items_layout.removeWidget(widget)
                    self.items_layout.addWidget(widget)
                    break

        self.spin_duration -= self.spin_speed

        if self.spin_duration < 500:
            self.spin_timer.setInterval(self.spin_speed + 10)

    def stop_spin(self):
        self.spin_timer.stop()
        self.is_spinning = False
        self.spin_timer.setInterval(self.spin_speed)

        # Находим первого активного участника (победителя выбывания)
        active_items = self.get_active_items()
        if active_items:
            winner = active_items[0]
            return winner.content, winner.is_image, winner
        return None, False, None