"""공개 예제와 독립 스킬의 진입점을 보호합니다."""

import re
import unittest
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "examples/library/selection.md"
PRINCIPLE = ROOT / "examples/central/selection.md"
OKF_FIELDS = {"type", "title", "description", "applies_when"}

FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
FIELD = re.compile(r"^([\w-]+):[ \t]*(.*)$", re.MULTILINE)
LINK = re.compile(
    r"""\[[^\]\n]*\]\([ \t]*(?:<([^>\n]+)>|([^\s)]+))(?:[ \t]+["'][^\n]*?["'])?[ \t]*\)"""
)


class CheckoutTestCase(unittest.TestCase):
    def read(self, path):
        self.assertTrue(path.is_file(), f"구현 산출물 누락: {path.relative_to(ROOT)}")
        return path.read_text(encoding="utf-8-sig")

    def metadata(self, path, expected_fields):
        text = self.read(path)
        front_matter = FRONT_MATTER.match(text)
        self.assertIsNotNone(front_matter, f"문서 첫머리 메타데이터 누락: {path.name}")
        fields = FIELD.findall(front_matter[1])
        keys = [key for key, _ in fields]
        self.assertEqual(len(keys), len(set(keys)), f"중복 필드: {path.name}")
        self.assertTrue(expected_fields <= set(keys), f"필수 필드 누락: {path.name}")
        for key in expected_fields:
            self.assertRegex(
                front_matter[1],
                rf"(?m)^{key}:[ \t]*(?:[^\s#]|\n[ \t]+\S)",
                f"빈 필드: {path.name}의 {key}",
            )
        body = text[front_matter.end():]
        self.assertTrue(body.strip(), f"본문 누락: {path.name}")
        return {key: value.strip() for key, value in fields}, body

    def local_links(self, document, body):
        targets = set()
        for angle, plain in LINK.findall(body):
            raw = angle or plain
            link = urlsplit(raw)
            self.assertFalse(
                link.scheme == "file" or PureWindowsPath(raw).drive,
                f"체크아웃 밖의 로컬 파일을 참조하는 링크: {raw}",
            )
            if link.scheme or link.netloc or not link.path:
                continue
            path = unquote(link.path)
            self.assertFalse(
                PureWindowsPath(path).anchor or Path(path).anchor,
                f"상대 경로가 필요한 링크: {path}",
            )
            target = (document.parent / path).resolve()
            self.assertTrue(target.is_relative_to(ROOT), f"저장소 밖의 링크: {path}")
            self.assertTrue(target.exists(), f"깨진 상대 링크: {path}")
            targets.add(target)
        return targets


class JalKnowledgeAcceptance(CheckoutTestCase):
    def test_library_case_metadata_and_outcomes(self):
        fields, body = self.metadata(CASE, OKF_FIELDS)
        self.assertEqual(set(fields), OKF_FIELDS)
        self.assertEqual(fields["type"].strip("'\""), "Case")
        # 실제 단계와 결과의 대응은 수동 UAT에서 원래 선택과 새 선택으로 검증합니다.
        for concept in (
            r"취소|\bcancell?\w*\b",
            r"복원|복구|되돌|\brestor\w*\b",
            r"성공|정상 종료|\bsuccess\w*\b",
            r"유지|보존|남[긴는]|\b(?:keep|preserv|retain)\w*\b",
            r"재현|\breproduc\w*\b",
        ):
            with self.subTest(concept=concept):
                self.assertRegex(body.casefold(), concept)

    def test_library_case_links_to_evidence_in_checkout(self):
        _, body = self.metadata(CASE, OKF_FIELDS)
        evidence = self.local_links(CASE, body) - {CASE, PRINCIPLE}
        self.assertTrue(any(path.is_file() for path in evidence), "사례의 상대 근거 파일 누락")

    def test_central_principle_links_to_original_case(self):
        fields, body = self.metadata(PRINCIPLE, OKF_FIELDS)
        self.assertEqual(set(fields), OKF_FIELDS)
        self.assertEqual(fields["type"].strip("'\""), "Principle")
        self.assertIn(CASE, self.local_links(PRINCIPLE, body), "프로젝트 원본 사례 링크 누락")

    def test_refinement_skills_have_independent_entry_points(self):
        skills = ("long-term-refinement", "project-maintenance")
        for name, sibling in (skills, skills[::-1]):
            with self.subTest(skill=name):
                path = ROOT / "skills" / name / "SKILL.md"
                fields, body = self.metadata(path, {"name", "description"})
                self.assertEqual(fields["name"].strip("'\""), name)
                # 명시적인 호출은 검출하고, 산문으로 지시한 위임은 수동 UAT에서 확인합니다.
                invocation = (
                    rf"(?im)(?<![\w-])\${sibling}\b"
                    rf"|^[ \t]*(?:orca[ \t]+)?skills[ \t]+get[ \t]+{sibling}\b"
                )
                self.assertNotRegex(body, invocation)
                self.local_links(path, body)


if __name__ == "__main__":
    unittest.main()
