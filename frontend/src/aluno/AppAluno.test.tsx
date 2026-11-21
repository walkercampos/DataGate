import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProvedorAvisos } from "../components/ui";
import { sessao, sessaoAluno } from "../lib/api";
import type { AgendamentoApp, AlunoMe, AulaApp } from "../lib/types";
import { mockApi } from "../test/mockApi";
import AppAluno from "./AppAluno";

beforeEach(() => {
  window.history.pushState({}, "", "/aluno");
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-19T15:00:00Z")); // quinta 12:00 em SP
});
afterEach(() => { vi.useRealTimers(); window.history.pushState({}, "", "/"); });

const ME: AlunoMe = { id: "al1", nome: "Maria Souza", estudio_nome: "Studio Equilíbrio", creditos_reposicao: 1, creditos_validade_ate: "2026-12-19T15:00:00Z", antecedencia_cancelamento_horas: 3, fuso_horario: "America/Sao_Paulo" };
const AG: AgendamentoApp = { id: "g1", aula_id: "a1", titulo: "Pilates", inicio: "2026-11-23T10:00:00Z", duracao_minutos: 50, status: "agendado", tipo: "regular", cancela_com_credito: true };
const aula = (o: Partial<AulaApp>): AulaApp => ({ id: "x", titulo: "Pilates", tipo: "grupo", inicio: "2026-11-24T21:00:00Z", duracao_minutos: 50, vagas: 2, meu_agendamento: null, ...o });
const tela = () => render(<ProvedorAvisos><AppAluno /></ProvedorAvisos>);
const user = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

describe("App do aluno", () => {
  it("primeiro acesso: envia e-mail, código e senha e guarda o token do ALUNO (separado da equipe)", async () => {
    const m = mockApi({ "POST /app/ativar": { body: { access_token: "tok-aluno" } }, "GET /app/me": { body: ME }, "GET /app/agendamentos": { body: [] } });
    const u = user();
    tela();
    await u.click(screen.getByRole("tab", { name: "Primeiro acesso" }));
    await u.type(screen.getByLabelText("E-mail"), "maria@email.com");
    await u.type(screen.getByLabelText("Código do estúdio"), "abcd-2345");
    await u.type(screen.getByLabelText("Crie sua senha"), "minha-senha-123");
    await u.click(screen.getByRole("button", { name: "Ativar e entrar" }));
    expect(await screen.findByText("Olá, Maria!")).toBeInTheDocument();
    expect(m.de("POST", "/app/ativar")[0].body).toEqual({ email: "maria@email.com", codigo: "ABCD-2345", senha: "minha-senha-123" });
    expect(sessaoAluno.token()).toBe("tok-aluno");
    expect(sessao.token()).toBeNull();
  });

  it("no /aluno o cliente envia o token do aluno, nunca o da equipe", async () => {
    sessao.salvar({ access_token: "tok-equipe", token_type: "bearer", usuario: { id: "u", nome: "A", email: "a@a.com", papel: "admin", tenant_id: "t", estudio_nome: "S" } });
    sessaoAluno.salvar("tok-aluno");
    const m = mockApi({ "GET /app/me": { body: ME }, "GET /app/agendamentos": { body: [] } });
    tela();
    await screen.findByText("Olá, Maria!");
    expect(m.chamadas.every((c) => c.headers.Authorization === "Bearer tok-aluno")).toBe(true);
  });

  it("mostra créditos e próximas aulas no horário do estúdio", async () => {
    sessaoAluno.salvar("t");
    mockApi({ "GET /app/me": { body: ME }, "GET /app/agendamentos": { body: [AG, { ...AG, id: "g2", status: "cancelado_com_credito" }] } });
    tela();
    expect(await screen.findByText("1 crédito de reposição")).toBeInTheDocument();
    expect(screen.getByText("Segunda-feira, 23 de novembro")).toBeInTheDocument();
    expect(screen.getByText(/07:00 · Pilates/)).toBeInTheDocument(); // 10:00 UTC = 07:00 SP
    expect(screen.getAllByRole("button", { name: /Remarcar/ })).toHaveLength(1); // cancelada não aparece
  });

  it("sem crédito: botão de reposição desligado; fora do prazo: remarcar desligado com aviso", async () => {
    sessaoAluno.salvar("t");
    mockApi({ "GET /app/me": { body: { ...ME, creditos_reposicao: 0 } }, "GET /app/agendamentos": { body: [{ ...AG, cancela_com_credito: false }] } });
    tela();
    expect(await screen.findByRole("button", { name: /Sem créditos para repor/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Remarcar/ })).toBeDisabled();
    expect(screen.getByText(/desmarcar agora não gera crédito/)).toBeInTheDocument();
  });

  it("agendar reposição: lista só turmas com vaga que ainda não são minhas", async () => {
    sessaoAluno.salvar("t");
    const m = mockApi({
      "GET /app/me": { body: ME },
      "GET /app/agendamentos": { body: [] },
      "GET /app/aulas": { body: [
        aula({ id: "livre", inicio: "2026-11-24T21:00:00Z" }),
        aula({ id: "cheia", vagas: 0, inicio: "2026-11-24T22:00:00Z" }),
        aula({ id: "minha", meu_agendamento: { id: "g", status: "agendado", tipo: "regular" }, inicio: "2026-11-25T10:00:00Z" }),
        aula({ id: "indiv", tipo: "individual", inicio: "2026-11-25T13:00:00Z" }),
      ] },
      "POST /app/aulas/livre/agendar": { status: 201, body: { mensagem: "Aula agendada com 1 crédito de reposição.", credito_gerado: false } },
    });
    const u = user();
    tela();
    await u.click(await screen.findByRole("button", { name: /Agendar reposição/ }));
    const dialogo = await screen.findByRole("dialog");
    const opcoes = await within(dialogo).findAllByRole("button", { name: /vaga/ });
    expect(opcoes).toHaveLength(1);
    expect(opcoes[0]).toHaveTextContent("18:00"); // 21:00 UTC = 18:00 SP
    await u.click(opcoes[0]);
    expect(await screen.findByText(/Aula agendada com 1 crédito/)).toBeInTheDocument();
    expect(m.de("POST", "/app/aulas/livre/agendar")).toHaveLength(1);
  });

  it("remarcar envia só a aula nova", async () => {
    sessaoAluno.salvar("t");
    const m = mockApi({
      "GET /app/me": { body: ME }, "GET /app/agendamentos": { body: [AG] },
      "GET /app/aulas": { body: [aula({ id: "nova" })] },
      "POST /app/agendamentos/g1/remarcar": { body: { mensagem: "Aula remarcada.", credito_gerado: false } },
    });
    const u = user();
    tela();
    await u.click(await screen.findByRole("button", { name: /Remarcar/ }));
    await u.click(await within(await screen.findByRole("dialog")).findByRole("button", { name: /vaga/ }));
    expect(await screen.findByText(/Aula remarcada/)).toBeInTheDocument();
    expect(m.de("POST", "/app/agendamentos/g1/remarcar")[0].body).toEqual({ aula_id: "nova" });
  });

  it("desmarcar explica se gera crédito antes de confirmar", async () => {
    sessaoAluno.salvar("t");
    mockApi({ "GET /app/me": { body: ME }, "GET /app/agendamentos": { body: [AG] }, "POST /app/agendamentos/g1/cancelar": { body: { mensagem: "Cancelado: +1 crédito", credito_gerado: true } } });
    const u = user();
    tela();
    await u.click(await screen.findByRole("button", { name: "Desmarcar" }));
    expect(screen.getByText(/ganha 1 crédito/)).toBeInTheDocument();
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Desmarcar" }));
    expect(await screen.findByText("Cancelado: +1 crédito")).toBeInTheDocument();
  });
});
