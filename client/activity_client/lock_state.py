import ctypes
import os


def workstation_locked() -> bool:
    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    # The secure Winlogon desktop is active while the workstation is locked.
    handle = user32.OpenInputDesktop(0, False, 0x0100)
    if not handle:
        return True
    try:
        needed = ctypes.c_ulong()
        user32.GetUserObjectInformationW(handle, 2, None, 0, ctypes.byref(needed))
        buffer = ctypes.create_unicode_buffer(max(needed.value // 2, 64))
        if not user32.GetUserObjectInformationW(handle, 2, buffer, ctypes.sizeof(buffer), ctypes.byref(needed)):
            return True
        return buffer.value.lower() != "default"
    finally:
        user32.CloseDesktop(handle)
