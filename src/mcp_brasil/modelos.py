"""Formato das respostas. As descrições dos campos chegam ao modelo junto com a ferramenta."""

from datetime import date

from pydantic import BaseModel, Field


class Empresa(BaseModel):
    cnpj: str
    razao_social: str
    situacao: str = Field(description="Situação cadastral na Receita, como ATIVA ou BAIXADA")
    atividade_principal: str
    cidade: str
    estado: str = Field(description="Sigla do estado")


class Endereco(BaseModel):
    cep: str
    rua: str | None = Field(description="Vazio quando o CEP vale para a cidade inteira")
    bairro: str | None
    cidade: str
    estado: str = Field(description="Sigla do estado")


class Banco(BaseModel):
    codigo: str | None = Field(description="Código de 3 números. Algumas instituições não têm")
    nome: str
    nome_completo: str


class BancosEncontrados(BaseModel):
    total: int = Field(description="Quantos bancos combinam, mesmo que nem todos sejam listados")
    bancos: list[Banco]


class Feriado(BaseModel):
    data: date
    dia_da_semana: str
    nome: str


class FeriadosDoAno(BaseModel):
    ano: int
    feriados: list[Feriado]


class Resposta[Dados](BaseModel):
    """Um dado que não existe é uma resposta normal, com `encontrado` falso, e não um erro."""

    encontrado: bool
    mensagem: str
    dados: Dados | None = None
