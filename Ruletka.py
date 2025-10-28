import sys
import os
from PyQt6.QtWidgets import (QApplication, QMainWindow, QFileDialog,
                             QMessageBox, QDialog, QListWidgetItem, QLabel, QPushButton, QVBoxLayout)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QFont
from PyQt6.uic import loadUi

from roulette_wheel import RouletteWheel


class TextEditDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        loadUi('text_dialog.ui', self)
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)

    def get_text(self):
        return self.textEdit.toPlainText()


class WinnerDialog(QDialog):
    def __init__(self, content, is_image, is_final_winner=False, parent=None):
        super().__init__(parent)
        loadUi('winner_dialog.ui', self)
        self.content = content
        self.is_image = is_image
        self.is_final_winner = is_final_winner
        self.init_ui()

    def init_ui(self):
        self.closeButton.clicked.connect(self.close)

        if self.is_final_winner:
            self.titleLabel.setText("🏆 ФИНАЛЬНЫЙ ПОБЕДИТЕЛЬ! 🏆")
            self.setStyleSheet("""
                QDialog {
                    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                              stop: 0 #f1c40f, stop: 1 #f39c12);
                    border-radius: 20px;
                }
            """)

        if self.is_image and os.path.exists(self.content):
            pixmap = QPixmap(self.content)
            if not pixmap.isNull():
                pixmap = pixmap.scaled(200, 200, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation)
                self.contentLabel.setPixmap(pixmap)
        else:
            self.contentLabel.setText(str(self.content))
            self.contentLabel.setWordWrap(True)


class EliminationDialog(QDialog):
    def __init__(self, eliminated_item, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Участник выбыл")
        self.setFixedSize(300, 200)
        self.setStyleSheet("""
            QDialog {
                background-color: #e74c3c;
                border-radius: 15px;
            }
            QLabel {
                background-color: rgba(255, 255, 255, 0.9);
                border-radius: 10px;
                padding: 15px;
                font-size: 14px;
                font-weight: bold;
            }
        """)

        layout = QVBoxLayout()

        title = QLabel("❌ ЛИКВИДИРОВАН   ❌")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: white; font-size: 18px; font-weight: bold; background: transparent;")
        layout.addWidget(title)

        content_label = QLabel(str(eliminated_item))
        content_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content_label.setWordWrap(True)
        layout.addWidget(content_label)

        close_btn = QPushButton("Продолжить")
        close_btn.clicked.connect(self.close)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 10px;
                border-radius: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        layout.addWidget(close_btn)

        self.setLayout(layout)


class RouletteApp(QMainWindow):
    def __init__(self):
        super().__init__()
        loadUi('roulette.ui', self)

        # Подключаем сигналы
        self.spinButton.clicked.connect(self.start_roulette)
        self.addTextButton.clicked.connect(self.add_text_item)
        self.addImageButton.clicked.connect(self.add_image_item)
        self.clearButton.clicked.connect(self.clear_roulette)
        self.resetEliminationButton.clicked.connect(self.reset_elimination)
        self.normalModeRadio.toggled.connect(self.on_mode_changed)
        self.eliminationModeRadio.toggled.connect(self.on_mode_changed)

        # Получаем ссылку на кастомный виджет рулетки
        self.roulette = self.rouletteWheel

        # Инициализация режима
        self.current_mode = "normal"
        self.eliminated_items = []

        self.update_status()

    def on_mode_changed(self):
        if self.normalModeRadio.isChecked():
            self.current_mode = "normal"
            self.modeDescriptionLabel.setText("Обычный режим: выбирается один случайный победитель из всех участников.")
        else:
            self.current_mode = "elimination"
            self.modeDescriptionLabel.setText(
                "Режим на выбывание: участники выбывают по одному, пока не останется один победитель.")

        self.update_elimination_display()

    def start_roulette(self):
        if self.current_mode == "normal":
            self.start_normal_roulette()
        else:
            self.start_elimination_roulette()

    def start_normal_roulette(self):
        success, message = self.roulette.start_spin()
        if success:
            self.spinButton.setEnabled(False)
            self.statusLabel.setText("Рулетка крутится...")
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(3200, self.check_normal_spin_result)
        else:
            QMessageBox.warning(self, "Предупреждение", message)

    def start_elimination_roulette(self):
        active_items = self.roulette.get_active_items()
        if len(active_items) <= 1:
            if len(active_items) == 1:
                # Показываем финального победителя
                winner = active_items[0]
                self.show_winner(winner.content, winner.is_image, True)
                self.statusLabel.setText("🎉 Найден финальный победитель!")
            else:
                QMessageBox.warning(self, "Предупреждение", "Нет активных участников!")
            return

        success, message = self.roulette.start_spin()
        if success:
            self.spinButton.setEnabled(False)
            self.statusLabel.setText("Рулетка крутится... Выбираем, кто выбывает!")
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(3200, self.check_elimination_spin_result)
        else:
            QMessageBox.warning(self, "Предупреждение", message)

    def check_normal_spin_result(self):
        winner_content, is_image, winner_item = self.roulette.stop_spin()
        if winner_content:
            self.show_winner(winner_content, is_image, False)
        self.spinButton.setEnabled(True)
        self.update_status()

    def check_elimination_spin_result(self):
        eliminated_content, is_image, eliminated_item = self.roulette.stop_spin()
        if eliminated_item:
            # Помечаем участника как выбывшего
            self.roulette.eliminate_item(eliminated_item)
            self.eliminated_items.append(eliminated_content)

            # Обновляем список выбывших
            self.update_elimination_display()

            # Показываем диалог выбывания
            elimination_dialog = EliminationDialog(eliminated_content, self)
            elimination_dialog.exec()

            # Проверяем, остался ли только один участник
            active_items = self.roulette.get_active_items()
            if len(active_items) == 1:
                winner = active_items[0]
                self.show_winner(winner.content, winner.is_image, True)
                self.statusLabel.setText("🎉 Найден финальный победитель!")
            else:
                self.statusLabel.setText(f"Участников осталось: {len(active_items)}")

        self.spinButton.setEnabled(True)
        self.update_status()

    def show_winner(self, content, is_image, is_final_winner):
        winner_dialog = WinnerDialog(content, is_image, is_final_winner, self)
        winner_dialog.exec()

    def update_elimination_display(self):
        active_items = self.roulette.get_active_items()
        self.eliminationStatusLabel.setText(f"Участников осталось: {len(active_items)}")

        # Обновляем список выбывших
        self.eliminatedList.clear()
        for item in self.eliminated_items:
            list_item = QListWidgetItem(f"❌ {item}")
            self.eliminatedList.addItem(list_item)

    def reset_elimination(self):
        self.roulette.reset_elimination()
        self.eliminated_items = []
        self.update_elimination_display()
        self.update_status()

    def add_text_item(self):
        dialog = TextEditDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            text = dialog.get_text()
            if text.strip():
                self.roulette.add_item(text.strip(), False)
                self.update_status()

    def add_image_item(self):
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Выберите изображение", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if file_name:
            self.roulette.add_item(file_name, True)
            self.update_status()

    def clear_roulette(self):
        self.roulette.clear_items()
        self.eliminated_items = []
        self.update_status()
        self.update_elimination_display()

    def update_status(self):
        total_count = len(self.roulette.items)
        active_count = len(self.roulette.get_active_items())

        if self.current_mode == "normal":
            self.statusLabel.setText(f"Всего элементов: {total_count}")
        else:
            self.statusLabel.setText(f"Всего элементов: {total_count}, Активных: {active_count}")

        self.spinButton.setEnabled(active_count > 0)


def main():
    app = QApplication(sys.argv)

    window = RouletteApp()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()