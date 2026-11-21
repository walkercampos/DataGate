import { expect, test } from "@playwright/test";

test("app do aluno: equipe libera, aluno ativa, remarca e desmarca", async ({ page: equipe, browser, request }) => {
  const erros: string[] = [];
  const sufixo = Date.now();
  const emailEquipe = `equipe${sufixo}@studio.com.br`;
  const emailAluno = `maria${sufixo}@email.com`;

  // Preparação pela API (o mesmo caminho que a interface usa).
  const reg = await (await request.post("/api/auth/registrar", { data: { nome_estudio: "Studio App", nome: "Ana", email: emailEquipe, senha: "senha-forte-123" } })).json();
  const H = { Authorization: `Bearer ${reg.access_token}` };
  const maria = await (await request.post("/api/alunos", { headers: H, data: { nome: "Maria Souza", telefone: "11987654321", email: emailAluno } })).json();
  const em = (dias: number, hora: string) => {
    const d = new Date(Date.now() + dias * 864e5);
    return `${d.toISOString().slice(0, 10)}T${hora}:00-03:00`;
  };
  const antiga = await (await request.post("/api/agenda/aulas", { headers: H, data: { inicio: em(3, "07:00") } })).json();
  await request.post("/api/agenda/aulas", { headers: H, data: { inicio: em(4, "18:00") } });
  await request.post(`/api/agenda/aulas/${antiga.id}/agendamentos`, { headers: H, data: { aluno_id: maria.id } });

  let codigo = "";
  await test.step("equipe gera o código na ficha do aluno", async () => {
    await equipe.goto("/");
    await equipe.getByLabel("E-mail").fill(emailEquipe);
    await equipe.getByLabel("Senha").fill("senha-forte-123");
    await equipe.getByRole("button", { name: "Entrar", exact: true }).click();
    await equipe.goto(`/#/alunos/${maria.id}`);
    await equipe.getByRole("tab", { name: "App" }).click();
    await equipe.getByRole("button", { name: /Gerar código de acesso/ }).click();
    codigo = (await equipe.getByText(/^[A-Z2-9]{4}-[A-Z2-9]{4}$/).innerText()).trim();
    expect(codigo).toMatch(/^[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  });

  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const aluno = await ctx.newPage();
  aluno.on("pageerror", (e) => erros.push(e.message));

  await test.step("aluno ativa no celular", async () => {
    await aluno.goto("/aluno");
    await aluno.getByRole("tab", { name: "Primeiro acesso" }).click();
    await aluno.getByLabel("E-mail").fill(emailAluno);
    await aluno.getByLabel("Código do estúdio").fill(codigo);
    await aluno.getByLabel("Crie sua senha").fill("minha-senha-123");
    await aluno.getByRole("button", { name: "Ativar e entrar" }).click();
    await expect(aluno.getByText("Olá, Maria!")).toBeVisible();
    await expect(aluno.getByText("07:00 · Pilates", { exact: false })).toBeVisible();
    await expect(aluno.getByRole("button", { name: /Sem créditos para repor/ })).toBeDisabled();
  });

  await test.step("aluno remarca para outro horário sem gastar crédito", async () => {
    await aluno.getByRole("button", { name: /Remarcar/ }).click();
    await aluno.getByRole("dialog").getByRole("button", { name: /18:00/ }).click();
    await expect(aluno.getByRole("status").filter({ hasText: "Aula remarcada" })).toBeVisible();
    await expect(aluno.getByText(/18:00 · Pilates/)).toBeVisible();
    await expect(aluno.getByText(/07:00 · Pilates/)).toHaveCount(0);
  });

  await test.step("aluno desmarca no prazo e ganha crédito", async () => {
    await aluno.getByRole("button", { name: "Desmarcar" }).click();
    await aluno.getByRole("dialog").getByRole("button", { name: "Desmarcar" }).click();
    await expect(aluno.getByText("1 crédito de reposição")).toBeVisible();
    await expect(aluno.getByRole("button", { name: /Agendar reposição/ })).toBeEnabled();
  });

  await test.step("o token do aluno não abre a área da equipe", async () => {
    const token = await aluno.evaluate(() => localStorage.getItem("sp_aluno_token"));
    const r = await request.get("/api/alunos", { headers: { Authorization: `Bearer ${token}` } });
    expect(r.status()).toBe(403);
  });

  expect(erros).toEqual([]);
  await ctx.close();
});
