"""Trigger-disambiguation tests for the humanize skill family.

Five skills whose descriptions overlap get picked wrongly. Each skill must
name its reader, and each must point at its siblings for the cases it does
not own.
"""

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILLS_ROOT = REPO_ROOT / ".github" / "skills"

SKILL_NAMES = (
    "humanize-comment",
    "humanize-explanation",
    "humanize-issue",
    "humanize-pr",
    "humanize-review",
)

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


def frontmatter_description(name):
    """Return the description field from a skill's YAML frontmatter."""

    text = (SKILLS_ROOT / name / "SKILL.md").read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    if match is None:
        raise AssertionError("{}: no frontmatter".format(name))
    for line in match.group(1).splitlines():
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip()
    raise AssertionError("{}: no description".format(name))


class TriggerDisambiguationTests(unittest.TestCase):
    def test_all_five_skills_are_present(self):
        for name in SKILL_NAMES:
            self.assertTrue((SKILLS_ROOT / name / "SKILL.md").is_file(), name)

    def test_every_description_starts_with_use_when(self):
        for name in SKILL_NAMES:
            self.assertTrue(
                frontmatter_description(name).startswith("Use when"),
                name,
            )

    def test_descriptions_are_distinct(self):
        seen = [frontmatter_description(name) for name in SKILL_NAMES]
        self.assertEqual(len(seen), len(set(seen)))

    def test_new_skills_point_at_their_siblings(self):
        for name in ("humanize-comment", "humanize-explanation", "humanize-review"):
            text = (SKILLS_ROOT / name / "SKILL.md").read_text(encoding="utf-8")
            for sibling in SKILL_NAMES:
                if sibling == name:
                    continue
                self.assertIn(sibling, text, "{} omits {}".format(name, sibling))

    def test_comment_defers_issue_body_rewrites_to_issue_skill(self):
        text = (SKILLS_ROOT / "humanize-comment" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("humanize-issue", text)
        self.assertIn("issue body", text.lower())

    def test_review_defers_pr_description_to_pr_skill(self):
        text = (SKILLS_ROOT / "humanize-review" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("humanize-pr", text)
        self.assertIn("pull-request description", text.lower())

    def test_explanation_defers_tracked_work_to_issue_skill(self):
        text = (SKILLS_ROOT / "humanize-explanation" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("humanize-issue", text)
        self.assertIn("tracked issue", text.lower())

    def test_readme_lists_every_skill(self):
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        for name in SKILL_NAMES:
            self.assertIn(name, readme, name)

    def test_readme_names_a_distinct_reader_and_job_for_every_skill(self):
        """A name-only list does not stop a wrong pick.

        The inventory has to say who each skill is written for and what job it
        does, and no two rows may claim the same reader-and-job pair.
        """
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        rows = {}
        for line in readme.splitlines():
            if not line.startswith("| `humanize-"):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) < 3:
                continue
            rows[cells[0].strip("`")] = (cells[1], cells[2])
        self.assertEqual(sorted(rows), sorted(SKILL_NAMES))
        for name, (reader, job) in rows.items():
            with self.subTest(skill=name):
                self.assertTrue(reader)
                self.assertTrue(job)
        self.assertEqual(len(set(rows.values())), len(SKILL_NAMES))

    def test_the_skill_readme_also_lists_every_skill(self):
        """The package README is the other door people come in through."""

        readme = (
            REPO_ROOT / "pr-readability-skill" / "README.md"
        ).read_text(encoding="utf-8")
        for name in SKILL_NAMES:
            self.assertIn(name, readme, name)

    def test_the_inventory_does_not_claim_the_siblings_are_benchmarked(self):
        """No stored benchmark result describes the three sibling skills."""

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("never been benchmarked", readme.lower())


class DescriptionAgreesWithBodyTests(unittest.TestCase):
    """A skill's frontmatter is the only thing read at selection time.

    Copilot picks a skill from the description alone. If the description
    excludes a case the body then claims, the wrong skill loads and the body
    is never consulted.
    """

    def test_comment_description_does_not_exclude_what_its_body_claims(self):
        """The body routes a single review-thread reply here, so the
        description must not push that case away.

        Checking that the phrase is merely absent is not enough: it has to
        appear on the inclusive side of the em dash, before the "not for ..."
        exclusions begin.
        """
        description = frontmatter_description("humanize-comment")
        body = (SKILLS_ROOT / "humanize-comment" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("stays here", body)
        included, _, excluded = description.partition("\u2014")
        self.assertIn("file/line review comment", included)
        self.assertNotIn("file/line review comment", excluded)

    def test_comment_description_covers_replying_in_a_review_thread(self):
        description = frontmatter_description("humanize-comment").lower()
        self.assertIn("review", description)
        self.assertIn("thread", description)

    def test_comment_still_defers_writing_a_whole_review(self):
        description = frontmatter_description("humanize-comment").lower()
        self.assertIn("humanize-review", description)

if __name__ == "__main__":
    unittest.main()
