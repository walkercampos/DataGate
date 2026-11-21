"""Apenas SQL. Sem regra de negócio."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.agenda.repository import ATIVOS


async def buscar_acesso_por_email(session: AsyncSession, email: str) -> RowMapping | None:
    result = await session.execute(text("SELECT * FROM app_buscar_acesso(:email)"), {"email": email})
    return result.mappings().first()


async def acesso_do_aluno(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            SELECT email, ativo, senha_hash IS NOT NULL AS senha_criada, convite_hash IS NOT NULL AS tem_convite,
                   convite_expira_em, ultimo_login_em
              FROM aluno_acessos WHERE tenant_id = :tid AND aluno_id = :aluno
            """
        ),
        {"tid": tenant_id, "aluno": aluno_id},
    )
    return result.mappings().first()


async def gravar_convite(
    session: AsyncSession, tenant_id: UUID, aluno_id: UUID, email: str, convite_hash: str, expira_em: datetime
) -> None:
    """Novo convite zera a senha (serve também para 'esqueci minha senha')."""
    await session.execute(
        text(
            """
            INSERT INTO aluno_acessos (tenant_id, aluno_id, email, convite_hash, convite_expira_em)
            VALUES (:tid, :aluno, :email, :hash, :expira)
            ON CONFLICT (aluno_id) DO UPDATE
               SET email = EXCLUDED.email, convite_hash = EXCLUDED.convite_hash,
                   convite_expira_em = EXCLUDED.convite_expira_em, senha_hash = NULL, ativo = true
            """
        ),
        {"tid": tenant_id, "aluno": aluno_id, "email": email, "hash": convite_hash, "expira": expira_em},
    )


async def definir_senha(session: AsyncSession, tenant_id: UUID, acesso_id: UUID, senha_hash: str) -> None:
    await session.execute(
        text(
            """
            UPDATE aluno_acessos SET senha_hash = :h, convite_hash = NULL, convite_expira_em = NULL
             WHERE id = :id AND tenant_id = :tid
            """
        ),
        {"h": senha_hash, "id": acesso_id, "tid": tenant_id},
    )


async def registrar_login(session: AsyncSession, tenant_id: UUID, acesso_id: UUID) -> None:
    await session.execute(
        text("UPDATE aluno_acessos SET ultimo_login_em = now() WHERE id = :id AND tenant_id = :tid"),
        {"id": acesso_id, "tid": tenant_id},
    )


async def revogar(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> int:
    result = await session.execute(
        text(
            """
            UPDATE aluno_acessos SET ativo = false, senha_hash = NULL, convite_hash = NULL, convite_expira_em = NULL
             WHERE tenant_id = :tid AND aluno_id = :aluno
            """
        ),
        {"tid": tenant_id, "aluno": aluno_id},
    )
    return result.rowcount


async def buscar_aluno(session: AsyncSession, tenant_id: UUID, aluno_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            SELECT a.id, a.nome, a.email, a.ativo, a.creditos_reposicao, a.creditos_validade_ate,
                   t.nome AS estudio_nome, t.antecedencia_cancelamento_horas, t.fuso_horario
              FROM alunos a JOIN tenants t ON t.id = a.tenant_id
             WHERE a.id = :id AND a.tenant_id = :tid
            """
        ),
        {"id": aluno_id, "tid": tenant_id},
    )
    return result.mappings().first()


async def listar_aulas(
    session: AsyncSession, tenant_id: UUID, aluno_id: UUID, de: datetime, ate: datetime
) -> list[RowMapping]:
    """Turmas do período + atendimentos individuais em que ESTE aluno está."""
    result = await session.execute(
        text(
            f"""
            SELECT a.id, a.titulo, a.tipo, a.inicio, a.duracao_minutos,
                   a.capacidade - count(ag.id) FILTER (WHERE ag.status IN {ATIVOS}) AS vagas,
                   (array_agg(ag.id) FILTER (WHERE ag.aluno_id = :aluno AND ag.status IN {ATIVOS}))[1] AS meu_id,
                   (array_agg(ag.status) FILTER (WHERE ag.aluno_id = :aluno AND ag.status IN {ATIVOS}))[1] AS meu_status,
                   (array_agg(ag.tipo) FILTER (WHERE ag.aluno_id = :aluno AND ag.status IN {ATIVOS}))[1] AS meu_tipo
              FROM aulas a
              LEFT JOIN agendamentos ag ON ag.aula_id = a.id AND ag.tenant_id = a.tenant_id
             WHERE a.tenant_id = :tid AND a.inicio >= :de AND a.inicio < :ate
             GROUP BY a.id
            HAVING a.tipo = 'grupo'
                OR bool_or(ag.aluno_id = :aluno AND ag.status IN {ATIVOS})
             ORDER BY a.inicio
            """
        ),
        {"tid": tenant_id, "aluno": aluno_id, "de": de, "ate": ate},
    )
    return list(result.mappings().all())


async def buscar_aula(session: AsyncSession, tenant_id: UUID, aula_id: UUID) -> RowMapping | None:
    result = await session.execute(
        text("SELECT id, tipo, inicio FROM aulas WHERE id = :id AND tenant_id = :tid"), {"id": aula_id, "tid": tenant_id}
    )
    return result.mappings().first()


async def agendamento_do_aluno(
    session: AsyncSession, tenant_id: UUID, agendamento_id: UUID, aluno_id: UUID
) -> RowMapping | None:
    result = await session.execute(
        text(
            """
            SELECT ag.id, ag.aula_id, ag.status, a.inicio
              FROM agendamentos ag JOIN aulas a ON a.id = ag.aula_id AND a.tenant_id = ag.tenant_id
             WHERE ag.id = :id AND ag.tenant_id = :tid AND ag.aluno_id = :aluno
            """
        ),
        {"id": agendamento_id, "tid": tenant_id, "aluno": aluno_id},
    )
    return result.mappings().first()


async def listar_meus_agendamentos(session: AsyncSession, tenant_id: UUID, aluno_id: UUID, desde: datetime) -> list[RowMapping]:
    result = await session.execute(
        text(
            """
            SELECT ag.id, ag.aula_id, a.titulo, a.inicio, a.duracao_minutos, ag.status, ag.tipo
              FROM agendamentos ag JOIN aulas a ON a.id = ag.aula_id AND a.tenant_id = ag.tenant_id
             WHERE ag.tenant_id = :tid AND ag.aluno_id = :aluno AND a.inicio >= :desde
             ORDER BY a.inicio
             LIMIT 100
            """
        ),
        {"tid": tenant_id, "aluno": aluno_id, "desde": desde},
    )
    return list(result.mappings().all())
