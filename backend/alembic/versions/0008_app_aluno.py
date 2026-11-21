"""Fatia 8 — App do aluno: acesso próprio (convite + senha) e função de login sem tenant.

Revision ID: 0008_app_aluno
Revises: 0007_atendimento_individual
Create Date: 2026-11-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_app_aluno"
down_revision: str | None = "0007_atendimento_individual"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "saas_app"
OWNER_ROLE = "saas_owner"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE aluno_acessos (
            id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id          UUID NOT NULL REFERENCES tenants(id),
            aluno_id           UUID NOT NULL UNIQUE,
            email              VARCHAR(254) NOT NULL,
            senha_hash         TEXT,
            -- Código de convite: só o hash SHA-256 é guardado; o código aparece uma única vez.
            convite_hash       CHAR(64),
            convite_expira_em  TIMESTAMPTZ,
            ativo              BOOLEAN NOT NULL DEFAULT true,
            ultimo_login_em    TIMESTAMPTZ,
            criado_em          TIMESTAMPTZ NOT NULL DEFAULT now(),
            FOREIGN KEY (tenant_id, aluno_id) REFERENCES alunos (tenant_id, id)
        )
        """
    )
    # Login do app é por e-mail, antes de sabermos o estúdio: e-mail único no sistema.
    op.execute("CREATE UNIQUE INDEX uq_aluno_acessos_email ON aluno_acessos (lower(email))")
    op.execute("ALTER TABLE aluno_acessos ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE aluno_acessos FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON aluno_acessos
            USING (tenant_id = app_current_tenant())
            WITH CHECK (tenant_id = app_current_tenant())
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON aluno_acessos TO {APP_ROLE}")

    # Leitura sem tenant (só para ativar/entrar), via SECURITY DEFINER e políticas exclusivas do dono.
    op.execute(f"CREATE POLICY app_lookup ON aluno_acessos FOR SELECT TO {OWNER_ROLE} USING (true)")
    op.execute(f"CREATE POLICY app_lookup ON alunos FOR SELECT TO {OWNER_ROLE} USING (true)")
    op.execute(
        """
        CREATE FUNCTION app_buscar_acesso(p_email TEXT)
        RETURNS TABLE (acesso_id UUID, tenant_id UUID, aluno_id UUID, senha_hash TEXT,
                       convite_hash CHAR(64), convite_expira_em TIMESTAMPTZ)
        LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT x.id, x.tenant_id, x.aluno_id, x.senha_hash, x.convite_hash, x.convite_expira_em
              FROM aluno_acessos x
              JOIN alunos a  ON a.id = x.aluno_id AND a.tenant_id = x.tenant_id
              JOIN tenants t ON t.id = x.tenant_id
             WHERE lower(x.email) = lower(p_email)
               AND x.ativo AND a.ativo AND t.ativo
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION app_buscar_acesso(TEXT) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app_buscar_acesso(TEXT) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_buscar_acesso(TEXT)")
    op.execute("DROP POLICY IF EXISTS app_lookup ON alunos")
    op.execute("DROP TABLE IF EXISTS aluno_acessos")
