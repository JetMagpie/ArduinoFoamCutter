import sys
import serial
import serial.tools.list_ports
import time
import os
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                             QWidget, QPushButton, QComboBox, QLabel, QTextEdit,
                             QGroupBox, QGridLayout, QMessageBox, QDoubleSpinBox,
                             QFileDialog, QProgressBar)
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt, QTimer


class StepperController(QMainWindow):
    def __init__(self):
        super().__init__()
        self.serial_port = None
        self.enable_state = False
        self.receive_buffer = ""
        self.emergency_stop_flag = False

        self.setup_ui()
        self.setup_timers()

    def setup_ui(self):
        self.setWindowTitle("Arduino热切机")
        self.setGeometry(200, 200, 1300, 850)  # 窗口略大以适应新控件

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # ========== 串口连接区域 ==========
        serial_group = QGroupBox("串口连接")
        serial_layout = QGridLayout(serial_group)

        self.port_combo = QComboBox()
        self.refresh_ports()

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.clicked.connect(self.refresh_ports)

        self.connect_btn = QPushButton("打开串口")
        self.connect_btn.clicked.connect(self.toggle_connection)

        serial_layout.addWidget(QLabel("端口:"), 0, 0)
        serial_layout.addWidget(self.port_combo, 0, 1)
        serial_layout.addWidget(self.refresh_btn, 0, 2)
        serial_layout.addWidget(self.connect_btn, 0, 3)

        main_layout.addWidget(serial_group)

        # ========== 控制按钮区域 ==========
        control_group = QGroupBox("控制")
        control_layout = QHBoxLayout(control_group)

        self.enable_btn = QPushButton("使能 OFF")
        self.enable_btn.setCheckable(True)
        self.enable_btn.clicked.connect(self.toggle_enable)
        self.enable_btn.setEnabled(False)

        self.emergency_btn = QPushButton("急停")
        self.emergency_btn.clicked.connect(self.emergency_stop)
        self.emergency_btn.setEnabled(False)
        self.emergency_btn.setStyleSheet("background-color: #ff6666;")

        control_layout.addWidget(self.enable_btn)
        control_layout.addWidget(self.emergency_btn)
        control_layout.addStretch()

        main_layout.addWidget(control_group)

        # ========== 手动移动区域 ==========
        move_group = QGroupBox("手动移动")
        move_layout = QGridLayout(move_group)

        move_layout.addWidget(QLabel("A侧 X (mm):"), 0, 0)
        move_layout.addWidget(QLabel("A侧 Y (mm):"), 0, 1)
        move_layout.addWidget(QLabel("B侧 X (mm):"), 0, 2)
        move_layout.addWidget(QLabel("B侧 Y (mm):"), 0, 3)
        move_layout.addWidget(QLabel("速度 (mm/s):"), 0, 4)

        self.dxA_spin = QDoubleSpinBox()
        self.dxA_spin.setRange(-1000, 1000)
        self.dxA_spin.setDecimals(2)
        self.dxA_spin.setValue(0)
        self.dxA_spin.setSingleStep(1)

        self.dyA_spin = QDoubleSpinBox()
        self.dyA_spin.setRange(-1000, 1000)
        self.dyA_spin.setDecimals(2)
        self.dyA_spin.setValue(0)
        self.dyA_spin.setSingleStep(1)

        self.dxB_spin = QDoubleSpinBox()
        self.dxB_spin.setRange(-1000, 1000)
        self.dxB_spin.setDecimals(2)
        self.dxB_spin.setValue(0)
        self.dxB_spin.setSingleStep(1)

        self.dyB_spin = QDoubleSpinBox()
        self.dyB_spin.setRange(-1000, 1000)
        self.dyB_spin.setDecimals(2)
        self.dyB_spin.setValue(0)
        self.dyB_spin.setSingleStep(1)

        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.1, 500)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setValue(10)
        self.speed_spin.setSingleStep(1)

        move_layout.addWidget(self.dxA_spin, 1, 0)
        move_layout.addWidget(self.dyA_spin, 1, 1)
        move_layout.addWidget(self.dxB_spin, 1, 2)
        move_layout.addWidget(self.dyB_spin, 1, 3)
        move_layout.addWidget(self.speed_spin, 1, 4)

        self.send_move_btn = QPushButton("发送移动指令")
        self.send_move_btn.clicked.connect(self.send_go_command)
        self.send_move_btn.setEnabled(False)
        move_layout.addWidget(self.send_move_btn, 2, 0, 1, 5)

        main_layout.addWidget(move_group)

        # ========== 曲线绘制区域（修改部分）==========
        draw_group = QGroupBox("曲线切割")
        draw_layout = QGridLayout(draw_group)

        # 文件选择
        draw_layout.addWidget(QLabel("A侧 dat文件:"), 0, 0)
        self.selectA_btn = QPushButton("选择文件A")
        self.selectA_btn.clicked.connect(self.select_file_A)
        draw_layout.addWidget(self.selectA_btn, 0, 1)
        self.fileA_label = QLabel("未选择")
        draw_layout.addWidget(self.fileA_label, 0, 2, 1, 4)

        draw_layout.addWidget(QLabel("B侧 dat文件:"), 1, 0)
        self.selectB_btn = QPushButton("选择文件B")
        self.selectB_btn.clicked.connect(self.select_file_B)
        draw_layout.addWidget(self.selectB_btn, 1, 1)
        self.fileB_label = QLabel("未选择")
        draw_layout.addWidget(self.fileB_label, 1, 2, 1, 4)

        # 参数行：缩放比例A、缩放比例B、初始进给A、初始进给B
        draw_layout.addWidget(QLabel("缩放比例A:"), 2, 0)
        self.scaleA_spin = QDoubleSpinBox()
        self.scaleA_spin.setRange(0.001, 1000)
        self.scaleA_spin.setDecimals(3)
        self.scaleA_spin.setValue(1.0)
        draw_layout.addWidget(self.scaleA_spin, 2, 1)

        draw_layout.addWidget(QLabel("缩放比例B:"), 2, 2)
        self.scaleB_spin = QDoubleSpinBox()
        self.scaleB_spin.setRange(0.001, 1000)
        self.scaleB_spin.setDecimals(3)
        self.scaleB_spin.setValue(1.0)
        draw_layout.addWidget(self.scaleB_spin, 2, 3)

        draw_layout.addWidget(QLabel("初始进给A (mm):"), 2, 4)
        self.feedA_spin = QDoubleSpinBox()
        self.feedA_spin.setRange(-1000, 1000)
        self.feedA_spin.setDecimals(2)
        self.feedA_spin.setValue(0)
        draw_layout.addWidget(self.feedA_spin, 2, 5)

        draw_layout.addWidget(QLabel("初始进给B (mm):"), 2, 6)
        self.feedB_spin = QDoubleSpinBox()
        self.feedB_spin.setRange(-1000, 1000)
        self.feedB_spin.setDecimals(2)
        self.feedB_spin.setValue(0)
        draw_layout.addWidget(self.feedB_spin, 2, 7)

        # 绘图速度、开始绘制按钮、进度条
        draw_layout.addWidget(QLabel("最大进给速度 (mm/s):"), 3, 0)
        self.draw_speed_spin = QDoubleSpinBox()
        self.draw_speed_spin.setRange(0.1, 500)
        self.draw_speed_spin.setDecimals(2)
        self.draw_speed_spin.setValue(10)
        draw_layout.addWidget(self.draw_speed_spin, 3, 1)

        self.draw_btn = QPushButton("开始切割曲线")
        self.draw_btn.clicked.connect(self.start_drawing)
        self.draw_btn.setEnabled(False)
        draw_layout.addWidget(self.draw_btn, 3, 2, 1, 2)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        draw_layout.addWidget(self.progress_bar, 3, 4, 1, 4)

        main_layout.addWidget(draw_group)

        # ========== 控制台 ==========
        console_group = QGroupBox("串口输出")
        console_layout = QVBoxLayout(console_group)

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setFont(QFont("Courier", 9))
        palette = self.console.palette()
        palette.setColor(self.console.backgroundRole(), QColor(30, 30, 30))
        palette.setColor(self.console.foregroundRole(), QColor(220, 220, 220))
        self.console.setPalette(palette)

        console_layout.addWidget(self.console)
        main_layout.addWidget(console_group)

    def setup_timers(self):
        self.read_timer = QTimer()
        self.read_timer.timeout.connect(self.read_data)
        self.port_timer = QTimer()
        self.port_timer.timeout.connect(self.refresh_ports)
        self.port_timer.start(2000)

    # 文件选择
    def select_file_A(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "选择A侧dat文件", "", "DAT files (*.dat);;All files (*)")
        if file_path:
            self.fileA_label.setText(os.path.basename(file_path))
            self.fileA_path = file_path
            self.check_draw_ready()

    def select_file_B(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "选择B侧dat文件", "", "DAT files (*.dat);;All files (*)")
        if file_path:
            self.fileB_label.setText(os.path.basename(file_path))
            self.fileB_path = file_path
            self.check_draw_ready()

    def check_draw_ready(self):
        if hasattr(self, 'fileA_path') and hasattr(self, 'fileB_path') and self.fileA_path and self.fileB_path:
            if self.serial_port and self.serial_port.is_open:
                self.draw_btn.setEnabled(True)
            else:
                self.draw_btn.setEnabled(False)
        else:
            self.draw_btn.setEnabled(False)

    # 串口操作
    def refresh_ports(self):
        current_port = self.port_combo.currentText()
        ports = [port.device for port in serial.tools.list_ports.comports()]
        self.port_combo.clear()
        self.port_combo.addItems(ports)
        if current_port in ports:
            self.port_combo.setCurrentText(current_port)

    def toggle_connection(self):
        if self.serial_port and self.serial_port.is_open:
            self.close_serial()
        else:
            self.open_serial()

    def open_serial(self):
        if self.port_combo.count() == 0:
            QMessageBox.warning(self, "警告", "没有可用的串口！")
            return
        port_name = self.port_combo.currentText()
        try:
            self.serial_port = serial.Serial(
                port=port_name,
                baudrate=115200,
                timeout=0.05
            )
            if self.serial_port.is_open:
                self.connect_btn.setText("关闭串口")
                self.read_timer.start(50)
                self.console.append(f"已连接到 {port_name}")
                self.receive_buffer = ""
                self.enable_btn.setEnabled(True)
                self.emergency_btn.setEnabled(True)
                self.send_move_btn.setEnabled(True)
                self.check_draw_ready()
            else:
                QMessageBox.critical(self, "错误", f"无法打开端口 {port_name}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开串口失败: {str(e)}")

    def close_serial(self):
        if self.serial_port and self.serial_port.is_open:
            self.read_timer.stop()
            self.serial_port.close()
            self.connect_btn.setText("打开串口")
            self.console.append("串口已关闭")
            self.enable_btn.setEnabled(False)
            self.emergency_btn.setEnabled(False)
            self.send_move_btn.setEnabled(False)
            self.draw_btn.setEnabled(False)
            self.enable_btn.setChecked(False)
            self.enable_btn.setText("使能 OFF")
            self.enable_state = False

    def read_data(self):
        if self.serial_port and self.serial_port.is_open:
            try:
                data = self.serial_port.read(self.serial_port.in_waiting or 1)
                if data:
                    text = data.decode('utf-8', errors='ignore')
                    self.receive_buffer += text
                    if '\n' in self.receive_buffer or '\r' in self.receive_buffer:
                        lines = self.receive_buffer.replace('\r', '\n').split('\n')
                        for line in lines[:-1]:
                            if line.strip():
                                self.console.append(line)
                        self.receive_buffer = lines[-1]
            except Exception as e:
                print(f"读取串口错误: {e}")

    def send_command(self, command):
        if not self.serial_port or not self.serial_port.is_open:
            QMessageBox.warning(self, "警告", "请先打开串口！")
            return
        try:
            self.serial_port.write((command + '\n').encode('utf-8'))
            self.console.append(f"[发送] {command}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"发送失败: {str(e)}")

    # 控制功能
    def toggle_enable(self):
        if self.enable_btn.isChecked():
            self.send_command("ENA on")
            self.enable_btn.setText("使能 ON")
            self.enable_state = True
        else:
            self.send_command("ENA off")
            self.enable_btn.setText("使能 OFF")
            self.enable_state = False

    def emergency_stop(self):
        self.emergency_stop_flag = True
        self.send_command("STOP")
        self.console.append("急停指令已发送")

    def send_go_command(self):
        dxA = self.dxA_spin.value()
        dyA = self.dyA_spin.value()
        dxB = self.dxB_spin.value()
        dyB = self.dyB_spin.value()
        speed = self.speed_spin.value()
        if speed <= 0:
            QMessageBox.warning(self, "警告", "速度必须大于0")
            return
        command = f"GO {dxA:.2f} {dyA:.2f} {dxB:.2f} {dyB:.2f} {speed:.2f}"
        self.send_command(command)

    # 绘制曲线
    def load_dat_file(self, filepath):
        points = []
        with open(filepath, 'r') as f:
            lines = f.readlines()
        for line in lines:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                try:
                    x = float(parts[0])
                    y = float(parts[1])
                    points.append((x, y))
                except ValueError:
                    continue
        if not points:
            raise ValueError("文件中没有有效坐标数据")
        return points

    def send_and_wait(self, command, timeout=30):
        self.serial_port.write((command + '\n').encode('utf-8'))
        self.console.append(f"[发送] {command}")
        start_time = time.time()
        buffer = ''
        while time.time() - start_time < timeout:
            if self.emergency_stop_flag:
                return False
            if self.serial_port.in_waiting:
                data = self.serial_port.read(self.serial_port.in_waiting).decode('utf-8', errors='ignore')
                buffer += data
                if '\n' in buffer:
                    lines = buffer.split('\n')
                    for line in lines[:-1]:
                        line = line.strip()
                        if line:
                            self.console.append(line)
                            if "Movement completed" in line:
                                return True
                    buffer = lines[-1]
            QApplication.processEvents()
            time.sleep(0.01)
        return False

    def start_drawing(self):
        if not hasattr(self, 'fileA_path') or not hasattr(self, 'fileB_path') or not self.fileA_path or not self.fileB_path:
            QMessageBox.warning(self, "警告", "请先选择两个dat文件")
            return

        try:
            pointsA = self.load_dat_file(self.fileA_path)
            pointsB = self.load_dat_file(self.fileB_path)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"读取文件失败: {str(e)}")
            return

        if len(pointsA) != len(pointsB):
            QMessageBox.critical(self, "错误", "两个文件的点数不相同，无法同步绘制")
            return

        num_points = len(pointsA)
        if num_points < 2:
            QMessageBox.critical(self, "错误", "文件点数太少，至少需要2个点")
            return

        if not self.serial_port or not self.serial_port.is_open:
            QMessageBox.warning(self, "警告", "请先打开串口")
            return

        self.draw_btn.setEnabled(False)
        self.emergency_stop_flag = False

        need_disable_after = False
        if not self.enable_state:
            self.send_command("ENA on")
            self.enable_state = True
            self.enable_btn.setChecked(True)
            self.enable_btn.setText("使能 ON")
            need_disable_after = True
            time.sleep(0.5)

        self.read_timer.stop()

        try:
            scaleA = self.scaleA_spin.value()
            scaleB = self.scaleB_spin.value()
            feedA = self.feedA_spin.value()
            feedB = self.feedB_spin.value()
            draw_speed = self.draw_speed_spin.value()

            # 1. 初始进给（使用独立的A、B进给值）
            if feedA != 0 or feedB != 0:
                self.console.append("执行初始进给...")
                if not self.send_and_wait(f"GO {feedA:.2f} 0 {feedB:.2f} 0 {draw_speed:.2f}"):
                    raise Exception("初始进给失败或中断")

            # 2. 逐点绘制
            self.progress_bar.setValue(0)
            for i in range(num_points - 1):
                if self.emergency_stop_flag:
                    break
                dxA = scaleA * (pointsA[i+1][0] - pointsA[i][0])
                dyA = scaleA * (pointsA[i+1][1] - pointsA[i][1])
                dxB = scaleB * (pointsB[i+1][0] - pointsB[i][0])
                dyB = scaleB * (pointsB[i+1][1] - pointsB[i][1])

                command = f"GO {dxA:.3f} {dyA:.3f} {dxB:.3f} {dyB:.3f} {draw_speed:.3f}"
                if not self.send_and_wait(command):
                    raise Exception(f"第{i+1}段移动失败或中断")

                progress = int((i + 1) / (num_points - 1) * 100)
                self.progress_bar.setValue(progress)
                QApplication.processEvents()

            # 3. 退回进给（使用负的进给值）
            if feedA != 0 or feedB != 0:
                self.console.append("执行退回进给...")
                if not self.send_and_wait(f"GO {-feedA:.2f} 0 {-feedB:.2f} 0 {draw_speed:.2f}"):
                    raise Exception("退回进给失败或中断")

            if self.emergency_stop_flag:
                self.console.append("绘制被急停中断")
            else:
                self.console.append("曲线绘制完成！")
                self.progress_bar.setValue(100)

        except Exception as e:
            self.console.append(f"绘制出错: {str(e)}")
            QMessageBox.critical(self, "错误", f"绘制过程中出错: {str(e)}")
        finally:
            self.read_timer.start(50)
            if need_disable_after:
                self.send_command("ENA off")
                self.enable_state = False
                self.enable_btn.setChecked(False)
                self.enable_btn.setText("使能 OFF")
            self.draw_btn.setEnabled(True)
            self.emergency_stop_flag = False

    def closeEvent(self, event):
        self.close_serial()
        self.read_timer.stop()
        self.port_timer.stop()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    window = StepperController()
    window.show()
    sys.exit(app.exec_())