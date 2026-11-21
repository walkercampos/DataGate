import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ProvedorAvisos } from "../components/ui";
import type { Aluno } from "../lib/types";
import { mockApi } from "../test/mockApi";
import AcessoAppAluno from "./AcessoAppAluno";

const ALUNO: Aluno = { id: "al1", nome: "Maria", telefone: "11987654321", email: "maria@email.com", observacoes: null, ativo: true, creditos_reposicao: 0, creditos_validade_ate: null, criado_em: "" };
const SEM = { possui_acesso: false, email: null, ativo: false, senha_criada: false, convite_pendente: false, convite_expira_em: null, ultimo_login_em: null };

describe("Acesso ao app (equipe)", () => {
  it("gera o código e mostra as instruções para o aluno", async () => {
    const m = mockApi({
      "GET /alunos/al1/acesso-app": { body: SEM },
      "POST /alunos/al1/acesso-app/convite": { status: 201, body: { email: "maria@email.com", codigo: "ABCD-2345", expira_em: "2026-11-28T12:00:00Z" } },
    });
    render(<ProvedorAvisos><AcessoAppAluno aluno={ALUNO} /></ProvedorAvisos>);
    expect(await screen.findByText("Sem acesso")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Gerar código de acesso/ }));
    expect(await screen.findByText("ABCD-2345")).toBeInTheDocument();
    expect(screen.getByText(/Primeiro acesso/)).toBeInTheDocument();
    expect(m.de("POST", "/alunos/al1/acesso-app/convite")).toHaveLength(1);
  });

  it("aluno sem e-mail não pode receber código", async () => {
    mockApi({ "GET /alunos/al1/acesso-app": { body: SEM } });
    render(<ProvedorAvisos><AcessoAppAluno aluno={{ ...ALUNO, email: null }} /></ProvedorAvisos>);
    expect(await screen.findByRole("button", { name: /Gerar código/ })).toBeDisabled();
    expect(screen.getByText(/Cadastre o e-mail/)).toBeInTheDocument();
  });

  it("aluno usando o app: mostra status e permite revogar", async () => {
    mockApi({ "GET /alunos/al1/acesso-app": { body: { ...SEM, possui_acesso: true, email: "maria@email.com", ativo: true, senha_criada: true, ultimo_login_em: "2026-11-20T12:00:00Z" } } });
    render(<ProvedorAvisos><AcessoAppAluno aluno={ALUNO} /></ProvedorAvisos>);
    expect(await screen.findByText("Usando o app")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Revogar acesso" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /esqueceu a senha/ })).toBeInTheDocument();
  });
});
