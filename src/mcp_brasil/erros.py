"""Erros esperados. As mensagens são escritas para o modelo ler e explicar ao usuário."""


class ErroConsulta(Exception):
    """A consulta falhou por um motivo conhecido."""


class EntradaInvalida(ErroConsulta):
    """O dado informado está errado. Nenhuma chamada externa foi feita."""
