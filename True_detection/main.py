import sys
import cv2
import numpy as np
import serial
import time
from PyQt6 import QtCore, QtGui, QtWidgets, uic
from PyQt6.QtCore import QTimer, pyqtSignal, QThread, Qt
from PyQt6.QtGui import QImage, QPixmap, QPainter, QPen, QColor
from PyQt6.QtWidgets import QApplication, QMainWindow


class CameraThread(QThread):
    """Поток для захвата кадров с камеры"""
    change_pixmap_signal = pyqtSignal(np.ndarray)

    def __init__(self):
        super().__init__()
        self._run_flag = True
        self.camera_index = 0  # Используем камеру по умолчанию

    def run(self):
        # Пробуем разные индексы камер
        for i in range(3):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                print(f"Camera found at index {i}")
                break
            cap.release()
        else:
            print("No camera found, using mock image")
            cap = None

        while self._run_flag:
            if cap and cap.isOpened():
                ret, frame = cap.read()
                if ret:
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    frame = cv2.resize(frame, (640, 480))
                    self.change_pixmap_signal.emit(frame)
                else:
                    # Если камера не доступна, показываем черный экран
                    black_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                    self.change_pixmap_signal.emit(black_frame)
            else:
                # Генерируем тестовое изображение если камера не найдена
                test_frame = self.generate_test_image()
                self.change_pixmap_signal.emit(test_frame)

            # Небольшая задержка для стабильности
            self.msleep(30)

        if cap:
            cap.release()

    def generate_test_image(self):
        """Генерирует тестовое изображение если камера не найдена"""
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(frame, "CAMERA NOT FOUND", (150, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        cv2.putText(frame, "Using test image", (180, 280),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 1)
        return frame

    def stop(self):
        self._run_flag = False
        self.wait()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # Загружаем интерфейс из .ui файла
        uic.loadUi('main_window.ui', self)

        # Инициализация переменных
        self.camera_thread = None
        self.arduino = None
        self.is_monitoring = False
        self.start_time = None

        # Таймеры для управления событиями
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_timer)

        # Таймер для мигания прямоугольника
        self.rectangle_timer = QTimer()
        self.rectangle_timer.timeout.connect(self.reset_rectangle_color)

        # Настройка времени (в секундах)
        self.first_alert_time = 10  # Первое сообщение через 10 секунд
        self.second_alert_time = 25  # Второе сообщение через 25 секунд (10 + 15)

        # Цвета
        self.standard_color = QColor(0, 255, 0, 200)  # Зеленый (стандартный)
        self.alert_color_1 = QColor(255, 0, 0, 200)  # Красный (damaged)
        self.alert_color_2 = QColor(255, 165, 0, 200)  # Оранжевый (normal)
        self.current_rectangle_color = self.standard_color

        # Текущий кадр с камеры
        self.current_frame = None

        # Настройка отображения времени
        self.label_first_time.setText(str(self.first_alert_time))
        self.label_second_time.setText(str(self.second_alert_time))

        # Подключение кнопок
        self.btn_start.clicked.connect(self.start_monitoring)
        self.btn_stop.clicked.connect(self.stop_monitoring)

        # Для хранения состояния
        self.first_alert_triggered = False
        self.second_alert_triggered = False
        self.arduino_sent_0 = False
        self.arduino_sent_1 = False

        # Устанавливаем соединение с Arduino
        self.connect_to_arduino()

        # Устанавливаем начальное изображение
        self.setup_initial_display()

    def setup_initial_display(self):
        """Настройка начального отображения камеры"""
        initial_image = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.putText(initial_image, "Press START to begin", (180, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        self.display_image(initial_image)

    def connect_to_arduino(self):
        """Подключение к Arduino"""
        try:
            port = self.lineEdit_port.text()
            baud_rate = int(self.lineEdit_baud.text())
            self.arduino = serial.Serial(port, baud_rate, timeout=1)
            time.sleep(2)  # Даем время на инициализацию
            print(f"Connected to Arduino on {port}")
            self.lineEdit_port.setStyleSheet("background-color: #d4edda;")
            self.lineEdit_baud.setStyleSheet("background-color: #d4edda;")
        except Exception as e:
            print(f"Failed to connect to Arduino: {e}")
            print("Application will run without Arduino connection")
            self.arduino = None
            self.lineEdit_port.setStyleSheet("background-color: #f8d7da;")
            self.lineEdit_baud.setStyleSheet("background-color: #f8d7da;")

    def send_to_arduino(self, message):
        """Отправка сообщения на Arduino"""
        if self.arduino and self.arduino.is_open:
            try:
                self.arduino.write(message.encode())
                print(f"Sent to Arduino: {message}")
                return True
            except Exception as e:
                print(f"Error sending to Arduino: {e}")
                return False
        else:
            print("Arduino not connected")
            return False

    def start_monitoring(self):
        """Запуск мониторинга"""
        if self.is_monitoring:
            return

        print("Starting monitoring...")
        self.is_monitoring = True
        self.start_time = time.time()

        # Сброс флагов
        self.first_alert_triggered = False
        self.second_alert_triggered = False
        self.arduino_sent_0 = False
        self.arduino_sent_1 = False

        # Обновление сообщения
        self.label_message.setText("Monitoring started...")
        self.label_message.setStyleSheet("color: green; font-weight: bold;")

        # Запуск камеры
        self.camera_thread = CameraThread()
        self.camera_thread.change_pixmap_signal.connect(self.update_camera_feed)
        self.camera_thread.start()

        # Запуск таймера
        self.timer.start(100)  # Обновление каждые 100 мс

        # Обновление UI
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.label_status.setText("Status: Monitoring")
        self.label_status.setStyleSheet("color: green; font-weight: bold;")

    def stop_monitoring(self):
        """Остановка мониторинга"""
        if not self.is_monitoring:
            return

        print("Stopping monitoring...")
        self.is_monitoring = False

        # Остановка камеры
        if self.camera_thread:
            self.camera_thread.stop()
            self.camera_thread = None

        # Остановка таймеров
        self.timer.stop()
        self.rectangle_timer.stop()

        # Сброс цвета прямоугольника
        self.current_rectangle_color = self.standard_color

        # Обновление UI
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.label_status.setText("Status: Stopped")
        self.label_status.setStyleSheet("color: red;")
        self.label_message.setText("No messages")
        self.label_message.setStyleSheet("")

        # Очистка изображения
        self.setup_initial_display()

    def update_timer(self):
        """Обновление таймера и проверка событий"""
        if not self.start_time:
            return

        elapsed_time = time.time() - self.start_time

        # Обновляем отображение времени
        self.label_first_time.setText(f"{self.first_alert_time - int(elapsed_time)}s"
                                      if elapsed_time < self.first_alert_time
                                      else "0s")
        self.label_second_time.setText(f"{self.second_alert_time - int(elapsed_time)}s"
                                       if elapsed_time < self.second_alert_time
                                       else "0s")

        # Проверка первого события
        if not self.first_alert_triggered and elapsed_time >= self.first_alert_time:
            self.trigger_first_alert()

        # Проверка второго события
        if (not self.second_alert_triggered and self.first_alert_triggered and
                elapsed_time >= self.second_alert_time):
            self.trigger_second_alert()

        # Отправка на Arduino (после второго события)
        if (self.second_alert_triggered and not self.arduino_sent_0 and
                elapsed_time >= self.second_alert_time + 3):
            print("Sending '0' to Arduino")
            if self.send_to_arduino("0"):
                self.label_message.setText("NORMAL CAN - Sent '0' to Arduino")
                self.label_message.setStyleSheet("color: orange; font-weight: bold;")
            self.arduino_sent_0 = True

        # Вторая отправка на Arduino
        if (self.arduino_sent_0 and not self.arduino_sent_1 and
                elapsed_time >= self.second_alert_time + 6):  # Ждем 3 секунды после первой отправки
            print("Sending '1' to Arduino")
            if self.send_to_arduino("1"):
                self.label_message.setText("NORMAL CAN - Sent '1' to Arduino")
                self.label_message.setStyleSheet("color: blue; font-weight: bold;")
            self.arduino_sent_1 = True

    def trigger_first_alert(self):
        """Первое событие - красный прямоугольник"""
        print("First alert triggered - DAMAGED CAN")
        self.first_alert_triggered = True
        self.current_rectangle_color = self.alert_color_1
        self.label_message.setText("DAMAGED CAN")
        self.label_message.setStyleSheet("color: red; font-weight: bold;")

        # Запускаем таймер для возврата цвета
        self.rectangle_timer.start(1500)  # 1.5 секунды

    def trigger_second_alert(self):
        """Второе событие - оранжевый прямоугольник"""
        print("Second alert triggered - NORMAL CAN")
        self.second_alert_triggered = True
        self.current_rectangle_color = self.alert_color_2
        self.label_message.setText("NORMAL CAN")
        self.label_message.setStyleSheet("color: orange; font-weight: bold;")

        # Запускаем таймер для возврата цвета
        self.rectangle_timer.start(1500)  # 1.5 секунды

    def reset_rectangle_color(self):
        """Возврат к стандартному цвету прямоугольника"""
        self.current_rectangle_color = self.standard_color
        self.rectangle_timer.stop()

    def update_camera_feed(self, frame):
        """Обновление изображения с камеры"""
        self.current_frame = frame
        self.display_image(frame)

    def display_image(self, frame):
        """Отображение изображения с прямоугольником"""
        if frame is None:
            return

        height, width, channel = frame.shape
        bytes_per_line = 3 * width

        # Создаем QImage из кадра
        q_img = QImage(frame.data, width, height, bytes_per_line, QImage.Format_RGB888)

        # Создаем QPixmap для рисования
        pixmap = QPixmap.fromImage(q_img)

        # Рисуем прямоугольник
        painter = QPainter(pixmap)
        pen = QPen(self.current_rectangle_color)
        pen.setWidth(3)
        painter.setPen(pen)

        # Прямоугольник по центру (20% от размера изображения)
        rect_width = width // 5
        rect_height = height // 5
        rect_x = (width - rect_width) // 2
        rect_y = (height - rect_height) // 2

        # Рисуем прямоугольник
        painter.drawRect(rect_x, rect_y, rect_width, rect_height)

        # Добавляем текст в центр прямоугольника
        painter.setPen(QPen(Qt.white))
        painter.setFont(QtGui.QFont("Arial", 12, QtGui.QFont.Bold))

        # Определяем какой текст отображать
        if self.current_rectangle_color == self.alert_color_1:
            text = "DAMAGED"
            painter.setPen(QPen(Qt.red))
        elif self.current_rectangle_color == self.alert_color_2:
            text = "NORMAL"
            painter.setPen(QPen(Qt.yellow))
        else:
            text = "OK"
            painter.setPen(QPen(Qt.green))

        painter.drawText(rect_x + rect_width // 4, rect_y + rect_height // 2, text)
        painter.end()

        # Отображаем изображение
        scaled_pixmap = pixmap.scaled(
            self.label_camera.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
        self.label_camera.setPixmap(scaled_pixmap)

    def closeEvent(self, event):
        """Обработка закрытия окна"""
        self.stop_monitoring()

        # Закрытие соединения с Arduino
        if self.arduino and self.arduino.is_open:
            self.arduino.close()
            print("Arduino connection closed")

        event.accept()


def main():
    app = QApplication(sys.argv)

    # Устанавливаем стиль приложения
    app.setStyle('Fusion')

    window = MainWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()