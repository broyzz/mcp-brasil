"""Erros esperados. As mensagens são escritas para o modelo ler e explicar ao usuário."""


class ErroConsulta(Exception):
    """A consulta falhou por um motivo conhecido."""


class EntradaInvalida(ErroConsulta):
    """O dado informado está errado. Nenhuma chamada externa foi feita."""

    def __init__(self, motivo: str) -> None:
        # Sem este aviso, o modelo pode dizer que foi a BrasilAPI que recusou.
        super().__init__(f"{motivo} A BrasilAPI não chegou a ser consultada.")


class NaoEncontrado(ErroConsulta):
    """A consulta funcionou, mas o dado não existe na fonte."""


class ServicoIndisponivel(ErroConsulta):
    """A BrasilAPI falhou mesmo depois das novas tentativas."""
