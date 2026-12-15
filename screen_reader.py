from PIL import ImageGrab


async def read_screen():
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Install an OCR language in Windows language settings.")
    image = ImageGrab.grab().convert("RGBA")
    image.thumbnail((OcrEngine.max_image_dimension, OcrEngine.max_image_dimension))
    bitmap = SoftwareBitmap(BitmapPixelFormat.BGRA8, image.width, image.height)
    writer = DataWriter()
    try:
        writer.write_bytes(image.tobytes("raw", "BGRA"))
        bitmap.copy_from_buffer(writer.detach_buffer())
        result = await engine.recognize_async(bitmap)
        return "\n".join(line.text for line in result.lines)
    finally:
        bitmap.close()
        writer.close()


def clipboard_text():
    import win32clipboard

    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        return ""
    finally:
        win32clipboard.CloseClipboard()
