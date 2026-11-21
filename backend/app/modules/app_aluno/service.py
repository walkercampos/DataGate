"""Regras do app do aluno: convite, login próprio e autoatendimento (agendar, cancelar, remarcar)."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import set_tenant
from app.core.deps import PAPEL_ALUNO
from app.core.errors import AppError, Conflito, NaoAutorizado, NaoEncontrado
from app.core.security import HASH_FALSO, criar_token, hash_senha, verificar_senha
from app.modules.agenda import repository as agenda_repo
from app.modules.agenda import service as agenda_service
from app.modules.app_aluno import repository
from app.modules.app_aluno.schemas import (
    AcaoOut,
    AcessoStatusOut,
    AgendamentoAppOut,
    AlunoMeOut,
    AlunoTokenOut,
    AtivarIn,
    AulaAppOut,
    ConviteOut,
    LoginAlunoIn,
    MeuAgendamento,
)

VALIDADE_CONVITE = timedelta(days=7)
# Sem letras/números ambíguos (0/O, 1/I/L): o código é digitado no celular.
ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MSG_LOGIN = "E-mail ou senha incorretos."
MSG_CONVITE = "E-mail ou código de convite inválido ou vencido. Peça um novo código ao estúdio."
MAX_JANELA = timedelta(days=62)


def _agora() -> datetime:
    return datetime.now(UTC)


def _hash_codigo(codigo: str) -> str:
    return hashlib.sha256(codigo.strip().upper().replace("-", "").encode()).hexdigest()


# ----------------------------------------------------------------- equipe: convite


async def gerar_convite(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> ConviteOut:
    aluno = await repository.buscar_aluno(session, tenant_id, aluno_id)
    if not aluno:
        raise NaoEncontrado("Aluno não encontrado.")
    if not aluno["ativo"]:
        raise Conflito("Aluno inativo não pode receber acesso ao app.")
    if not aluno["email"]:
        raise AppError("Cadastre o e-mail do aluno antes de liberar o app.")

    codigo = "".join(secrets.choice(ALFABETO) for _ in range(8))
    expira = _agora() + VALIDADE_CONVITE
    try:
        async with session.begin_nested():
            await repository.gravar_convite(session, tenant_id, aluno_id, aluno["email"].lower(), _hash_codigo(codigo), expira)
    except IntegrityError:
        raise Conflito("Este e-mail já é usado no app por outro aluno.") from None
    return ConviteOut(email=aluno["email"].lower(), codigo=f"{codigo[:4]}-{codigo[4:]}", expira_em=expira)


async def status_acesso(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> AcessoStatusOut:
    if not await repository.buscar_aluno(session, tenant_id, aluno_id):
        raise NaoEncontrado("Aluno não encontrado.")
    row = await repository.acesso_do_aluno(session, tenant_id, aluno_id)
    if not row:
        return AcessoStatusOut(possui_acesso=False)
    pendente = bool(row["tem_convite"] and row["convite_expira_em"] and row["convite_expira_em"] > _agora())
    return AcessoStatusOut(
        possui_acesso=True, email=row["email"], ativo=row["ativo"], senha_criada=row["senha_criada"],
        convite_pendente=pendente, convite_expira_em=row["convite_expira_em"] if pendente else None,
        ultimo_login_em=row["ultimo_login_em"],
    )


async def revogar(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> None:
    if not await repository.revogar(session, tenant_id, aluno_id):
        raise NaoEncontrado("Este aluno não tem acesso ao app.")


# ----------------------------------------------------------------- aluno: entrar


async def ativar(session: AsyncSession, settings: Settings, dados: AtivarIn) -> AlunoTokenOut:
    acesso = await repository.buscar_acesso_por_email(session, dados.email.lower())
    valido = (
        acesso is not None
        and acesso["convite_hash"] is not None
        and acesso["convite_expira_em"] is not None
        and acesso["convite_expira_em"] > _agora()
        and hmac.compare_digest(acesso["convite_hash"], _hash_codigo(dados.codigo))
    )
    if not valido:
        raise NaoAutorizado(MSG_CONVITE)
    await set_tenant(session, acesso["tenant_id"])
    await repository.definir_senha(session, acesso["tenant_id"], acesso["acesso_id"], hash_senha(dados.senha))
    return await _emitir(session, settings, acesso)


async def login(session: AsyncSession, settings: Settings, dados: LoginAlunoIn) -> AlunoTokenOut:
    acesso = await repository.buscar_acesso_por_email(session, dados.email.lower())
    senha_ok = verificar_senha(dados.senha, acesso["senha_hash"] if acesso and acesso["senha_hash"] else HASH_FALSO)
    if not acesso or not acesso["senha_hash"] or not senha_ok:
        raise NaoAutorizado(MSG_LOGIN)
    await set_tenant(session, acesso["tenant_id"])
    return await _emitir(session, settings, acesso)


async def _emitir(session: AsyncSession, settings: Settings, acesso) -> AlunoTokenOut:  # type: ignore[no-untyped-def]
    await repository.registrar_login(session, acesso["tenant_id"], acesso["acesso_id"])
    me = await obter_me(session, acesso["tenant_id"], acesso["aluno_id"])
    token = criar_token(settings, acesso["aluno_id"], acesso["tenant_id"], PAPEL_ALUNO)
    return AlunoTokenOut(access_token=token, aluno=me)


# ----------------------------------------------------------------- aluno: autoatendimento


async def obter_me(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> AlunoMeOut:
    # Checado a cada chamada: revogar o acesso ou inativar o aluno derruba tokens já emitidos.
    a = await repository.buscar_aluno(session, tenant_id, aluno_id)
    acesso = await repository.acesso_do_aluno(session, tenant_id, aluno_id)
    if not a or not a["ativo"] or not acesso or not acesso["ativo"] or not acesso["senha_criada"]:
        raise NaoAutorizado("Seu acesso não está mais ativo. Fale com o estúdio.")
    validade = a["creditos_validade_ate"]
    creditos = a["creditos_reposicao"] if validade and validade >= _agora() else 0
    return AlunoMeOut(
        id=a["id"], nome=a["nome"], estudio_nome=a["estudio_nome"], creditos_reposicao=creditos,
        creditos_validade_ate=validade if creditos else None,
        antecedencia_cancelamento_horas=a["antecedencia_cancelamento_horas"],
        fuso_horario=a["fuso_horario"],
    )


async def listar_aulas(session: AsyncSession, tenant_id: UUID, aluno_id: UUID, de: datetime, ate: datetime) -> list[AulaAppOut]:
    if ate <= de or ate - de > MAX_JANELA:
        raise AppError("Período inválido (máximo de 62 dias).")
    await obter_me(session, tenant_id, aluno_id)
    return [
        AulaAppOut(
            id=r["id"], titulo=r["titulo"], tipo=r["tipo"], inicio=r["inicio"], duracao_minutos=r["duracao_minutos"],
            vagas=max(r["vagas"], 0),
            meu_agendamento=MeuAgendamento(id=r["meu_id"], status=r["meu_status"], tipo=r["meu_tipo"]) if r["meu_id"] else None,
        )
        for r in await repository.listar_aulas(session, tenant_id, aluno_id, de, ate)
    ]


async def meus_agendamentos(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> list[AgendamentoAppOut]:
    await obter_me(session, tenant_id, aluno_id)
    cfg = await agenda_repo.config_estudio(session, tenant_id)
    agora = _agora()
    prazo = timedelta(hours=cfg["antecedencia_cancelamento_horas"])
    return [
        AgendamentoAppOut(**r, cancela_com_credito=r["status"] == "agendado" and agora <= r["inicio"] - prazo)
        for r in await repository.listar_meus_agendamentos(session, tenant_id, aluno_id, agora - timedelta(days=30))
    ]


async def agendar(session: AsyncSession, tenant_id: UUID, aluno_id: UUID, aula_id: UUID) -> AcaoOut:
    """Pelo app, agendar SEMPRE usa 1 crédito de reposição (decisão do servidor, não do app)."""
    await obter_me(session, tenant_id, aluno_id)
    await _exigir_turma(session, tenant_id, aula_id)
    try:
        await agenda_service.reservar_vaga(session, tenant_id, aula_id, aluno_id, usar_reposicao=True)
    except Conflito as e:
        if "créditos" in e.detail:
            raise Conflito("Você não tem créditos de reposição. Para uma aula extra, fale com o estúdio.") from None
        raise
    return AcaoOut(mensagem="Aula agendada com 1 crédito de reposição.")


async def cancelar(session: AsyncSession, tenant_id: UUID, aluno_id: UUID, agendamento_id: UUID) -> AcaoOut:
    await obter_me(session, tenant_id, aluno_id)
    if not await repository.agendamento_do_aluno(session, tenant_id, agendamento_id, aluno_id):
        raise NaoEncontrado("Agendamento não encontrado.")
    r = await agenda_service.cancelar(session, tenant_id, agendamento_id)
    return AcaoOut(mensagem=r.mensagem, credito_gerado=r.credito_gerado)


async def remarcar(session: AsyncSession, tenant_id: UUID, aluno_id: UUID, agendamento_id: UUID, nova_aula_id: UUID) -> AcaoOut:
    """Tudo ou nada: cancela no prazo (gera crédito) e usa o crédito na aula nova, na MESMA transação."""
    await obter_me(session, tenant_id, aluno_id)
    ag = await repository.agendamento_do_aluno(session, tenant_id, agendamento_id, aluno_id)
    if not ag:
        raise NaoEncontrado("Agendamento não encontrado.")
    if ag["status"] != "agendado":
        raise Conflito("Este agendamento não pode mais ser remarcado.")
    if ag["aula_id"] == nova_aula_id:
        raise AppError("Escolha um horário diferente do atual.")
    cfg = await agenda_repo.config_estudio(session, tenant_id)
    horas = cfg["antecedencia_cancelamento_horas"]
    if _agora() > ag["inicio"] - timedelta(hours=horas):
        raise Conflito(f"Remarcação só com {horas}h ou mais de antecedência. Fale com o estúdio.")
    await _exigir_turma(session, tenant_id, nova_aula_id)

    # Se a aula nova estiver lotada, a exceção desfaz também o cancelamento (rollback da transação).
    await agenda_service.cancelar(session, tenant_id, agendamento_id)
    await agenda_service.reservar_vaga(session, tenant_id, nova_aula_id, aluno_id, usar_reposicao=True)
    return AcaoOut(mensagem="Aula remarcada.")


async def _exigir_turma(session: AsyncSession, tenant_id: UUID, aula_id: UUID) -> None:
    aula = await repository.buscar_aula(session, tenant_id, aula_id)
    if not aula:
        raise NaoEncontrado("Aula não encontrada.")
    if aula["tipo"] != "grupo":
        raise Conflito("Atendimentos individuais são marcados pelo estúdio.")
