from mcp_brasil.main import saudacao


def test_saudacao() -> None:
    assert saudacao("Ana") == "Ola, Ana!"
