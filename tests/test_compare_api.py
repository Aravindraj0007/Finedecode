"""Offline API checks for the standalone synthetic comparison demo."""

import unittest

from fastapi.testclient import TestClient

from backend.main import app


class CompareApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_comparison_uses_the_synthetic_dataset_only(self):
        categories = self.client.get("/api/compare/categories")
        banks = self.client.get("/api/compare/banks")
        self.assertEqual(categories.status_code, 200)
        self.assertIn("savings_account", categories.json())
        self.assertEqual(banks.status_code, 200)
        self.assertGreaterEqual(len(banks.json()), 2)

        response = self.client.post(
            "/api/compare",
            json={
                "category": "savings_account",
                "primary_bank": "SBI",
                "compare_banks": ["HDFC"],
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["banks"], ["SBI", "HDFC"])
        self.assertTrue(result["comparison"])
        self.assertEqual(result["sources"][0]["source"], "synthetic_banking_comparison.json")
        self.assertIn("synthetic", result["limitations"][0].lower())


if __name__ == "__main__":
    unittest.main()
