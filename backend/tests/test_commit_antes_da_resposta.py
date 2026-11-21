"""Regressão: o COMMIT precisa acontecer ANTES da resposta chegar ao cliente.

Com scope="request" (padrão do FastAPI), a dependência com yield fecha DEPOIS de enviar a resposta:
o cliente recebia "201 Criado" e a leitura seguinte não achava o registro (404). O cliente de teste
em memória espera a requisição inteira e não pega isso; por isso aqui sobe um uvicorn de verdade.
"""

import asyncio
import re
import socket
from pathlib import Path

import httpx
import uvicorn

from app.core.config import Settings
from app.main import create_app


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _commit_lento(app) -> None:  # type: ignore[no-untyped-def]
    """Simula banco sob carga: cada COMMIT demora 0,3 s. Torna a corrida determinística."""
    original = app.state.session_factory

    class _Lento:
        def __init__(self, cm):  # type: ignore[no-untyped-def]
            self.cm = cm

        async def __aenter__(self):  # type: ignore[no-untyped-def]
            return await self.cm.__aenter__()

        async def __aexit__(self, *exc):  # type: ignore[no-untyped-def]
            await asyncio.sleep(0.3)
            return await self.cm.__aexit__(*exc)

    def fabrica():  # type: ignore[no-untyped-def]
        sessao = original()
        begin = sessao.begin
        sessao.begin = lambda: _Lento(begin())
        return sessao

    app.state.session_factory = fabrica


async def test_criar_e_ler_logo_em_seguida_num_servidor_real(settings: Settings) -> None:
    porta = _porta_livre()
    app = create_app(settings)
    _commit_lento(app)
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    tarefa = asyncio.create_task(servidor.serve())
    try:
        while not servidor.started:
            await asyncio.sleep(0.05)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{porta}") as c:
            for i in range(3):
                r = await c.post("/auth/registrar", json={"nome_estudio": f"Studio {i}", "nome": "Ana", "email": f"commit{i}.{porta}@studio.com.br", "senha": "senha-forte-123"})
                assert r.status_code == 201
                h = {"Authorization": f"Bearer {r.json()['access_token']}"}
                assert (await c.get("/estudio", headers=h)).status_code == 200, f"estúdio recém-criado não encontrado (rodada {i})"
                aluno = await c.post("/alunos", headers=h, json={"nome": "Maria", "telefone": "11987654321"})
                assert (await c.get(f"/alunos/{aluno.json()['id']}", headers=h)).status_code == 200, f"aluno recém-criado não encontrado (rodada {i})"
    finally:
        servidor.should_exit = True
        await tarefa


def test_toda_sessao_de_banco_usa_scope_function() -> None:
    """Guarda no código: nenhuma rota pode voltar a usar a sessão com commit depois da resposta."""
    padrao = re.compile(r"Depends\((get_session|get_tenant_session|get_aluno_session)([^)]*)\)")
    sem_scope = [
        f"{arq.name}: {m.group(0)}"
        for arq in Path("app/modules").glob("*/router.py")
        for m in padrao.finditer(arq.read_text())
        if 'scope="function"' not in m.group(2)
    ]
    assert sem_scope == []
