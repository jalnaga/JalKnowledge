"""합성 미디어 지도에서 실제 픽셀과 PCM 표본까지 검증한다."""

import math
import re
import struct
import unittest
import wave
import zlib
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote, urlsplit

from test_acceptance import FIELD, FRONT_MATTER, OKF_FIELDS, ROOT


SOURCE = ROOT / "examples/media"
MAP = SOURCE / "README.md"
DESTINATION = r"(?:<([^>\n]+)>|([^\s)]+))"
TITLE = r"(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^\n)]*\)))?"
DEFINITION = re.compile(rf"(?m)^ {{0,3}}\[([^\]\n]+)\]:[ \t]*{DESTINATION}{TITLE}[ \t]*$")
LINK = re.compile(
    rf"(!?)\[([^\]\n]+)\](?:\([ \t]*{DESTINATION}{TITLE}[ \t]*\)|\[([^\]\n]*)\])?"
)
NON_RENDERED = re.compile(r"(?ms)^[ \t]*(?:`{3,}|~{3,}).*?^[ \t]*(?:`{3,}|~{3,})[^\n]*|<!--.*?-->")
HEADING = re.compile(r"(?m)^ {0,3}(#{1,6})[ \t]+(.+)$")
COUNTER = re.compile(r"반례|대조|예외|counterexample|negative control", re.IGNORECASE)
COORDINATE = re.compile(r"\(\s*(\d+)\s*,\s*(\d+)\s*\)")
RGB = re.compile(r"\bRGB\s*\(\s*128\s*,\s*2\s*,\s*10\s*\)|#80020a\b", re.IGNORECASE)
INTERVAL = re.compile(r"(?<![\d.:])(\d+(?:\.\d+)?)\s*(?:초\s*)?[~～–—-]\s*(\d+(?:\.\d+)?)\s*(?:초|s\b)")


def reference_key(label):
    return " ".join(label.casefold().split())


class MediaAcceptance(unittest.TestCase):
    def read(self, path):
        self.assertTrue(path.is_file(), f"합성 미디어 산출물 누락 · {path.relative_to(ROOT)}")
        text = path.read_text(encoding="utf-8-sig")
        return NON_RENDERED.sub(lambda match: "\n" * match[0].count("\n"), text)

    def links(self, document, text, boundary, *, source_only=True):
        definitions = {
            reference_key(label): angle or plain
            for label, angle, plain in DEFINITION.findall(text)
        }
        for match in LINK.finditer(DEFINITION.sub(lambda match: " " * len(match[0]), text)):
            image, label, angle, plain, reference = match.groups()
            raw = angle or plain or definitions.get(reference_key(reference or label))
            if raw is None:
                self.assertIsNone(reference, f"정의가 없는 참조 · {match[0]}")
                continue
            url = urlsplit(raw)
            if not source_only and (url.scheme in {"http", "https", "mailto"} or url.netloc):
                continue
            path = unquote(url.path)
            self.assertFalse(url.scheme or url.netloc or PureWindowsPath(path).anchor or Path(path).anchor,
                             f"상대 링크가 필요합니다 · {raw}")
            if not path:
                continue
            target = (document.parent / path).resolve()
            self.assertTrue(target.is_relative_to(boundary), f"출처 밖의 링크 · {raw}")
            self.assertTrue(target.exists(), f"깨진 상대 링크 · {raw}")
            yield match.start(), target, label, bool(image), not (angle or plain)

    def cases(self):
        guide = self.read(MAP)
        paths = {target for _, target, _, _, _ in self.links(MAP, guide, SOURCE)
                 if target.suffix.lower() == ".md" and target != MAP}
        self.assertEqual(len(paths), 2, "지도에서 상대 링크로 두 사례를 열 수 있어야 합니다.")
        cases = {}
        for path in sorted(paths):
            text = self.read(path)
            front = FRONT_MATTER.match(text)
            self.assertIsNotNone(front, f"OKF 메타데이터 누락 · {path.name}")
            fields = FIELD.findall(front[1])
            self.assertCountEqual([key for key, _ in fields], OKF_FIELDS)
            self.assertEqual(dict(fields)["type"].strip(" '\""), "Case")
            for key in OKF_FIELDS:
                self.assertRegex(front[1], rf"(?m)^{key}:[ \t]*(?:[^\s#]|\n[ \t]+\S)")
            body = text[front.end():]
            media = list(self.links(path, body, SOURCE))
            kinds = {target.suffix.lower() for _, target, _, _, _ in media} & {".png", ".wav"}
            self.assertEqual(len(kinds), 1, f"이미지 또는 음성 한 종류의 근거가 필요합니다 · {path.name}")
            kind = kinds.pop()
            self.assertNotIn(kind, cases)
            cases[kind] = (front[1], body, media)
        return guide, cases

    def test_root_readme_links_to_media_map(self):
        readme = ROOT / "README.md"
        targets = {target for _, target, _, _, _ in self.links(readme, self.read(readme), ROOT, source_only=False)}
        self.assertIn(MAP, targets, "저장소 README에서 미디어 지도를 열 수 있어야 합니다.")

    def test_media_map_reaches_two_same_source_okf_cases(self):
        _, cases = self.cases()
        self.assertEqual(set(cases), {".png", ".wav"})

    def test_image_alt_and_documented_pixel(self):
        guide, cases = self.cases()
        fields, body, links = cases[".png"]
        images = {(target, label) for _, target, label, image, _ in links
                  if image and target.suffix.lower() == ".png"}
        self.assertEqual(len(images), 1, "이미지와 대체 텍스트가 필요합니다.")
        path, alt = images.pop()
        self.assertIn(path.name, guide)
        coordinates = set(COORDINATE.findall(body)) & set(COORDINATE.findall(guide))
        self.assertEqual(len(coordinates), 1, "지도와 사례에 같은 측정 좌표 (x, y)를 기록해야 합니다.")
        x, y = map(int, coordinates.pop())
        self.assertRegex(body, RGB)
        self.assertNotRegex(fields + "\n" + alt, RGB)

        searchable = [guide, fields, body, cases[".wav"][0], cases[".wav"][1]]
        searchable[2] = body.replace(f"![{alt}]", "![ ]")
        other_words = set(re.findall(r"[\w-]{3,}", "\n".join(searchable).casefold()))
        alt_words = set(re.findall(r"[\w-]{3,}", alt.casefold())) - set(re.findall(r"[\w-]{3,}", path.stem.casefold()))
        self.assertTrue(alt_words - other_words, "이미지 대체 텍스트에만 있는 발견 단서가 필요합니다.")
        self.assertEqual(self.png_pixel(path, x, y), (128, 2, 10))

    def png_pixel(self, path, x, y):
        """예제의 sRGB PNG에서 행 필터를 복원하고 지정한 픽셀을 읽는다."""
        with path.open("rb") as png:
            self.assertEqual(png.read(8), b"\x89PNG\r\n\x1a\n")
            chunks = {}
            while header := png.read(8):
                length, kind = struct.unpack(">I4s", header)
                data = png.read(length)
                self.assertEqual(png.read(4), struct.pack(">I", zlib.crc32(kind + data)))
                chunks.setdefault(kind, []).append(data)
                if kind == b"IEND":
                    break
        self.assertIn(b"IEND", chunks)
        self.assertIn(b"sRGB", chunks, "PNG에 sRGB 색 공간을 명시해야 합니다.")
        width, height, bits, color, compression, filtering, interlace = struct.unpack(
            ">IIBBBBB", chunks[b"IHDR"][0]
        )
        self.assertEqual((bits, compression, filtering, interlace), (8, 0, 0, 0))
        self.assertIn(color, (2, 6), "8비트 RGB 또는 RGBA 예제가 필요합니다.")
        self.assertTrue(0 <= x < width and 0 <= y < height, "측정 좌표가 이미지 밖에 있습니다.")
        channels = 3 if color == 2 else 4
        row_size = width * channels + 1
        raw = zlib.decompress(b"".join(chunks[b"IDAT"]))
        self.assertEqual(len(raw), height * row_size)
        previous = bytearray(row_size - 1)
        for offset in range(0, (y + 1) * row_size, row_size):
            filter_type = raw[offset]
            self.assertIn(filter_type, range(5))
            row = bytearray(raw[offset + 1:offset + row_size])
            for index, value in enumerate(row):
                left = row[index - channels] if index >= channels else 0
                up = previous[index]
                upper_left = previous[index - channels] if index >= channels else 0
                estimate = left + up - upper_left
                paeth = min((left, up, upper_left), key=lambda sample: abs(estimate - sample))
                predictor = (0, left, up, (left + up) // 2, paeth)[filter_type]
                row[index] = (value + predictor) % 256
            previous = row
        return tuple(previous[x * channels:x * channels + 3])

    def test_wav_observation_and_reference_linked_counterexample(self):
        guide, cases = self.cases()
        _, body, links = cases[".wav"]
        headings = list(HEADING.finditer(body))
        counter_headings = [heading for heading in headings if COUNTER.search(heading[2])]
        self.assertEqual(len(counter_headings), 1, "WAV 사례에 별도 반례 소제목이 필요합니다.")
        counter = counter_headings[0]
        end = next((heading.start() for heading in headings
                    if heading.start() > counter.start() and len(heading[1]) <= len(counter[1])), len(body))
        evidence = {path for position, path, _, _, reference in links
                    if counter.end() <= position < end and reference and path.suffix.lower() == ".wav"}
        self.assertEqual(len(evidence), 1, "반례에서 참조형 링크로 WAV 원본을 열 수 있어야 합니다.")
        path = evidence.pop()
        self.assertIn(path.name, guide)
        self.assertTrue(any(target == path and not counter.start() <= position < end
                            for position, target, _, _, _ in links), "관찰 구간에도 같은 원본 링크가 필요합니다.")

        def ranges(text):
            return {(float(start), float(stop)) for start, stop in INTERVAL.findall(text)}

        control = ranges(body[counter.end():end])
        observed = ranges(body[:counter.start()] + "\n" + body[end:]) - control
        self.assertEqual(len(control), 1, "반례 구간을 초 단위 범위로 기록해야 합니다.")
        self.assertEqual(len(observed), 1, "관찰 구간을 초 단위 범위로 기록해야 합니다.")
        self.assertTrue((control | observed) <= ranges(guide), "지도에도 두 구간을 기록해야 합니다.")
        control_start, control_end = control.pop()
        observed_start, observed_end = observed.pop()
        self.assertTrue(control_end <= observed_start or observed_end <= control_start, "두 구간이 겹칩니다.")
        with wave.open(str(path), "rb") as wav:
            self.assertEqual(wav.getsampwidth(), 2, "16비트 PCM WAV가 필요합니다.")
            signal = self.wav_rms(wav, observed_start, observed_end)
            quiet = self.wav_rms(wav, control_start, control_end)
        self.assertGreater(signal, 0, "관찰 구간에서 신호가 측정되어야 합니다.")
        self.assertLess(quiet, signal, "대조 구간은 관찰 구간보다 조용해야 합니다.")

    def wav_rms(self, wav, start, end):
        rate = wav.getframerate()
        first, last = round(start * rate), round(end * rate)
        self.assertTrue(0 <= first < last <= wav.getnframes(), "기록한 구간이 WAV 재생 범위 밖에 있습니다.")
        wav.setpos(first)
        data = wav.readframes(last - first)
        self.assertEqual(len(data), (last - first) * wav.getnchannels() * wav.getsampwidth())
        return math.sqrt(sum(sample * sample for (sample,) in struct.iter_unpack("<h", data)) / (len(data) // 2))
