from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.modules.agenda.schemas import StatusAgendamento, TipoAula


# ---------- lado da equipe: convite
class ConviteOut(BaseModel):
    email: str
    codigo: str = Field(description="Mostrado UMA vez. Só o hash fica no banco.")
    expira_em: datetime


class AcessoStatusOut(BaseModel):
    possui_acesso: bool
    email: str | None = None
    ativo: bool = False
    senha_criada: bool = False
    convite_pendente: bool = False
    convite_expira_em: datetime | None = None
    ultimo_login_em: datetime | None = None


# ---------- lado do aluno
class AtivarIn(BaseModel):
    email: EmailStr
    codigo: str = Field(min_length=6, max_length=20)
    senha: str = Field(min_length=8, max_length=128)


class LoginAlunoIn(BaseModel):
    email: EmailStr
    senha: str = Field(min_length=1, max_length=128)


class AlunoMeOut(BaseModel):
    id: UUID
    nome: str
    estudio_nome: str
    creditos_reposicao: int
    creditos_validade_ate: datetime | None
    antecedencia_cancelamento_horas: int
    fuso_horario: str


class AlunoTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    aluno: AlunoMeOut


class MeuAgendamento(BaseModel):
    id: UUID
    status: StatusAgendamento
    tipo: Literal["regular", "reposicao"]


class AulaAppOut(BaseModel):
    """Sem nomes de outros alunos (LGPD): só vagas e o MEU agendamento."""

    id: UUID
    titulo: str
    tipo: TipoAula
    inicio: datetime
    duracao_minutos: int
    vagas: int
    meu_agendamento: MeuAgendamento | None


class AgendamentoAppOut(BaseModel):
    id: UUID
    aula_id: UUID
    titulo: str
    inicio: datetime
    duracao_minutos: int
    status: StatusAgendamento
    tipo: Literal["regular", "reposicao"]
    cancela_com_credito: bool = Field(description="Se cancelar agora, ganha crédito? (prazo do estúdio)")


class AcaoOut(BaseModel):
    mensagem: str
    credito_gerado: bool = False


class RemarcarIn(BaseModel):
    aula_id: UUID
