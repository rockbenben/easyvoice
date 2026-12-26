"""Run under the target interpreter, without relying on the user's site packages."""
import sys
from pathlib import Path


def check(root):
    sys.path.insert(0, str(root))
    import chardet
    from app.subtitle.parser import decode_subtitle_bytes

    pin = f"chardet=={chardet.__version__}"
    if pin not in (root / "requirements.txt").read_text(encoding="utf8").splitlines():
        raise RuntimeError(f"Unexpected {pin} in {chardet.__file__}")
    if not Path(chardet.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError(f"External chardet: {chardet.__file__}")
    for encoding, text in (
        ("gbk", "甲：你好世界，这是中文字幕编码自动转换测试。"),
        ("cp1252", "C’est un été magnifique en Italie, près de Crémone. Très bien…"),
    ):
        sample = f"1\n00:00:01,000 --> 00:00:03,000\n{text}\n\n" * 6
        if decode_subtitle_bytes(sample.encode(encoding)) != sample:
            raise RuntimeError(f"Broken {encoding} subtitle decoding")
    ambiguous = "1\n00:00:00,000 --> 00:00:02,000\n甲：你好\n\n2\n00:00:02,000 --> 00:00:04,000\n乙：欢迎\n"
    try:
        decoded = decode_subtitle_bytes((ambiguous * 8).encode("gbk"))
    except UnicodeError:
        pass  # A prompt to convert to UTF-8 is safer than silent corruption.
    else:
        if decoded != ambiguous * 8:
            raise RuntimeError("Short GBK dialogue was corrupted")
    print(f"Subtitle decoding verified with {pin} at {chardet.__file__}")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
