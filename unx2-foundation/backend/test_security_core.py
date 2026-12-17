import unittest
import security_core

class SecurityCoreTests(unittest.TestCase):
    def test_password_hash_and_verify(self):
        encoded=security_core.hash_password("Correct-Horse-Battery-42")
        self.assertTrue(security_core.verify_password("Correct-Horse-Battery-42",encoded))
        self.assertFalse(security_core.verify_password("wrong-password-value",encoded))

    def test_password_minimum_length(self):
        with self.assertRaises(ValueError): security_core.hash_password("short")

    def test_signed_token_round_trip_and_tamper_rejection(self):
        secret="0123456789abcdef0123456789abcdef"
        user={"username":"architect","role":"admin"}
        token=security_core.issue_token(user,secret)
        self.assertEqual(security_core.verify_bearer("Bearer "+token,secret)["username"],"architect")
        self.assertIsNone(security_core.verify_bearer("Bearer "+token+"x",secret))

    def test_token_requires_strong_secret(self):
        with self.assertRaises(ValueError): security_core.issue_token({"username":"a","role":"admin"},"weak")

if __name__=="__main__": unittest.main()
