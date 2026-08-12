"""The published schema is a contract, so it is tested like one.

A schema nobody validates against is documentation with a `.json`
extension. This module closes that gap two ways, both stdlib-only:

1. **Instance validation.** The checked-in demo artifact — the one worked
   example a reader will copy — is validated against
   `schemas/context.schema.json` by a small validator covering exactly the
   keyword subset the schema uses (`$ref`, `allOf`/`anyOf`/`oneOf`,
   `if`/`then`, `type`, `enum`, `const`, `required`, `properties`,
   `additionalProperties`, `items`, string and array bounds). No third-party
   dependency is added, and the repository has no JSON Schema library.

2. **Structural equivalence.** Instance validation only sees the shapes the
   demo happens to exercise. Every serialized dataclass is therefore also
   compared field-for-field against the `$defs` entry that claims to
   describe it, and every runtime vocabulary against the enum that claims to
   publish it — so a shape the demo never produces cannot drift unnoticed.
"""

from __future__ import annotations

import json
from dataclasses import fields
import re
import unittest

from tests.fixtures import REPO_ROOT, add_runtime_to_syspath

add_runtime_to_syspath()

from humanize_common import exhibits  # noqa: E402

SKILL_ROOT = REPO_ROOT / "pr-readability-skill"
SCHEMA_PATH = SKILL_ROOT / "schemas" / "context.schema.json"
DEMO_ARTIFACT = SKILL_ROOT / "demo" / "evidence-exhibits" / "context.artifact.json"


# --- A JSON Schema subset validator -----------------------------------------


_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def _matches_type(value: object, name: str) -> bool:
    expected = _TYPES.get(name)
    if expected is None:
        return False
    if name in ("integer", "number"):
        return isinstance(value, expected) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    return isinstance(value, expected)


def _resolve(schema: dict, root: dict) -> dict:
    seen = 0
    while isinstance(schema, dict) and "$ref" in schema:
        seen += 1
        if seen > 32:
            raise ValueError("schema $ref chain is too deep to resolve")
        pointer = schema["$ref"]
        if not pointer.startswith("#/"):
            raise ValueError("only local $ref pointers are supported: {0}".format(pointer))
        target = root
        for part in pointer[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        schema = target
    return schema


SUPPORTED_KEYWORDS = frozenset(
    {
        "$comment",
        "$defs",
        "$id",
        "$ref",
        "$schema",
        "additionalProperties",
        "allOf",
        "anyOf",
        "const",
        "description",
        "else",
        "enum",
        "if",
        "items",
        "maxItems",
        "maxLength",
        "minItems",
        "minLength",
        "not",
        "oneOf",
        "pattern",
        "properties",
        "required",
        "then",
        "title",
        "type",
    }
)


def validate(schema: dict, data: object, root: dict, path: str = "$") -> list:
    """Return a list of `"<path>: <keyword>"` errors; empty means valid."""
    schema = _resolve(schema, root)
    if schema is True or schema == {}:
        return []
    if schema is False:
        return ["{0}: false".format(path)]

    # A keyword this validator does not implement is silently ignored, which
    # turns the contract test into a rubber stamp: the schema would tighten,
    # every fixture would keep passing, and nobody would learn the constraint
    # was never checked. Failing loudly on an unknown keyword is the only way
    # this test can honestly claim to enforce the schema it reads.
    unsupported = sorted(set(schema) - SUPPORTED_KEYWORDS)
    if unsupported:
        raise ValueError(
            "{0}: unsupported schema keyword(s): {1}".format(path, ", ".join(unsupported))
        )

    errors = []
    declared = schema.get("type")
    if declared is not None:
        names = declared if isinstance(declared, list) else [declared]
        if not any(_matches_type(data, name) for name in names):
            return ["{0}: type".format(path)]

    if "const" in schema and data != schema["const"]:
        errors.append("{0}: const".format(path))
    if "enum" in schema and data not in schema["enum"]:
        errors.append("{0}: enum".format(path))

    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append("{0}: minLength".format(path))
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append("{0}: maxLength".format(path))
        # `pattern` is unanchored in JSON Schema, so `search`, not `match`.
        if "pattern" in schema and not re.search(schema["pattern"], data):
            errors.append("{0}: pattern".format(path))

    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append("{0}: minItems".format(path))
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append("{0}: maxItems".format(path))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(data):
                errors.extend(
                    validate(item_schema, item, root, "{0}[{1}]".format(path, index))
                )

    if isinstance(data, dict):
        properties = schema.get("properties") or {}
        for name in schema.get("required") or ():
            if name not in data:
                errors.append("{0}.{1}: required".format(path, name))
        if schema.get("additionalProperties") is False:
            for name in data:
                if name not in properties:
                    errors.append("{0}.{1}: additionalProperties".format(path, name))
        for name, child in properties.items():
            if name in data:
                errors.extend(validate(child, data[name], root, "{0}.{1}".format(path, name)))

    for branch in schema.get("allOf") or ():
        errors.extend(validate(branch, data, root, path))
    # `not` inverts: the subschema matching is the failure. Without it every
    # exclusion the schema expresses was read as an unconditional pass.
    if "not" in schema and not validate(schema["not"], data, root, path):
        errors.append("{0}: not".format(path))
    for keyword in ("anyOf", "oneOf"):
        branches = schema.get(keyword)
        if not branches:
            continue
        matched = [
            branch for branch in branches if not validate(branch, data, root, path)
        ]
        if len(matched) != 1 and keyword == "oneOf":
            errors.append("{0}: oneOf".format(path))
        elif not matched and keyword == "anyOf":
            errors.append("{0}: anyOf".format(path))

    condition = schema.get("if")
    if condition is not None:
        branch = "then" if not validate(condition, data, root, path) else "else"
        if branch in schema:
            errors.extend(validate(schema[branch], data, root, path))

    return errors


def serialized_names(value) -> set:
    """The exact key set `selection_to_dict` produces for one dataclass."""
    return set(exhibits.selection_to_dict(value))


class SchemaSubsetValidatorTests(unittest.TestCase):
    """The validator above has to fail before it is allowed to pass anything."""

    ROOT = {
        "$defs": {"tag": {"type": "string", "enum": ["a", "b"]}},
        "type": "object",
        "additionalProperties": False,
        "required": ["tag"],
        "properties": {"tag": {"$ref": "#/$defs/tag"}},
    }

    def test_a_conforming_instance_produces_no_errors(self):
        self.assertEqual(validate(self.ROOT, {"tag": "a"}, self.ROOT), [])

    def test_a_missing_required_field_is_reported(self):
        self.assertEqual(validate(self.ROOT, {}, self.ROOT), ["$.tag: required"])

    def test_an_unknown_field_is_reported(self):
        self.assertIn(
            "$.extra: additionalProperties",
            validate(self.ROOT, {"tag": "a", "extra": 1}, self.ROOT),
        )

    def test_a_value_outside_the_enum_is_reported(self):
        self.assertIn("$.tag: enum", validate(self.ROOT, {"tag": "z"}, self.ROOT))

    def test_one_of_requires_exactly_one_matching_branch(self):
        root = {"oneOf": [{"type": "string"}, {"type": "integer"}]}
        self.assertEqual(validate(root, "text", root), [])
        self.assertEqual(validate(root, [], root), ["$: oneOf"])

    def test_not_rejects_an_instance_the_inner_schema_accepts(self):
        # The published schema uses `not` to say a v1 context may not carry
        # evidence at all. A validator that silently ignores `not` reports
        # that document as valid, which is the opposite of what it means.
        root = {"not": {"type": "string"}}
        self.assertEqual(validate(root, 7, root), [])
        self.assertEqual(validate(root, "text", root), ["$: not"])

    def test_not_composes_with_anyof_the_way_the_schema_uses_it(self):
        root = {
            "not": {
                "anyOf": [{"required": ["images"]}, {"required": ["code_excerpts"]}]
            }
        }
        self.assertEqual(validate(root, {"title": "t"}, root), [])
        self.assertEqual(validate(root, {"images": []}, root), ["$: not"])

    def test_pattern_is_enforced_on_strings(self):
        # `excerpt_sha256` is constrained by `pattern`, and a digest field
        # that accepts any string is not a constraint at all.
        root = {"type": "string", "pattern": r"\A[0-9a-f]{4}\Z"}
        self.assertEqual(validate(root, "abcd", root), [])
        self.assertEqual(validate(root, "ABCD", root), ["$: pattern"])
        self.assertEqual(validate(root, "abcde", root), ["$: pattern"])

    def test_pattern_is_ignored_for_non_strings(self):
        root = {"pattern": r"\A[0-9a-f]+\Z"}
        self.assertEqual(validate(root, 12, root), [])

    def test_an_unsupported_keyword_is_refused_rather_than_ignored(self):
        # This validator covers a deliberate subset of JSON Schema. Silently
        # skipping a keyword it does not implement would let a real
        # constraint be added to the published schema and quietly go
        # unchecked here, so an unknown keyword is an error in the test
        # suite, not a shrug.
        root = {"type": "object", "propertyNames": {"type": "string"}}
        with self.assertRaises(ValueError) as caught:
            validate(root, {}, root)
        self.assertIn("propertyNames", str(caught.exception))

    def test_every_keyword_in_the_published_schema_is_supported(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        # Reaching every branch is the point; an unsupported keyword raises.
        self.assertEqual(validate(schema, json.loads(DEMO_ARTIFACT.read_text("utf-8")), schema), [])


class DemoArtifactContractTests(unittest.TestCase):
    """The one worked example must satisfy the schema it advertises."""

    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.artifact = json.loads(DEMO_ARTIFACT.read_text(encoding="utf-8"))

    def test_demo_artifact_validates_against_the_published_schema(self):
        self.assertEqual(validate(self.schema, self.artifact, self.schema), [])

    def test_every_exhibit_collection_validates_item_by_item(self):
        package = self.artifact["evidence_exhibits"]
        defs = self.schema["$defs"]
        for key, name in (
            ("images", "image_exhibit"),
            ("code_excerpts", "code_exhibit"),
            ("omissions", "omission"),
        ):
            for index, item in enumerate(package[key]):
                with self.subTest(collection=key, index=index):
                    self.assertEqual(validate(defs[name], item, self.schema), [])

    def test_every_raw_inventory_item_validates(self):
        inventory = self.artifact["evidence_inventory"]
        defs = self.schema["$defs"]
        for key, name in (
            ("images", "raw_image"),
            ("code_excerpts", "raw_code_excerpt"),
        ):
            for index, item in enumerate(inventory[key]):
                with self.subTest(collection=key, index=index):
                    self.assertEqual(validate(defs[name], item, self.schema), [])

    def test_a_deliberately_broken_artifact_is_rejected(self):
        broken = json.loads(json.dumps(self.artifact))
        broken["evidence_exhibits"]["omissions"][0]["reason"] = "not_a_reason"
        self.assertTrue(validate(self.schema, broken, self.schema))


class SchemaShapeEquivalenceTests(unittest.TestCase):
    """Each `$defs` entry must describe the dataclass it claims to describe."""

    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.defs = cls.schema["$defs"]

    def assert_shape(self, name, dataclass_type, *, extra=()):
        expected = {field.name for field in fields(dataclass_type)} | set(extra)
        definition = self.defs[name]
        self.assertEqual(set(definition["properties"]), expected, name)
        self.assertEqual(set(definition["required"]), expected, name)
        self.assertIs(definition["additionalProperties"], False, name)

    def test_image_exhibit_matches_its_dataclass(self):
        self.assert_shape("image_exhibit", exhibits.ImageExhibit)

    def test_code_exhibit_matches_its_dataclass(self):
        self.assert_shape("code_exhibit", exhibits.CodeExcerptExhibit)

    def test_omission_matches_its_dataclass(self):
        self.assert_shape("omission", exhibits.ExhibitOmission)

    def test_raw_image_evidence_matches_its_dataclass(self):
        self.assert_shape("raw_image", exhibits.RawImageEvidence)

    def test_raw_code_excerpt_matches_its_dataclass(self):
        self.assert_shape("raw_code_excerpt", exhibits.RawCodeEvidence)

    def test_image_candidate_matches_its_serialized_shape(self):
        self.assert_shape("image_candidate", exhibits.ImageCandidate)

    def test_code_candidate_publishes_a_digest_instead_of_the_excerpt(self):
        expected = {
            field.name for field in fields(exhibits.CodeExcerptCandidate)
        } - {"excerpt"} | {"excerpt_sha256"}
        definition = self.defs["code_candidate"]
        self.assertEqual(set(definition["properties"]), expected)
        self.assertEqual(set(definition["required"]), expected)
        self.assertNotIn("excerpt", definition["properties"])


class SchemaVocabularyTests(unittest.TestCase):
    """Each published enum must be the runtime vocabulary, not a near-miss of it."""

    @classmethod
    def setUpClass(cls):
        cls.defs = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]

    def test_availability_enum_matches_the_runtime(self):
        self.assertEqual(
            sorted(self.defs["availability"]["enum"]), sorted(exhibits.AVAILABILITY_STATES)
        )

    def test_materiality_enum_matches_the_runtime(self):
        self.assertEqual(
            sorted(self.defs["materiality"]["enum"]), sorted(exhibits.MATERIALITY_STATES)
        )

    def test_privacy_state_enum_matches_the_runtime(self):
        self.assertEqual(
            sorted(self.defs["privacy_state"]["enum"]), sorted(exhibits.PRIVACY_STATES)
        )

    def test_omission_reason_enum_matches_the_runtime(self):
        self.assertEqual(
            sorted(self.defs["omission"]["properties"]["reason"]["enum"]),
            sorted(exhibits.OMISSION_REASONS),
        )

    def test_delivery_status_enum_matches_the_runtime(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        package = schema["properties"]["evidence_exhibits"]
        self.assertEqual(
            sorted(package["properties"]["delivery_status"]["enum"]),
            sorted(exhibits.DELIVERY_STATES),
        )

    def test_attestation_authority_allows_every_runtime_value(self):
        authority = self.defs["privacy_attestation"]["properties"]["authority"]
        self.assertEqual(
            sorted(value or "" for value in authority["enum"]),
            sorted(value or "" for value in exhibits._ATTESTATION_AUTHORITY_VALUES),
        )
        self.assertIn(None, authority["enum"])


if __name__ == "__main__":
    unittest.main()
