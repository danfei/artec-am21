#define WIN32_LEAN_AND_MEAN
#define WINVER 0x0400
#include <windows.h>
#include "mousesys.h"

static HANDLE port = INVALID_HANDLE_VALUE;
static MouseDecoder decoder;
static unsigned int pressed;
static DWORD bytes_received, frames_received, error_polls, error_mask;
static const char window_class[] = "Am21MouseWindow";

static void buttons_and_motion(unsigned int down, int dx, int dy)
{
    DWORD flags = dx || dy ? MOUSEEVENTF_MOVE : 0;
    unsigned int changed = down ^ pressed;
    if (changed & 4)
        flags |= (down & 4) ? MOUSEEVENTF_LEFTDOWN : MOUSEEVENTF_LEFTUP;
    if (changed & 2)
        flags |= (down & 2) ? MOUSEEVENTF_MIDDLEDOWN : MOUSEEVENTF_MIDDLEUP;
    if (changed & 1)
        flags |= (down & 1) ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_RIGHTUP;
    if (flags)
        mouse_event(flags, (DWORD)dx, (DWORD)dy, 0, 0);
    pressed = down;
}

static void stop_port(void)
{
    buttons_and_motion(0, 0, 0);
    if (port != INVALID_HANDLE_VALUE) {
        EscapeCommFunction(port, CLRRTS);
        EscapeCommFunction(port, CLRDTR);
        CloseHandle(port);
        port = INVALID_HANDLE_VALUE;
    }
}

static void fail(HWND owner, const char *operation, DWORD error)
{
    char message[384];
    wsprintfA(message, "%s failed (Win32 error %lu).\r\n\r\n"
              "If COM1 is busy, close HyperTerminal and disable the old "
              "COM1 serial mouse in Device Manager. Keep the COM1 port enabled.",
              operation, (unsigned long)error);
    MessageBoxA(owner, message, "ARTEC AM21", MB_OK | MB_ICONERROR);
}

static const char *start_port(void)
{
    DCB dcb;
    COMMTIMEOUTS timeouts;
    port = CreateFileA("COM1", GENERIC_READ | GENERIC_WRITE, 0, NULL,
                       OPEN_EXISTING, 0, NULL);
    if (port == INVALID_HANDLE_VALUE)
        return "Open COM1";
    dcb.DCBlength = sizeof(dcb);
    if (!GetCommState(port, &dcb))
        return "GetCommState";
    dcb.BaudRate = 1200;
    dcb.ByteSize = 8;
    dcb.Parity = NOPARITY;
    dcb.StopBits = TWOSTOPBITS;
    dcb.fBinary = TRUE;
    dcb.fParity = FALSE;
    dcb.fOutxCtsFlow = FALSE;
    dcb.fOutxDsrFlow = FALSE;
    dcb.fDtrControl = DTR_CONTROL_ENABLE;
    dcb.fDsrSensitivity = FALSE;
    dcb.fTXContinueOnXoff = TRUE;
    dcb.fOutX = FALSE;
    dcb.fInX = FALSE;
    dcb.fErrorChar = FALSE;
    dcb.fNull = FALSE;
    dcb.fRtsControl = RTS_CONTROL_DISABLE;
    dcb.fAbortOnError = FALSE;
    if (!SetCommState(port, &dcb))
        return "SetCommState (1200/8N2)";
    if (!EscapeCommFunction(port, SETDTR))
        return "Assert DTR";
    if (!EscapeCommFunction(port, CLRRTS))
        return "Clear RTS";

    timeouts.ReadIntervalTimeout = MAXDWORD;
    timeouts.ReadTotalTimeoutMultiplier = 0;
    timeouts.ReadTotalTimeoutConstant = 0;
    timeouts.WriteTotalTimeoutMultiplier = 0;
    timeouts.WriteTotalTimeoutConstant = 0;
    if (!SetCommTimeouts(port, &timeouts))
        return "SetCommTimeouts";
    Sleep(1000);
    if (!PurgeComm(port, PURGE_RXCLEAR))
        return "PurgeComm";
    return NULL;
}

static const char *read_port(void)
{
    unsigned char data[256];
    DWORD errors, count, i, to_read;
    COMSTAT status;
    MouseFrame frame;

    if (!ClearCommError(port, &errors, &status))
        return "ClearCommError";
    if (errors) {
        ++error_polls;
        error_mask |= errors;
        decoder.length = 0;
        buttons_and_motion(0, 0, 0);
        if (!PurgeComm(port, PURGE_RXCLEAR))
            return "PurgeComm after receive error";
        return NULL;
    }
    if (status.cbInQue == 0)
        return NULL;
    to_read = status.cbInQue < sizeof(data) ? status.cbInQue : sizeof(data);
    if (!ReadFile(port, data, to_read, &count, NULL))
        return "Read COM1";
    bytes_received += count;
    for (i = 0; i < count; ++i) {
        if (mouse_decode(&decoder, data[i], &frame)) {
            ++frames_received;
            buttons_and_motion(frame.down, frame.dx, frame.dy);
        }
    }
    return NULL;
}

static LRESULT CALLBACK window_proc(HWND window, UINT message,
                                    WPARAM wparam, LPARAM lparam)
{
    static DWORD last_refresh;
    if (message == WM_TIMER && wparam == 1) {
        const char *problem = read_port();
        DWORD now;
        if (problem) {
            DWORD error = GetLastError();
            KillTimer(window, 1);
            stop_port();
            fail(window, problem, error);
            DestroyWindow(window);
            return 0;
        }
        now = GetTickCount();
        if (now - last_refresh >= 250) {
            last_refresh = now;
            InvalidateRect(window, NULL, TRUE);
        }
        return 0;
    }
    if (message == WM_PAINT) {
        PAINTSTRUCT paint;
        RECT bounds;
        char status[320];
        HDC dc = BeginPaint(window, &paint);
        GetClientRect(window, &bounds);
        bounds.left += 12;
        bounds.top += 10;
        wsprintfA(status,
                  "COM1   1200/8N2   DTR=1  RTS=0\r\n"
                  "Mouse switch: PC. Minimize to keep it running.\r\n\r\n"
                  "Bytes: %lu   Frames: %lu\r\n"
                  "Error polls: %lu   Error flags: 0x%lX\r\n"
                  "Buttons: left %s   middle %s   right %s\r\n\r\n"
                  "Close this window to release COM1.",
                  (unsigned long)bytes_received, (unsigned long)frames_received,
                  (unsigned long)error_polls, (unsigned long)error_mask,
                  (pressed & 4) ? "down" : "up",
                  (pressed & 2) ? "down" : "up",
                  (pressed & 1) ? "down" : "up");
        DrawTextA(dc, status, -1, &bounds, DT_LEFT | DT_NOPREFIX);
        EndPaint(window, &paint);
        return 0;
    }
    if (message == WM_DESTROY) {
        KillTimer(window, 1);
        stop_port();
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcA(window, message, wparam, lparam);
}

__attribute__((noreturn)) void WINAPI start(void)
{
    WNDCLASSA cls;
    MSG message;
    HWND window;
    HINSTANCE instance = GetModuleHandleA(NULL);
    const char *problem = start_port();
    int result;
    if (problem) {
        DWORD error = GetLastError();
        stop_port();
        fail(NULL, problem, error);
        ExitProcess(1);
    }

    cls.style = 0;
    cls.lpfnWndProc = window_proc;
    cls.cbClsExtra = 0;
    cls.cbWndExtra = 0;
    cls.hInstance = instance;
    cls.hIcon = NULL;
    cls.hCursor = LoadCursorA(NULL, MAKEINTRESOURCEA(32512));
    cls.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    cls.lpszMenuName = NULL;
    cls.lpszClassName = window_class;
    if (!RegisterClassA(&cls)) {
        fail(NULL, "Register window class", GetLastError());
        stop_port();
        ExitProcess(1);
    }
    window = CreateWindowExA(0, window_class, "ARTEC AM21 - Serial Mouse",
                             WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                             CW_USEDEFAULT, CW_USEDEFAULT, 430, 200, NULL, NULL,
                             instance, NULL);
    if (window == NULL || SetTimer(window, 1, 20, NULL) == 0) {
        fail(window, "Create window or receive timer", GetLastError());
        stop_port();
        ExitProcess(1);
    }
    ShowWindow(window, SW_SHOWNORMAL);
    while ((result = GetMessageA(&message, NULL, 0, 0)) > 0) {
        TranslateMessage(&message);
        DispatchMessageA(&message);
    }
    stop_port();
    ExitProcess(result < 0 ? 1 : 0);
}
