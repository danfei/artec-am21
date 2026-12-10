# ARTEC AM21 串口鼠标工具

为 ARTEC AM21 机械串口鼠标恢复 Windows 95 桌面输入，并提供 DOS 和 Linux 下的诊断工具。Windows 95 程序已由用户在 **Toshiba Tecra 740CDT** 的原生 COM1 上验证可用，鼠标开关置于 **PC**。

## Windows 95

1. 关机，将 AM21 底部开关拨到 **PC**，接后部 DB9（Tecra 的 COM1，03F8h / IRQ4）。
2. 启动 Windows 95，关闭超级终端，从“开始 → 运行”启动 [AM21WIN.EXE](win95/AM21WIN.EXE)。
3. 移动鼠标并试三个按键。窗口会显示接收字节和解码帧数。最小化可继续使用，关闭窗口会释放 COM1。

如果打开 COM1 报错 5 或 32，关闭使用串口的应用。如果装过旧串口鼠标驱动，关机拔下 AM21，启动后在“控制面板 → 鼠标 → 常规 → 更改”将内置 AccuPoint 恢复为 **Standard PS/2 Port Mouse**，保留设备管理器中的 COM1，重启后再测试。可先在鼠标未连接时运行程序确认能打开端口，再关机接回。

AM21WIN 是用户态 Win32 程序，使用 1200/8N2、DTR 置位、RTS 撤销，解码 Mouse Systems 五字节帧并生成桌面移动和左、中、右键事件。使用 MinGW-w64 的 32 位交叉编译器运行 `sh win95/build.sh` 可重新构建。

## 诊断

- **DOS**：运行 `sh dos/build.sh` 构建 `dos/AM21DOS.COM`。在纯 DOS 下运行，依次比较 COM1 上 RTS=1 和 RTS=0 两轮。等出现 MOVE 再持续移动，结果的字节数以十六进制显示。程序在退出时恢复 UART 寄存器。
- **Linux**：安装 pyserial 3.5 后，执行以下命令。把设备名替换为实际枚举的串口。每次使用新的输出目录。

  ```sh
  python3 linux/am21.py --port /dev/ttyUSB0 --format 8N2 --protocol pc --lines 10 --seconds 15 --output pc-run
  python3 linux/am21.py --decode samples/middle.bin --protocol pc
  ```

[实测记录](docs/bench-notes.md)包含原生 COM1 和 USB 适配器的对照结果。
