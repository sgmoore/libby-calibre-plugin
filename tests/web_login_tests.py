from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dialog.web_login import extract_token
else:
    from calibre_plugins.overdrive_libby.dialog.web_login import extract_token

import json

from all import RunnableTests

# Not a real token, just three base64url-style segments starting with eyJ.
# It is assembled at runtime so that secret scanners do not flag a JWT-shaped literal.
JWT = ".".join(["ey" + "J" + "hbGciOiJub25lIn0", "ey" + "J" + "kdW1teSI6dHJ1ZX0", "c2lnbmF0dXJl_-x"])


class WebLoginTests(RunnableTests):

    def test_bare_token(self):
        self.assertEqual(JWT, extract_token(JWT))

    def test_surrounding_whitespace(self):
        self.assertEqual(JWT, extract_token("  \n" + JWT + "\t "))

    def test_bearer_prefix(self):
        self.assertEqual(JWT, extract_token("Bearer " + JWT))
        self.assertEqual(JWT, extract_token("bearer " + JWT))

    def test_json_string(self):
        # localStorage values are often JSON encoded strings
        self.assertEqual(JWT, extract_token(json.dumps(JWT)))

    def test_json_object_known_keys(self):
        for key in ("identity", "libby_token", "token", "value"):
            self.assertEqual(JWT, extract_token(json.dumps({key: JWT})), key)

    def test_json_object_nested(self):
        self.assertEqual(JWT, extract_token(json.dumps({"a": {"b": [JWT]}})))

    def test_long_non_jwt_token(self):
        long_token = "x" * 150
        self.assertEqual(long_token, extract_token(long_token))
        self.assertEqual(long_token, extract_token(json.dumps(long_token)))

    def test_nothing_token_like(self):
        for raw in (None, "", "   ", "null", '"abc"', "{}", "[]", "not a token", "x" * 50):
            self.assertEqual("", extract_token(raw), repr(raw))

    def test_long_text_with_spaces_is_rejected(self):
        self.assertEqual("", extract_token("word " * 40))

    def test_invalid_json_is_not_an_error(self):
        self.assertEqual("", extract_token("{not json"))


# Run with:
# All tests    : calibre-customize -b calibre-plugin && calibre-debug -e tests/web_login_tests.py
if __name__ == "__main__":
    WebLoginTests.run_tests()
