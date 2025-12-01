import sys
import cv2
import numpy as np
import serial
import time
from PyQt6 import QtCore, QtGui, QtWidgets, uic
from PyQt6.QtCore import QTimer, pyqtSignal, QThread, Qt, QSize
from PyQt6.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QFont
from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox


class CameraThread(QThread):
    """Поток для захвата кадров с камеры"""
    change_pixmap_signal = pyqtSignal(np.ndarray)

    def __init__(self):
        super().__init__()
        self._run_flag = True
        self.camera_index = 0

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

            # Небольшая задержка для стабильности (30 FPS)
            self.msleep(33)

        if cap:
            cap.release()

    def generate_test_image(self):
        """Генерирует тестовое изображение если камера не найдена"""
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        # Градиентный фон
        for i in range(480):
            color = int(50 + (i / 480) * 50)
            frame[i, :, :] = [color, color, color]

        cv2.putText(frame, "CAMERA SIMULATION", (100, 200),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)
        cv2.putText(frame, "Press START to begin", (150, 280),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (200, 200, 255), 2)

        # Добавляем симуляцию движения
        current_time = time.time()
        center_x = 320 + int(100 * np.sin(current_time))
        center_y = 240 + int(50 * np.cos(current_time * 0.7))
        cv2.circle(frame, (center_x, center_y), 30, (0, 200, 255), -1)

        return frame

    def stop(self):
        self._run_flag = False
        self.wait()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # Загружаем интерфейс из .ui файла
        uic.loadUi('main_window.ui', self)

        # Устанавливаем начальные размеры для адаптивности
        self.setMinimumSize(800, 600)

        # Центрируем окно на экране
        self.center_on_screen()

        # Инициализация переменных
        self.camera_thread = None
        self.arduino = None
        self.is_monitoring = False
        self.start_time = None
        self.is_fullscreen = False

        # Настройка времени (в секундах)
        self.first_alert_time = 10  # Первое сообщение через 10 секунд
        self.second_alert_time = 25  # Второе сообщение через 25 секунд (10 + 15)
        self.total_monitoring_time = 40  # Общее время мониторинга

        # Цвета
        self.standard_color = QColor(0, 255, 0, 180)  # Зеленый (стандартный)
        self.alert_color_1 = QColor(255, 0, 0, 180)  # Красный (damaged)
        self.alert_color_2 = QColor(255, 165, 0, 180)  # Оранжевый (normal)
        self.current_rectangle_color = self.standard_color

        # Подключение сигналов
        self.setup_connections()

        # Инициализация состояния
        self.initialize_state()

        # Подключение к Arduino
        self.connect_to_arduino()

        # Настройка прогресс-бара
        self.progressBar_time.setMaximum(self.total_monitoring_time)

        # Таймер для адаптивного изменения размера
        self.resize_timer = QTimer()
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(self.update_camera_display)

    def center_on_screen(self):
        """Центрирует окно на экране"""
        screen = QDesktopWidget().screenGeometry()
        size = self.geometry()
        self.move((screen.width() - size.width()) // 2,
                  (screen.height() - size.height()) // 2)

    def setup_connections(self):
        """Настройка соединений сигналов и слотов"""
        # Кнопки
        self.btn_start.clicked.connect(self.start_monitoring)
        self.btn_stop.clicked.connect(self.stop_monitoring)

        # Меню
        self.actionExit.triggered.connect(self.close)
        self.actionFullscreen.triggered.connect(self.toggle_fullscreen)
        self.actionAbout.triggered.connect(self.show_about)

        # Таймеры
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_timer)

        self.rectangle_timer = QTimer()
        self.rectangle_timer.timeout.connect(self.reset_rectangle_color)

        # Панель инструментов
        self.actionStart.triggered.connect(self.start_monitoring)
        self.actionStop.triggered.connect(self.stop_monitoring)

    def initialize_state(self):
        """Инициализация состояния приложения"""
        self.first_alert_triggered = False
        self.second_alert_triggered = False
        self.arduino_sent_0 = False
        self.arduino_sent_1 = False

        # Начальное отображение
        self.update_status_display("Stopped", "#dc3545")
        self.label_message.setText("Ready to start monitoring")
        self.label_message.setStyleSheet("color: #6c757d;")
        self.label_time_elapsed.setText("Elapsed time: 0s")
        self.progressBar_time.setValue(0)

    def resizeEvent(self, event):
        """Обработчик изменения размера окна"""
        super().resizeEvent(event)
        # Запускаем таймер для обновления отображения камеры
        self.resize_timer.start(100)

    def update_camera_display(self):
        """Обновление отображения камеры при изменении размера"""
        if hasattr(self, 'current_frame') and self.current_frame is not None:
            self.display_image(self.current_frame)

    def connect_to_arduino(self):
        """Подключение к Arduino"""
        try:
            port = self.lineEdit_port.text()
            baud_rate = int(self.lineEdit_baud.text())
            self.arduino = serial.Serial(port, baud_rate, timeout=1)
            time.sleep(2)  # Даем время на инициализацию

            self.label_arduino_status.setText(f"Arduino: Connected to {port} @ {baud_rate} baud")
            self.label_arduino_status.setStyleSheet("background-color: #d4edda; color: #155724;")
            print(f"Connected to Arduino on {port}")
        except Exception as e:
            print(f"Failed to connect to Arduino: {e}")
            self.arduino = None
            self.label_arduino_status.setText("Arduino: Not connected - check port/baud")
            self.label_arduino_status.setStyleSheet("background-color: #f8d7da; color: #721c24;")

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

    def update_status_display(self, status, color):
        """Обновление отображения статуса"""
        icons = {
            "Stopped": "⏹",
            "Monitoring": "▶",
            "Alert": "⚠",
            "Completed": "✓"
        }
        icon = icons.get(status, "⏹")
        self.label_status.setText(f"Status: {icon} {status}")
        self.label_status.setStyleSheet(f"background-color: {color}; color: white; padding: 5px; border-radius: 3px;")

    def start_monitoring(self):
        """Запуск мониторинга"""
        if self.is_monitoring:
            return

        print("Starting monitoring...")
        self.is_monitoring = True
        self.start_time = time.time()

        # Сброс флагов
        self.initialize_state()

        # Обновление UI
        self.update_status_display("Monitoring", "#28a745")
        self.label_message.setText("Monitoring started...")
        self.label_message.setStyleSheet("color: #155724; background-color: #d4edda;")

        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.actionStart.setEnabled(False)
        self.actionStop.setEnabled(True)

        # Запуск камеры
        self.camera_thread = CameraThread()
        self.camera_thread.change_pixmap_signal.connect(self.update_camera_feed)
        self.camera_thread.start()

        # Запуск таймера
        self.timer.start(100)  # Обновление каждые 100 мс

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
        self.update_status_display("Stopped", "#dc3545")
        self.label_message.setText("Monitoring stopped")
        self.label_message.setStyleSheet("color: #721c24; background-color: #f8d7da;")

        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.actionStart.setEnabled(True)
        self.actionStop.setEnabled(False)

        # Создаем тестовое изображение для отображения
        test_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        for i in range(480):
            color = int(30 + (i / 480) * 30)
            test_frame[i, :, :] = [color, color, color]

        cv2.putText(test_frame, "MONITORING STOPPED", (120, 200),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        cv2.putText(test_frame, "Press START to begin", (180, 280),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 255), 2)

        self.display_image(test_frame)

    def update_timer(self):
        """Обновление таймера и проверка событий"""
        if not self.start_time:
            return

        elapsed_time = time.time() - self.start_time

        # Обновляем прогресс-бар и время
        progress_value = min(int(elapsed_time), self.total_monitoring_time)
        self.progressBar_time.setValue(progress_value)
        self.label_time_elapsed.setText(f"Elapsed time: {int(elapsed_time)}s")

        # Обновляем отображение времени до событий
        if elapsed_time < self.first_alert_time:
            time_left = self.first_alert_time - int(elapsed_time)
            self.label_first_time.setText(f"{time_left}s")
            self.label_first_time.setStyleSheet("font-weight: bold; font-size: 14px; color: #007bff;")
        else:
            self.label_first_time.setText("0s")

        if elapsed_time < self.second_alert_time:
            time_left = self.second_alert_time - int(elapsed_time)
            self.label_second_time.setText(f"{time_left}s")
            self.label_second_time.setStyleSheet("font-weight: bold; font-size: 14px; color: #007bff;")
        else:
            self.label_second_time.setText("0s")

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
                self.label_message.setStyleSheet("color: #856404; background-color: #fff3cd;")
            self.arduino_sent_0 = True

        # Вторая отправка на Arduino
        if (self.arduino_sent_0 and not self.arduino_sent_1 and
                elapsed_time >= self.second_alert_time + 6):  # Ждем 3 секунды после первой отправки
            print("Sending '1' to Arduino")
            if self.send_to_arduino("1"):
                self.label_message.setText("NORMAL CAN - Sent '1' to Arduino")
                self.label_message.setStyleSheet("color: #004085; background-color: #cce5ff;")
            self.arduino_sent_1 = True

        # Автоматическая остановка после завершения
        if elapsed_time >= self.total_monitoring_time:
            self.stop_monitoring()

    def trigger_first_alert(self):
        """Первое событие - красный прямоугольник"""
        print("First alert triggered - DAMAGED CAN")
        self.first_alert_triggered = True
        self.current_rectangle_color = self.alert_color_1
        self.label_message.setText("⚠ DAMAGED CAN DETECTED")
        self.label_message.setStyleSheet("color: #721c24; background-color: #f8d7da; font-weight: bold;")
        self.update_status_display("Alert", "#dc3545")

        # Запускаем таймер для возврата цвета
        self.rectangle_timer.start(1500)  # 1.5 секунды

    def trigger_second_alert(self):
        """Второе событие - оранжевый прямоугольник"""
        print("Second alert triggered - NORMAL CAN")
        self.second_alert_triggered = True
        self.current_rectangle_color = self.alert_color_2
        self.label_message.setText("✓ NORMAL CAN DETECTED")
        self.label_message.setStyleSheet("color: #856404; background-color: #fff3cd; font-weight: bold;")
        self.update_status_display("Normal", "#ffc107")

        # Запускаем таймер для возврата цвета
        self.rectangle_timer.start(1500)  # 1.5 секунды

    def reset_rectangle_color(self):
        """Возврат к стандартному цвету прямоугольника"""
        self.current_rectangle_color = self.standard_color
        self.rectangle_timer.stop()

    def update_camera_feed(self, frame):
        """Обновление изображения с камеры"""
        self.current_frame = frame
