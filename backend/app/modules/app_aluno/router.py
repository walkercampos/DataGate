from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.deps import AlunoAtual, UsuarioAtual, get_aluno_atual, get_aluno_session, get_tenant_session, get_usuario_atual
from app.modules.app_aluno import service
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
    RemarcarIn,
)

# ---------------- Equipe: liberar / revogar o app para um aluno
equipe = APIRouter(prefix="/alunos/{aluno_id}/acesso-app", tags=["app do aluno (equipe)"])


@equipe.get("", response_model=AcessoStatusOut)
async def status_acesso(
    aluno_id: UUID, usuario: UsuarioAtual = Depends(get_usuario_atual), session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> AcessoStatusOut:
    return await service.status_acesso(session, usuario.tenant_id, aluno_id)


@equipe.post("/convite", response_model=ConviteOut, status_code=status.HTTP_201_CREATED)
async def gerar_convite(
    aluno_id: UUID, usuario: UsuarioAtual = Depends(get_usuario_atual), session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> ConviteOut:
    """Gera um código de 8 caracteres, válido por 7 dias. Gerar de novo zera a senha (esqueci a senha)."""
    return await service.gerar_convite(session, usuario.tenant_id, aluno_id)


@equipe.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def revogar(
    aluno_id: UUID, usuario: UsuarioAtual = Depends(get_usuario_atual), session: AsyncSession = Depends(get_tenant_session, scope="function")
) -> Response:
    await service.revogar(session, usuario.tenant_id, aluno_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------- Aluno: o próprio app
app_aluno = APIRouter(prefix="/app", tags=["app do aluno"])


@app_aluno.post("/ativar", response_model=AlunoTokenOut)
async def ativar(dados: AtivarIn, request: Request, session: AsyncSession = Depends(get_session, scope="function")) -> AlunoTokenOut:
    """Primeiro acesso: e-mail + código do estúdio + nova senha."""
    return await service.ativar(session, request.app.state.settings, dados)


@app_aluno.post("/login", response_model=AlunoTokenOut)
async def login(dados: LoginAlunoIn, request: Request, session: AsyncSession = Depends(get_session, scope="function")) -> AlunoTokenOut:
    return await service.login(session, request.app.state.settings, dados)


@app_aluno.get("/me", response_model=AlunoMeOut)
async def me(aluno: AlunoAtual = Depends(get_aluno_atual), session: AsyncSession = Depends(get_aluno_session, scope="function")) -> AlunoMeOut:
    return await service.obter_me(session, aluno.tenant_id, aluno.aluno_id)


@app_aluno.get("/aulas", response_model=list[AulaAppOut])
async def aulas(
    de: AwareDatetime = Query(),
    ate: AwareDatetime = Query(),
    aluno: AlunoAtual = Depends(get_aluno_atual),
    session: AsyncSession = Depends(get_aluno_session, scope="function"),
) -> list[AulaAppOut]:
    return await service.listar_aulas(session, aluno.tenant_id, aluno.aluno_id, de, ate)


@app_aluno.get("/agendamentos", response_model=list[AgendamentoAppOut])
async def agendamentos(
    aluno: AlunoAtual = Depends(get_aluno_atual), session: AsyncSession = Depends(get_aluno_session, scope="function")
) -> list[AgendamentoAppOut]:
    return await service.meus_agendamentos(session, aluno.tenant_id, aluno.aluno_id)


@app_aluno.post("/aulas/{aula_id}/agendar", response_model=AcaoOut, status_code=status.HTTP_201_CREATED)
async def agendar(
    aula_id: UUID, aluno: AlunoAtual = Depends(get_aluno_atual), session: AsyncSession = Depends(get_aluno_session, scope="function")
) -> AcaoOut:
    return await service.agendar(session, aluno.tenant_id, aluno.aluno_id, aula_id)


@app_aluno.post("/agendamentos/{agendamento_id}/cancelar", response_model=AcaoOut)
async def cancelar(
    agendamento_id: UUID, aluno: AlunoAtual = Depends(get_aluno_atual), session: AsyncSession = Depends(get_aluno_session, scope="function")
) -> AcaoOut:
    return await service.cancelar(session, aluno.tenant_id, aluno.aluno_id, agendamento_id)


@app_aluno.post("/agendamentos/{agendamento_id}/remarcar", response_model=AcaoOut)
async def remarcar(
    agendamento_id: UUID,
    dados: RemarcarIn,
    aluno: AlunoAtual = Depends(get_aluno_atual),
    session: AsyncSession = Depends(get_aluno_session, scope="function"),
) -> AcaoOut:
    return await service.remarcar(session, aluno.tenant_id, aluno.aluno_id, agendamento_id, dados.aula_id)
