"""One corpus, two scanners, one verdict.

Two independent surfaces decide whether a draft may carry a credential:

* `humanize_common.humanize_runtime` scans *before storage*, so a protected
  literal never reaches `bundle.json`, a candidate, or an exhibit.
* `scripts/validate_draft.py` scans the finished files, and is the last gate
  before a human publishes them.

Both are supposed to mean the same thing by "this is a credential". Nothing
made them agree, and they had drifted in both directions at once: the runtime
blocked an ordinary Ruby `authorization: nil` keyword argument while missing
the same header written as a JSON key, a bracketed hash key, or a Go
`Header.Set` call; the validator knew about six AWS key-ID prefixes the
runtime did not, and the runtime knew about private-key forms the validator
did not.

This module is the contract that keeps them aligned. Every case is pushed
through both surfaces and both must return the same verdict, so a future
change to one that is not mirrored in the other fails here rather than in
production. It deliberately does not assert *which* category fired — the two
surfaces use different category vocabularies, and pinning them together would
freeze an implementation detail instead of the shared meaning.

Every credential in this file is synthetic and built from repeated characters
at import time, so no test fixture is ever a real secret.
"""

from __future__ import annotations

import unittest

from tests.fixtures import add_runtime_to_syspath, add_scripts_to_syspath

add_runtime_to_syspath()
add_scripts_to_syspath()

import validate_draft  # noqa: E402
from humanize_common import humanize_runtime  # noqa: E402


# Synthetic, structurally credential-shaped, and not a real secret.
TOKEN = "Aa1" + ("Zz9" * 7)
BASE64ISH = ("QWJj" * 6) + "=="
POLICY = validate_draft.Policy(
    policy_version=1,
    forbidden_names=(),
    identifier_labels=(),
    max_file_bytes=1 << 20,
)

# (label, text, must_block)
AUTHORIZATION_CASES = (
    # --- Ordinary source that merely uses the word ------------------------
    # A Ruby keyword argument defaulting to nil is the single most common
    # false positive: `authorization` followed by a colon is a hash key, not
    # a header, and blocking it makes the scanner unusable on Ruby.
    ("ruby_keyword_nil", "def call(authorization: nil)", False),
    ("ruby_hash_nil", "authorization: nil", False),
    ("ruby_symbol_value", "authorization: :bearer", False),
    ("ruby_method_call", "authorization: request.authorization", False),
    ("prose_sentence", "See the authorization: header docs for details.", False),
    ("empty_value", "authorization:", False),
    # A dotted reference forwards a credential; it does not contain one, and
    # it stays a reference however long the chain grows.
    (
        "long_forwarded_reference",
        "authorization: incoming.request.headers.authorization",
        False,
    ),
    # ...but a bare alphabetic run that long is not an English word, and a
    # scheme-less opaque token is exactly how a raw credential gets pasted.
    ("bare_long_alpha_token", "Authorization: " + ("AbCdEfGh" * 3), True),
    # --- Credential-shaped headers, in the shapes real code writes them ---
    ("plain_bearer", "Authorization: Bearer {0}".format(TOKEN), True),
    ("plain_basic", "Authorization: Basic {0}".format(BASE64ISH), True),
    ("plain_token_scheme", "Authorization: Token {0}".format(TOKEN), True),
    ("lowercase_header", "authorization: bearer {0}".format(TOKEN), True),
    (
        "digest_multi_part",
        'Authorization: Digest username="u", realm="r", nonce="{0}"'.format(TOKEN),
        True,
    ),
    (
        "digest_unquoted_multi_part",
        "Authorization: Digest username=u realm=r response={0}".format(TOKEN),
        True,
    ),
    ("json_quoted_key", '{{"Authorization": "Bearer {0}"}}'.format(TOKEN), True),
    (
        "bracket_single_quoted_key",
        "headers['Authorization'] = 'Bearer {0}'".format(TOKEN),
        True,
    ),
    (
        "backtick_value",
        "headers[`Authorization`] = `Bearer {0}`".format(TOKEN),
        True,
    ),
    (
        "go_header_set",
        'req.Header.Set("Authorization", "Bearer {0}")'.format(TOKEN),
        True,
    ),
    (
        "go_header_add_basic",
        'req.Header.Add("Authorization", "Basic {0}")'.format(BASE64ISH),
        True,
    ),
    ("bare_long_credential", "Authorization: {0}".format(TOKEN), True),
    ("masked_credential", "Authorization: ********", True),
)

# PEM banners are assembled rather than written out. No line here holds a
# complete banner, which keeps our own pre-commit secret scanner from flagging
# the corpus that exists to test a secret scanner. It also makes the table read
# as a list of key types, which is the thing under test.
_PEM_OPEN = "-" * 5


def pem_banner(label, keyword="BEGIN"):
    """Build `-----BEGIN <label>-----` without spelling one out."""

    return "{0}{1} {2}{0}".format(_PEM_OPEN, keyword, label)


PRIVATE_KEY_CASES = (
    ("plain_begin_marker", pem_banner("PRIVATE KEY"), True),
    ("rsa", pem_banner("RSA PRIVATE KEY"), True),
    ("ec", pem_banner("EC PRIVATE KEY"), True),
    ("openssh", pem_banner("OPENSSH PRIVATE KEY"), True),
    ("dsa", pem_banner("DSA PRIVATE KEY"), True),
    ("encrypted", pem_banner("ENCRYPTED PRIVATE KEY"), True),
    ("pgp_block", pem_banner("PGP PRIVATE KEY BLOCK"), True),
    ("public_key_is_not_private", pem_banner("PUBLIC KEY"), False),
    ("prose_about_keys", "The deploy key is stored outside the repository.", False),
)

# Every prefix AWS documents for a key ID. The runtime knew two of them.
AWS_PREFIXES = ("AKIA", "ASIA", "ABIA", "ACCA", "AIDA", "AROA", "ANPA", "ANVA")
AWS_CASES = tuple(
    ("prefix_{0}".format(prefix), prefix + ("Q" * 16), True) for prefix in AWS_PREFIXES
) + (
    ("too_short", "AKIA" + ("Q" * 15), False),
    ("lowercase_is_not_a_key_id", "akia" + ("q" * 16), False),
)

SENSITIVE_ASSIGNMENT_CASES = (
    # An underscored environment variable is the usual way a secret is
    # actually written down, and a bare `\b...secret` anchor never saw it:
    # there is no word boundary inside `AWS_SECRET_ACCESS_KEY`.
    ("aws_secret_access_key", "AWS_SECRET_ACCESS_KEY={0}".format(TOKEN), True),
    ("exported_aws_secret", "export AWS_SECRET_ACCESS_KEY={0}".format(TOKEN), True),
    ("prefixed_github_token", "MY_GITHUB_TOKEN={0}".format(TOKEN), True),
    ("plain_github_token", "GITHUB_TOKEN={0}".format(TOKEN), True),
    ("bare_secret", "secret={0}".format(TOKEN), True),
    ("client_secret_json", '"client_secret": "{0}"'.format(TOKEN), True),
    # A name with no assignment is documentation, not a leak.
    ("named_but_unassigned", "Set AWS_SECRET_ACCESS_KEY in the deploy environment.", False),
)


def runtime_blocks(text: str) -> bool:
    """True when the pre-storage scanner treats `text` as protected."""
    _, codes = humanize_runtime.scan_and_redact(text)
    return "protected_value_excluded" in codes


def validator_blocks(text: str) -> bool:
    """True when the published validator raises a blocking finding."""
    findings = validate_draft.validate_bytes("body", text.encode("utf-8"), POLICY)
    return any(
        finding.category in validate_draft.BLOCK_CATEGORIES for finding in findings
    )


class DetectorAgreementTests(unittest.TestCase):
    """Both surfaces must reach the same verdict on the same corpus."""

    CORPUS = (
        AUTHORIZATION_CASES
        + PRIVATE_KEY_CASES
        + AWS_CASES
        + SENSITIVE_ASSIGNMENT_CASES
    )

    def test_runtime_scanner_matches_the_expected_verdict(self):
        for label, text, must_block in self.CORPUS:
            with self.subTest(case=label):
                self.assertEqual(runtime_blocks(text), must_block)

    def test_published_validator_matches_the_expected_verdict(self):
        for label, text, must_block in self.CORPUS:
            with self.subTest(case=label):
                self.assertEqual(validator_blocks(text), must_block)

    def test_the_two_surfaces_never_disagree(self):
        for label, text, _ in self.CORPUS:
            with self.subTest(case=label):
                self.assertEqual(runtime_blocks(text), validator_blocks(text))


class AuthorizationRedactionTests(unittest.TestCase):
    """Detecting a credential is only half the job; none of it may survive."""

    def test_no_credential_token_survives_redaction(self):
        for label, text, must_block in AUTHORIZATION_CASES:
            if not must_block:
                continue
            with self.subTest(case=label):
                cleaned, _ = humanize_runtime.scan_and_redact(text)
                self.assertNotIn(TOKEN, cleaned)
                self.assertNotIn(BASE64ISH, cleaned)

    def test_multi_part_digest_leaves_no_parameter_behind(self):
        text = 'Authorization: Digest username="u", realm="r", nonce="{0}"'.format(TOKEN)
        cleaned, codes = humanize_runtime.scan_and_redact(text)
        self.assertIn("protected_value_excluded", codes)
        for fragment in ("username=", "realm=", "nonce=", TOKEN):
            self.assertNotIn(fragment, cleaned)

    def test_redaction_stops_at_the_end_of_the_header_line(self):
        text = "Authorization: Bearer {0}\nunrelated next line of prose".format(TOKEN)
        cleaned, codes = humanize_runtime.scan_and_redact(text)
        self.assertIn("protected_value_excluded", codes)
        self.assertNotIn(TOKEN, cleaned)
        self.assertIn("unrelated next line of prose", cleaned)

    def test_a_quoted_value_is_redacted_without_eating_the_line(self):
        # The credential has to go; the surrounding call must stay readable,
        # so a reviewer can still see *where* the credential was set.
        text = 'req.Header.Set("Authorization", "Bearer {0}")'.format(TOKEN)
        cleaned, codes = humanize_runtime.scan_and_redact(text)
        self.assertIn("protected_value_excluded", codes)
        self.assertNotIn(TOKEN, cleaned)
        self.assertIn("Header.Set", cleaned)

    def test_a_private_key_block_is_redacted_body_and_all(self):
        body = "\n".join(["MIIBOgIBAAJBAK" + ("x" * 40)] * 3)
        text = "{0}\n{1}\n{2}".format(
            pem_banner("RSA PRIVATE KEY"),
            body,
            pem_banner("RSA PRIVATE KEY", keyword="END"),
        )
        cleaned, codes = humanize_runtime.scan_and_redact(text)
        self.assertIn("protected_value_excluded", codes)
        self.assertNotIn("MIIBOgIBAAJBAK", cleaned)

    def test_a_truncated_private_key_still_blocks(self):
        # CI logs routinely truncate. A BEGIN marker with no END is still a
        # key that got printed, and "we could not find the END marker" is
        # not a reason to publish it.
        text = pem_banner("OPENSSH PRIVATE KEY") + "\nb3BlbnNzaC1rZXk" + ("A" * 30)
        _, codes = humanize_runtime.scan_and_redact(text)
        self.assertIn("protected_value_excluded", codes)


class CodeExcerptScanningTests(unittest.TestCase):
    """`scan_code_excerpt` shares the detectors but never rewrites source."""

    def test_authorization_shapes_are_detected_in_source_without_rewriting(self):
        for label, text, must_block in AUTHORIZATION_CASES:
            with self.subTest(case=label):
                returned, codes = humanize_runtime.scan_code_excerpt(text)
                self.assertEqual(returned, text)
                self.assertEqual("protected_value_excluded" in codes, must_block)

    def test_a_ruby_keyword_argument_is_not_a_blocked_excerpt(self):
        excerpt = "def initialize(authorization: nil, timeout: 5)\n  @auth = authorization\nend\n"
        returned, codes = humanize_runtime.scan_code_excerpt(excerpt)
        self.assertEqual(returned, excerpt)
        self.assertNotIn("protected_value_excluded", codes)


if __name__ == "__main__":
    unittest.main()
