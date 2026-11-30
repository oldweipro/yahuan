# ESP32-S3 + JOHO RLU-I25M 最小示例

**六轴机械臂目前只做 J1 底座。** 用现有一只舵机完成空载试转，打印和装配从这里开始。[J1 底座指南](mechanical/rlu_arm/README.md)

ESP-IDF C 程序，不需要 Arduino 或厂商 SDK。启动后先回中位，再在位置 1800 和 2300 之间循环摆动，每次运动用时 1 秒、两次命令间隔约 2 秒。

## 硬件与接线

当前只有 ESP32-S3 和舵机时，还需要：

- UT-01 舵机转接板，或确认兼容 JOHO UART 单线半双工舵机、支持 3.3V MCU 发送信号的转接电路。
- 舵机独立电源。舵机额定工作电压为 5.0–8.4V、堵转电流 3A；例如使用稳压 7.4V、至少 3A 的电源，并核对转接板电源输入规格。禁止接 12V。

厂家说明舵机使用单线半双工 TTL 通信。现有文档没有给出足以确认 ESP32-S3 GPIO 安全直连的电气参数，本例按厂家转接板方案接线，不能直接把 GPIO17 接到舵机信号线上。

| 接点 | 连接 |
| --- | --- |
| ESP32-S3 GPIO17（UART1 TX） | UT-01 的 RX |
| ESP32-S3 GND | UT-01 GND，与舵机电源负极共地 |
| UT-01 舵机接口 | RLU-I25M 原装线，按板上 GND/V+/信号标识核对方向 |
| UT-01 电源输入 | 舵机独立电源，核对正负极及板上输入规格 |
| ESP32-S3 USB | 电脑，负责 ESP32 供电和烧录 |

本例只发送命令，不读取反馈，因此 UT-01 TX 不接 ESP32，UT-01 的 5V 也不接 ESP32。不要通过 ESP32 的 3V3/5V 引脚给舵机供电。GPIO17 是芯片编号；确认你的开发板已引出该引脚且没有占用，否则修改 `SERVO_TX_GPIO`。

首次测试只接一只舵机，卸下机械负载并留出旋转空间；第一次回中位可能有较大转动。接线时断电，接好后给舵机和 ESP32 上电。若舵机晚于 ESP32 上电，按 ESP32 RESET 重新发送初始化命令。

## 编译与烧录

在已激活 ESP-IDF 的终端、项目根目录执行：

```sh
idf.py -B build-s3 set-target esp32s3
idf.py -B build-s3 build
idf.py -B build-s3 -p /dev/cu.usbmodemXXXX flash monitor
```

将端口替换为实际设备端口（可用 `ls /dev/cu.*` 查看）。退出监视器按 Ctrl+]。CLion 原来的 `cmake-build-debug` 是 ESP32 配置，使用前需要重新配置为 ESP32-S3，不能直接使用原 ESP32 构建产物。

## 协议与排查

- UART：115200、8N1，无流控。
- 使用广播 ID 254，避免首次测试需要查询 ID；因此总线只接一只舵机。
- 写 0x1C=1 选择舵机模式，写 0x28=1 开启扭矩，再从 0x2A 写入位置和运行时间。
- 位置范围 0–4095，2048 为中位。位置和时间均为大端，校验为 ID 到最后一个参数的字节和取反。
- 本例日志仅代表命令已发送，不能证明舵机收到或到位。不会重置舵机、修改 ID 或修改波特率。
- 如果不动：先检查独立供电、共地、GPIO17→转接板 RX、插头方向及转接板工作模式。如果舵机之前改过波特率，将 `SERVO_BAUD` 改为实际值。舵机发热、卡住或电源掉压时断开舵机电源排查。

厂家资料：[型号参数](https://data.johorobot.com/index.php/uartzxdj25kg.html)、[通信协议](https://data.johorobot.com/index.php/uartzxdjxyzl.html)、[ESP32 接线参考](https://data.johorobot.com/index.php/esp32zlksdk.html)、[单线半双工与转接板说明](https://data.johorobot.com/index.php/xzpdym.html)、[UT-01 原理图](https://data.johorobot.com/index.php/zjbdsbut1zl.html)。
