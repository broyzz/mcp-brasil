import pytest

from mcp_brasil.erros import EntradaInvalida
from mcp_brasil.validacao import formatar_cnpj, normalizar_cep, normalizar_cnpj


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("00.000.000/0001-91", "00000000000191"),
        ("00000000000191", "00000000000191"),
        (" 11.222.333/0001-81 ", "11222333000181"),
        # Exemplo do documento oficial da Receita sobre o CNPJ alfanumérico.
        ("12.ABC.345/01DE-35", "12ABC34501DE35"),
        ("12abc34501de35", "12ABC34501DE35"),
    ],
)
def test_aceita_cnpj_valido(entrada: str, esperado: str) -> None:
    assert normalizar_cnpj(entrada) == esperado


@pytest.mark.parametrize(
    "entrada",
    [
        "",
        "123",
        "00.000.000/0001-92",  # segundo dígito errado
        "00.000.000/0001-81",  # primeiro dígito errado
        "12.ABC.345/01DE-36",
        "00000000000000",
        "11111111111111",
        "12ABC34501DEAB",  # letras nos dígitos verificadores
        "000000000001911",
        "٠0000000000191",  # número que não é ASCII
        "00000000000191?x=1",
    ],
)
def test_recusa_cnpj_invalido(entrada: str) -> None:
    with pytest.raises(EntradaInvalida, match="inválido"):
        normalizar_cnpj(entrada)


def test_formata_cnpj() -> None:
    assert formatar_cnpj("12ABC34501DE35") == "12.ABC.345/01DE-35"


@pytest.mark.parametrize("entrada", ["01001-000", "01001000", "01.001-000", " 01001000 "])
def test_aceita_cep_valido(entrada: str) -> None:
    assert normalizar_cep(entrada) == "01001000"


@pytest.mark.parametrize("entrada", ["", "1001000", "010010000", "0100100A", "01001/00"])
def test_recusa_cep_invalido(entrada: str) -> None:
    with pytest.raises(EntradaInvalida, match="8 números"):
        normalizar_cep(entrada)
