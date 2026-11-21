import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

SENHA = "minha-senha-123"


def _futuro(horas: float) -> str:
    return (datetime.now(UTC) + timedelta(hours=horas)).isoformat()


async def _aluno(client: AsyncClient, h: dict, nome: str, email: str | None) -> str:
    r = await client.post("/alunos", headers=h, json={"nome": nome, "telefone": "11987654321", "email": email})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _ativar(client: AsyncClient, h: dict, aluno_id: str) -> dict:
    convite = (await client.post(f"/alunos/{aluno_id}/acesso-app/convite", headers=h)).json()
    r = await client.post("/app/ativar", json={"email": convite["email"], "codigo": convite["codigo"], "senha": SENHA})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _turma(client: AsyncClient, h: dict, horas: float = 48) -> str:
    return (await client.post("/agenda/aulas", headers=h, json={"inicio": _futuro(horas)})).json()["id"]


async def _credito(client: AsyncClient, h: dict, aluno_id: str) -> None:
    """Dá 1 crédito do jeito real: agenda e cancela no prazo."""
    aula = await _turma(client, h, 200)
    ag = (await client.post(f"/agenda/aulas/{aula}/agendamentos", headers=h, json={"aluno_id": aluno_id})).json()
    assert (await client.post(f"/agenda/agendamentos/{ag['id']}/cancelar", headers=h)).json()["credito_gerado"]


@pytest.fixture
async def estudio(client: AsyncClient, registrar) -> dict:  # type: ignore[no-untyped-def]
    est = await registrar("Studio App")
    h = est["headers"]
    maria = await _aluno(client, h, "Maria Souza", f"maria{est['email']}")
    return {"h": h, "maria": maria, "app": await _ativar(client, h, maria), "tenant": est["usuario"]["tenant_id"]}


# ------------------------------------------------------------------ convite e login


async def test_convite_exige_email_e_mostra_codigo_uma_vez(client: AsyncClient, registrar) -> None:  # type: ignore[no-untyped-def]
    h = (await registrar())["headers"]
    sem_email = await _aluno(client, h, "Sem Email", None)
    assert (await client.post(f"/alunos/{sem_email}/acesso-app/convite", headers=h)).status_code == 400

    aluno = await _aluno(client, h, "Ana Costa", "ana.costa@email.com")
    c = (await client.post(f"/alunos/{aluno}/acesso-app/convite", headers=h)).json()
    assert len(c["codigo"]) == 9 and c["codigo"][4] == "-"
    st = (await client.get(f"/alunos/{aluno}/acesso-app", headers=h)).json()
    assert st["convite_pendente"] is True and st["senha_criada"] is False
    assert c["codigo"] not in str(st)  # o código nunca é devolvido de novo


async def test_ativacao_codigo_errado_unico_uso_e_login(client: AsyncClient, registrar) -> None:  # type: ignore[no-untyped-def]
    h = (await registrar())["headers"]
    aluno = await _aluno(client, h, "Ana Costa", "ana.costa2@email.com")
    c = (await client.post(f"/alunos/{aluno}/acesso-app/convite", headers=h)).json()

    errado = await client.post("/app/ativar", json={"email": c["email"], "codigo": "AAAA-AAAA", "senha": SENHA})
    assert errado.status_code == 401
    ok = await client.post("/app/ativar", json={"email": c["email"].upper(), "codigo": c["codigo"].lower(), "senha": SENHA})
    assert ok.status_code == 200 and ok.json()["aluno"]["nome"] == "Ana Costa"
    reuso = await client.post("/app/ativar", json={"email": c["email"], "codigo": c["codigo"], "senha": "outra-senha-9"})
    assert reuso.status_code == 401

    assert (await client.post("/app/login", json={"email": c["email"], "senha": SENHA})).status_code == 200
    ruim = await client.post("/app/login", json={"email": c["email"], "senha": "errada-123"})
    inexistente = await client.post("/app/login", json={"email": "ninguem@email.com", "senha": "errada-123"})
    assert ruim.status_code == inexistente.status_code == 401
    assert ruim.json() == inexistente.json()


async def test_convite_vencido_e_recusado(client: AsyncClient, registrar, owner_url: str) -> None:  # type: ignore[no-untyped-def]
    est = await registrar()
    h = est["headers"]
    aluno = await _aluno(client, h, "Ana Costa", "ana.venc@email.com")
    c = (await client.post(f"/alunos/{aluno}/acesso-app/convite", headers=h)).json()
    engine = create_async_engine(owner_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("SELECT set_config('app.current_tenant_id', :t, true)"), {"t": est["usuario"]["tenant_id"]})
        r = await conn.execute(text("UPDATE aluno_acessos SET convite_expira_em = now() - interval '1 minute' WHERE aluno_id = :a"), {"a": aluno})
        assert r.rowcount == 1
    await engine.dispose()
    assert (await client.post("/app/ativar", json={"email": c["email"], "codigo": c["codigo"], "senha": SENHA})).status_code == 401


async def test_novo_convite_zera_senha_esqueci_a_senha(client: AsyncClient, estudio: dict) -> None:
    c = (await client.post(f"/alunos/{estudio['maria']}/acesso-app/convite", headers=estudio["h"])).json()
    assert (await client.post("/app/login", json={"email": c["email"], "senha": SENHA})).status_code == 401
    assert (await client.post("/app/ativar", json={"email": c["email"], "codigo": c["codigo"], "senha": "nova-senha-456"})).status_code == 200


async def test_revogar_derruba_token_ja_emitido(client: AsyncClient, estudio: dict) -> None:
    assert (await client.get("/app/me", headers=estudio["app"])).status_code == 200
    assert (await client.delete(f"/alunos/{estudio['maria']}/acesso-app", headers=estudio["h"])).status_code == 204
    assert (await client.get("/app/me", headers=estudio["app"])).status_code == 401


async def test_aluno_inativado_perde_o_app(client: AsyncClient, estudio: dict) -> None:
    await client.patch(f"/alunos/{estudio['maria']}", headers=estudio["h"], json={"ativo": False})
    assert (await client.get("/app/me", headers=estudio["app"])).status_code == 401


# ------------------------------------------------------------------ separação de áreas


@pytest.mark.parametrize(
    ("metodo", "rota"),
    [("GET", "/alunos"), ("GET", "/estudio"), ("GET", "/planos"), ("GET", "/contratos"), ("POST", "/agenda/aulas"), ("PATCH", "/estudio")],
)
async def test_token_do_aluno_nao_abre_rotas_da_equipe(client: AsyncClient, estudio: dict, metodo: str, rota: str) -> None:
    r = await client.request(metodo, rota, headers=estudio["app"], json={})
    assert r.status_code == 403


async def test_token_da_equipe_nao_abre_o_app(client: AsyncClient, estudio: dict) -> None:
    assert (await client.get("/app/me", headers=estudio["h"])).status_code == 403


async def test_aluno_nao_ve_dados_de_outros_alunos(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    outro = await _aluno(client, h, "Pessoa Confidencial", None)
    turma = await _turma(client, h)
    await client.post(f"/agenda/aulas/{turma}/agendamentos", headers=h, json={"aluno_id": outro})
    individual_alheio = (await client.post("/agenda/aulas", headers=h, json={"inicio": _futuro(30), "tipo": "individual", "titulo": "Fisio", "aluno_id": outro})).json()
    meu_individual = (await client.post("/agenda/aulas", headers=h, json={"inicio": _futuro(31), "tipo": "individual", "titulo": "Fisio", "aluno_id": estudio["maria"]})).json()

    r = await client.get("/app/aulas", headers=estudio["app"], params={"de": _futuro(0), "ate": _futuro(24 * 10)})
    assert r.status_code == 200
    assert "Pessoa Confidencial" not in r.text
    ids = {a["id"] for a in r.json()}
    assert turma in ids and meu_individual["id"] in ids and individual_alheio["id"] not in ids
    meu = next(a for a in r.json() if a["id"] == meu_individual["id"])
    assert meu["meu_agendamento"]["status"] == "agendado"
    assert next(a for a in r.json() if a["id"] == turma)["vagas"] == 3


# ------------------------------------------------------------------ autoatendimento


async def test_agendar_pelo_app_exige_credito_e_consome(client: AsyncClient, estudio: dict) -> None:
    turma = await _turma(client, estudio["h"])
    sem = await client.post(f"/app/aulas/{turma}/agendar", headers=estudio["app"])
    assert sem.status_code == 409 and "fale com o estúdio" in sem.json()["detail"]

    await _credito(client, estudio["h"], estudio["maria"])
    assert (await client.get("/app/me", headers=estudio["app"])).json()["creditos_reposicao"] == 1
    ok = await client.post(f"/app/aulas/{turma}/agendar", headers=estudio["app"])
    assert ok.status_code == 201
    assert (await client.get("/app/me", headers=estudio["app"])).json()["creditos_reposicao"] == 0
    meus = (await client.get("/app/agendamentos", headers=estudio["app"])).json()
    assert any(m["aula_id"] == turma and m["tipo"] == "reposicao" for m in meus)


async def test_aluno_nao_agenda_em_atendimento_individual(client: AsyncClient, estudio: dict) -> None:
    await _credito(client, estudio["h"], estudio["maria"])
    ind = (await client.post("/agenda/aulas", headers=estudio["h"], json={"inicio": _futuro(40), "tipo": "individual", "titulo": "Fisio"})).json()
    assert (await client.post(f"/app/aulas/{ind['id']}/agendar", headers=estudio["app"])).status_code == 409


async def test_cancelar_so_o_proprio_agendamento(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    turma = await _turma(client, h)
    outro = await _aluno(client, h, "Outro Aluno", None)
    ag_outro = (await client.post(f"/agenda/aulas/{turma}/agendamentos", headers=h, json={"aluno_id": outro})).json()
    assert (await client.post(f"/app/agendamentos/{ag_outro['id']}/cancelar", headers=estudio["app"])).status_code == 404

    meu = (await client.post(f"/agenda/aulas/{turma}/agendamentos", headers=h, json={"aluno_id": estudio["maria"]})).json()
    r = await client.post(f"/app/agendamentos/{meu['id']}/cancelar", headers=estudio["app"])
    assert r.status_code == 200 and r.json()["credito_gerado"] is True


async def test_remarcar_no_prazo_troca_de_aula_sem_gastar_credito(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    antiga, nova = await _turma(client, h, 48), await _turma(client, h, 72)
    ag = (await client.post(f"/agenda/aulas/{antiga}/agendamentos", headers=h, json={"aluno_id": estudio["maria"]})).json()

    r = await client.post(f"/app/agendamentos/{ag['id']}/remarcar", headers=estudio["app"], json={"aula_id": nova})
    assert r.status_code == 200
    meus = {m["aula_id"]: m for m in (await client.get("/app/agendamentos", headers=estudio["app"])).json()}
    assert meus[antiga]["status"] == "cancelado_com_credito"
    assert meus[nova]["status"] == "agendado"
    assert (await client.get("/app/me", headers=estudio["app"])).json()["creditos_reposicao"] == 0


async def test_remarcar_para_turma_lotada_desfaz_tudo(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    await client.patch("/estudio", headers=h, json={"capacidade_padrao_turma": 1})
    antiga, cheia = await _turma(client, h, 48), await _turma(client, h, 72)
    ag = (await client.post(f"/agenda/aulas/{antiga}/agendamentos", headers=h, json={"aluno_id": estudio["maria"]})).json()
    outro = await _aluno(client, h, "Outro Aluno", None)
    await client.post(f"/agenda/aulas/{cheia}/agendamentos", headers=h, json={"aluno_id": outro})

    r = await client.post(f"/app/agendamentos/{ag['id']}/remarcar", headers=estudio["app"], json={"aula_id": cheia})
    assert r.status_code == 409
    meus = {m["aula_id"]: m for m in (await client.get("/app/agendamentos", headers=estudio["app"])).json()}
    assert meus[antiga]["status"] == "agendado"  # o cancelamento foi desfeito
    assert (await client.get("/app/me", headers=estudio["app"])).json()["creditos_reposicao"] == 0


async def test_remarcar_fora_do_prazo_nao_muda_nada(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    em_1h, nova = await _turma(client, h, 1), await _turma(client, h, 72)
    ag = (await client.post(f"/agenda/aulas/{em_1h}/agendamentos", headers=h, json={"aluno_id": estudio["maria"]})).json()
    r = await client.post(f"/app/agendamentos/{ag['id']}/remarcar", headers=estudio["app"], json={"aula_id": nova})
    assert r.status_code == 409 and "3h" in r.json()["detail"]
    meus = {m["aula_id"]: m for m in (await client.get("/app/agendamentos", headers=estudio["app"])).json()}
    assert meus[em_1h]["status"] == "agendado" and nova not in meus
    assert meus[em_1h]["cancela_com_credito"] is False


async def test_remarcacoes_simultaneas_do_mesmo_agendamento(client: AsyncClient, estudio: dict) -> None:
    h = estudio["h"]
    antiga = await _turma(client, h, 48)
    destinos = [await _turma(client, h, 60 + i) for i in range(3)]
    ag = (await client.post(f"/agenda/aulas/{antiga}/agendamentos", headers=h, json={"aluno_id": estudio["maria"]})).json()
    rs = await asyncio.gather(*[client.post(f"/app/agendamentos/{ag['id']}/remarcar", headers=estudio["app"], json={"aula_id": d}) for d in destinos])
    assert sorted(r.status_code for r in rs) == [200, 409, 409]
    ativos = [m for m in (await client.get("/app/agendamentos", headers=estudio["app"])).json() if m["status"] == "agendado"]
    assert len(ativos) == 1  # nunca fica com 2 aulas nem ganha crédito a mais
    assert (await client.get("/app/me", headers=estudio["app"])).json()["creditos_reposicao"] == 0


async def test_aluno_nao_agenda_aula_de_outro_estudio(client: AsyncClient, estudio: dict, registrar) -> None:  # type: ignore[no-untyped-def]
    outro = (await registrar("Studio Vizinho"))["headers"]
    aula_vizinha = await _turma(client, outro)
    await _credito(client, estudio["h"], estudio["maria"])
    assert (await client.post(f"/app/aulas/{aula_vizinha}/agendar", headers=estudio["app"])).status_code == 404
