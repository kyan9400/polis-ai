"""Изолированная проверка структуры. Содержимое не выводится в журнал."""

import io
import sys
import warnings


def inspect(data: bytes, mime: str) -> int:
    if mime == "application/pdf":
        from pypdf import PdfReader
        from pypdf.generic import IndirectObject

        if not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
            raise ValueError
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 30:
            raise ValueError
        forbidden = {
            "/JS",
            "/JavaScript",
            "/OpenAction",
            "/AA",
            "/Launch",
            "/RichMedia",
            "/EmbeddedFiles",
            "/EmbeddedFile",
            "/XFA",
            "/AcroForm",
            "/SubmitForm",
            "/ImportData",
            "/Filespec",
            "/GoToR",
        }
        stack: list[object] = [reader.trailer]
        seen = set()
        steps = 0
        while stack:
            steps += 1
            if steps > 100000:
                raise ValueError
            item = stack.pop()
            if isinstance(item, IndirectObject):
                key = (item.idnum, item.generation)
                if key in seen:
                    continue
                seen.add(key)
                stack.append(item.get_object())
            elif isinstance(item, dict):
                if forbidden.intersection(item.keys()):
                    raise ValueError
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str) and item in forbidden:
                raise ValueError
        return len(reader.pages)
    from PIL import Image

    formats = {"image/png": "PNG", "image/jpeg": "JPEG"}
    if mime not in formats or not data.endswith(
        b"IEND\xaeB\x60\x82" if mime == "image/png" else b"\xff\xd9"
    ):
        raise ValueError
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with Image.open(io.BytesIO(data), formats=[formats[mime]]) as im:
            if im.width * im.height > 24000000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError
            im.verify()
        with Image.open(io.BytesIO(data), formats=[formats[mime]]) as im:
            im.load()
    return 1


if __name__ == "__main__":
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
        resource.setrlimit(resource.RLIMIT_AS, (320 * 1024**2, 320 * 1024**2))
    try:
        print(inspect(sys.stdin.buffer.read(20000001), sys.argv[1]))
    except Exception:
        sys.exit(1)
