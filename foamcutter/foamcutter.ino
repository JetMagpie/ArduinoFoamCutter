#include <AccelStepper.h>
#include <math.h>

// ================== 可调参数 ==================
#define PULSES_PER_REV 400      // 电机转一圈所需脉冲数

// 每个电机每圈移动毫米数（负值表示反转）
#define A_X_MM_PER_REV -1.0
#define A_Y_MM_PER_REV -1.0
#define B_X_MM_PER_REV 1.0
#define B_Y_MM_PER_REV -1.0

// 加速度（步/秒²），足够大以快速达到设定速度
#define ACCELERATION 100000.0
// =============================================

// 每个电机的每毫米脉冲数和方向因子
float stepsPerMM_A_X, stepsPerMM_A_Y, stepsPerMM_B_X, stepsPerMM_B_Y;
float dirFactor_A_X, dirFactor_A_Y, dirFactor_B_X, dirFactor_B_Y;

// ================== 引脚定义 ==================
#define EN_PIN 54                 // PF0 (A0)

#define A_X_STEP 2                // PE4
#define A_X_DIR 5                 // PE3
#define A_Y_STEP 6                // PH3
#define A_Y_DIR 3                 // PE5
#define B_X_STEP 8                // PH5
#define B_X_DIR 7                 // PH4
#define B_Y_STEP 12               // PB6
#define B_Y_DIR 11                // PB5
// =============================================

#define ENABLE_ON_STATE LOW
#define ENABLE_OFF_STATE HIGH

AccelStepper stepperA_X(AccelStepper::DRIVER, A_X_STEP, A_X_DIR);
AccelStepper stepperA_Y(AccelStepper::DRIVER, A_Y_STEP, A_Y_DIR);
AccelStepper stepperB_X(AccelStepper::DRIVER, B_X_STEP, B_X_DIR);
AccelStepper stepperB_Y(AccelStepper::DRIVER, B_Y_STEP, B_Y_DIR);

AccelStepper* motors[] = {&stepperA_X, &stepperA_Y, &stepperB_X, &stepperB_Y};
const int NUM_MOTORS = 4;

bool enableState = false;

void setEnable(bool on);
void printHelp();
void moveMotors(float dxA, float dyA, float dxB, float dyB, float speed);
void stopMotors();

void setup() {
  Serial.begin(115200);
  pinMode(EN_PIN, OUTPUT);
  setEnable(false);

  // 计算每个电机的每毫米脉冲数和方向因子
  stepsPerMM_A_X = PULSES_PER_REV / fabs(A_X_MM_PER_REV);
  dirFactor_A_X = (A_X_MM_PER_REV > 0) ? 1.0 : -1.0;
  stepsPerMM_A_Y = PULSES_PER_REV / fabs(A_Y_MM_PER_REV);
  dirFactor_A_Y = (A_Y_MM_PER_REV > 0) ? 1.0 : -1.0;
  stepsPerMM_B_X = PULSES_PER_REV / fabs(B_X_MM_PER_REV);
  dirFactor_B_X = (B_X_MM_PER_REV > 0) ? 1.0 : -1.0;
  stepsPerMM_B_Y = PULSES_PER_REV / fabs(B_Y_MM_PER_REV);
  dirFactor_B_Y = (B_Y_MM_PER_REV > 0) ? 1.0 : -1.0;

  // 设置最大速度（初始值，后续在运动时动态调整）
  for (int i = 0; i < NUM_MOTORS; i++) {
    motors[i]->setMaxSpeed(10000);
    motors[i]->setAcceleration(ACCELERATION);
  }

  Serial.println("Stepper controller ready. Type Help for commands.");
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.length() == 0) return;

    if (cmd.equalsIgnoreCase("ENA on")) {
      setEnable(true);
      Serial.println("Enable ON");
    }
    else if (cmd.equalsIgnoreCase("ENA off")) {
      setEnable(false);
      Serial.println("Enable OFF");
    }
    else if (cmd.equalsIgnoreCase("STOP")) {
      stopMotors();
      Serial.println("STOP");
    }
    else if (cmd.equalsIgnoreCase("Help")) {
      printHelp();
    }
    else if (cmd.startsWith("GO")) {
      int firstSpace = cmd.indexOf(' ');
      if (firstSpace == -1) {
        Serial.println("Invalid GO command");
        return;
      }
      String params = cmd.substring(firstSpace + 1);
      params.trim();

      float values[5];
      int idx = 0;
      while (params.length() > 0 && idx < 5) {
        int space = params.indexOf(' ');
        String token;
        if (space != -1) {
          token = params.substring(0, space);
          params = params.substring(space + 1);
        } else {
          token = params;
          params = "";
        }
        values[idx++] = token.toFloat();
      }
      if (idx < 5) {
        Serial.println("Error: Not enough parameters");
        return;
      }

      float dxA = values[0];
      float dyA = values[1];
      float dxB = values[2];
      float dyB = values[3];
      float speed = values[4];

      moveMotors(dxA, dyA, dxB, dyB, speed);
    }
    else {
      Serial.println("Unknown command. Type Help for instructions.");
    }
  }
}

void setEnable(bool on) {
  enableState = on;
  digitalWrite(EN_PIN, on ? ENABLE_ON_STATE : ENABLE_OFF_STATE);
}

void stopMotors() {
  for (int i = 0; i < NUM_MOTORS; i++) {
    motors[i]->stop();         // 立即停止，速度归零
    motors[i]->move(0);        // 清除当前移动目标
  }
}

void printHelp() {
  Serial.println("Available commands:");
  Serial.println("  ENA on          - Enable steppers");
  Serial.println("  ENA off         - Disable steppers");
  Serial.println("  GO <dxA> <dyA> <dxB> <dyB> <speed>  - Move relative distances (mm) at speed (mm/s)");
  Serial.println("  STOP            - Emergency stop");
  Serial.println("  Help            - Print this help");
}

void moveMotors(float dxA, float dyA, float dxB, float dyB, float speed) {
  if (speed <= 0) {
    Serial.println("Speed must be positive");
    return;
  }

  // 1. 计算每个轴所需步数
  long stepsA_X = round(dxA * stepsPerMM_A_X * dirFactor_A_X);
  long stepsA_Y = round(dyA * stepsPerMM_A_Y * dirFactor_A_Y);
  long stepsB_X = round(dxB * stepsPerMM_B_X * dirFactor_B_X);
  long stepsB_Y = round(dyB * stepsPerMM_B_Y * dirFactor_B_Y);

  Serial.print("Steps A_X="); Serial.println(stepsA_X);
  Serial.print("Steps A_Y="); Serial.println(stepsA_Y);
  Serial.print("Steps B_X="); Serial.println(stepsB_X);
  Serial.print("Steps B_Y="); Serial.println(stepsB_Y);

  // 2. 计算两侧的合成位移
  float distA = sqrt(dxA * dxA + dyA * dyA);
  float distB = sqrt(dxB * dxB + dyB * dyB);
  float dist_max = max(distA, distB);
  if (dist_max == 0) {
    Serial.println("No movement");
    return;
  }

  // 3. 计算总时间（最快侧以给定速度运动）
  float T = dist_max / speed;  // 秒

  // 4. 计算每个电机的脉冲频率（步/秒）
  float speedA_X = abs(stepsA_X) / T;
  float speedA_Y = abs(stepsA_Y) / T;
  float speedB_X = abs(stepsB_X) / T;
  float speedB_Y = abs(stepsB_Y) / T;

  Serial.print("speedA_X="); Serial.println(speedA_X);
  Serial.print("speedA_Y="); Serial.println(speedA_Y);
  Serial.print("speedB_X="); Serial.println(speedB_X);
  Serial.print("speedB_Y="); Serial.println(speedB_Y);

  // 5. 设置各电机目标相对位移
  stepperA_X.move(stepsA_X);
  stepperA_Y.move(stepsA_Y);
  stepperB_X.move(stepsB_X);
  stepperB_Y.move(stepsB_Y);

  // 6. 设置最大速度（略高于运行速度，确保能达到）
  stepperA_X.setMaxSpeed(speedA_X * 1.2);
  stepperA_Y.setMaxSpeed(speedA_Y * 1.2);
  stepperB_X.setMaxSpeed(speedB_X * 1.2);
  stepperB_Y.setMaxSpeed(speedB_Y * 1.2);

  // 7. 处理使能
  bool needDisableAfter = false;
  if (!enableState) {
    setEnable(true);
    needDisableAfter = true;
  }

  // 8. 运动循环：不断调用 run() 直到所有电机到位或收到STOP
  unsigned long startTime = millis();
  const unsigned long TIMEOUT = 30000;  // 30秒超时保护

  while (true) {
    // 检查超时
    if (millis() - startTime > TIMEOUT) {
      Serial.println("Motion timeout!");
      break;
    }

    // 检查STOP命令
    if (Serial.available()) {
      String cmd = Serial.readStringUntil('\n');
      cmd.trim();
      if (cmd.equalsIgnoreCase("STOP")) {
        stopMotors();
        Serial.println("STOP");
        break;
      }
    }

    // 调用 run()，该函数返回 true 表示电机仍在运动
    bool anyRunning = false;
    if (stepperA_X.run()) anyRunning = true;
    if (stepperA_Y.run()) anyRunning = true;
    if (stepperB_X.run()) anyRunning = true;
    if (stepperB_Y.run()) anyRunning = true;

    if (!anyRunning) {
      // 所有电机都已完成目标
      break;
    }

    // 防止过度占用CPU
    delay(0);
  }

  // 9. 恢复使能状态
  if (needDisableAfter) {
    setEnable(false);
  }

  Serial.println("Movement completed");
}