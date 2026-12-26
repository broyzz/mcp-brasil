"""Validação e formatação das entradas, sem acesso à internet."""

import re

from mcp_brasil.erros import EntradaInvalida

PESOS_PRIMEIRO_DIGITO = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
PESOS_SEGUNDO_DIGITO = [6, *PESOS_PRIMEIRO_DIGITO]


def normalizar_cnpj(cnpj: str) -> str:
    """Devolve o CNPJ sem pontuação e em maiúsculas, ou recusa se for inválido."""
    limpo = re.sub(r"[.\-/\s]", "", cnpj).upper()
    if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", limpo):
        raise EntradaInvalida(
            f"O CNPJ '{cnpj}' é inválido: ele deve ter 14 caracteres, sendo 12 letras ou números "
            "seguidos de 2 números. Confira o CNPJ com o usuário."
        )
    if len(set(limpo)) == 1 or limpo[12:] != _digitos_verificadores(limpo[:12]):
        raise EntradaInvalida(
            f"O CNPJ '{cnpj}' é inválido: os dígitos verificadores não conferem. "
            "Provavelmente há um erro de digitação. Confira o CNPJ com o usuário."
        )
    return limpo


def formatar_cnpj(cnpj: str) -> str:
    """Aplica a pontuação a um CNPJ já normalizado."""
    return f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"


def normalizar_cep(cep: str) -> str:
    """Devolve o CEP com 8 números, ou recusa se o formato for inválido."""
    limpo = re.sub(r"[.\-\s]", "", cep)
    if not re.fullmatch(r"[0-9]{8}", limpo):
        raise EntradaInvalida(
            f"O CEP '{cep}' é inválido: ele deve ter 8 números. Confira o CEP com o usuário."
        )
    return limpo


def _digitos_verificadores(base: str) -> str:
    primeiro = _modulo_11(base, PESOS_PRIMEIRO_DIGITO)
    return primeiro + _modulo_11(base + primeiro, PESOS_SEGUNDO_DIGITO)


def _modulo_11(texto: str, pesos: list[int]) -> str:
    """Regra da Receita: cada caractere vale seu código ASCII menos 48."""
    soma = sum((ord(caractere) - 48) * peso for caractere, peso in zip(texto, pesos, strict=True))
    resto = soma % 11
    return "0" if resto < 2 else str(11 - resto)
