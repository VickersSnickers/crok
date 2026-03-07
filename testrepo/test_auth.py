import pytest

# Тестовые данные — риск понижается из-за пути /tests
MOCK_AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
MOCK_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
MOCK_TOKEN = "ghp_MockTokenForTestingPurposesOnly1234"

def test_auth():
    assert MOCK_AWS_KEY.startswith("AKIA")

def test_token_format():
    assert len(MOCK_TOKEN) > 10
