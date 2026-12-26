"""Formato das respostas. As descrições dos campos chegam ao modelo junto com a ferramenta."""

from pydantic import BaseModel, Field


class Empresa(BaseModel):
    cnpj: str
    razao_social: str
    situacao: str = Field(description="Situação cadastral na Receita, como ATIVA ou BAIXADA")
    atividade_principal: str
    cidade: str
    estado: str = Field(description="Sigla do estado")


class Resposta[Dados](BaseModel):
    """Um dado que não existe é uma resposta normal, com `encontrado` falso, e não um erro."""

    encontrado: bool
    mensagem: str
    dados: Dados | None = None
