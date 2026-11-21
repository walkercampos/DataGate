import { CalendarPlus, CalendarX2, LogOut, Repeat, Ticket } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Abas, Botao, Campo, Cartao, Carregando, Input, Modal, Selo, Vazio, cx, useAvisos } from "../components/ui";
import { api, sessaoAluno, setOnUnauthorized } from "../lib/api";
import { DIAS_LONGOS, chaveDia, fmtData, fmtDiaLongo, fmtHora, setFuso } from "../lib/datas";
import { useApi } from "../lib/hooks";
import type { Acao, AgendamentoApp, AlunoMe, AulaApp } from "../lib/types";

/** App do aluno: mobile first, sem nada da área da equipe. */
export default function AppAluno() {
  const [logado, setLogado] = useState(!!sessaoAluno.token());
  const sair = useCallback(() => { sessaoAluno.limpar(); setLogado(false); }, []);
  useEffect(() => { setOnUnauthorized(sair); }, [sair]);

  return (
    <div className="min-h-full bg-gradient-to-b from-brand-50 to-slate-50">
      <div className="mx-auto max-w-md px-4 py-6">
        {logado ? <Inicio sair={sair} /> : <Entrar onEntrar={() => setLogado(true)} />}
      </div>
    </div>
  );
}

function Entrar({ onEntrar }: { onEntrar: () => void }) {
  const [aba, setAba] = useState<"entrar" | "primeiro">("entrar");
  const [f, setF] = useState({ email: "", senha: "", codigo: "" });
  const [enviando, setEnviando] = useState(false);
  const { erro } = useAvisos();

  const enviar = async (e: React.FormEvent) => {
    e.preventDefault();
    setEnviando(true);
    try {
      const r = aba === "entrar"
        ? await api<{ access_token: string }>("/app/login", { method: "POST", body: { email: f.email, senha: f.senha } })
        : await api<{ access_token: string }>("/app/ativar", { method: "POST", body: { email: f.email, codigo: f.codigo, senha: f.senha } });
      sessaoAluno.salvar(r.access_token);
      onEntrar();
    } catch (e) { erro(e); } finally { setEnviando(false); }
  };

  return (
    <div className="pt-6">
      <div className="mb-6 text-center">
        <div className="text-5xl">🧘</div>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">Minhas aulas</h1>
        <p className="text-sm text-slate-500">Agende, desmarque e remarque suas aulas</p>
      </div>
      <Cartao className="p-5">
        <Abas abas={[{ id: "entrar", rotulo: "Entrar" }, { id: "primeiro", rotulo: "Primeiro acesso" }]} ativa={aba} onChange={setAba} />
        <form onSubmit={enviar} className="mt-5 space-y-4">
          <Campo rotulo="E-mail"><Input type="email" required autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Campo>
          {aba === "primeiro" && (
            <Campo rotulo="Código do estúdio" dica="O estúdio te passa um código como ABCD-1234 (vale 7 dias).">
              <Input required autoCapitalize="characters" placeholder="ABCD-1234" value={f.codigo} onChange={(e) => setF({ ...f, codigo: e.target.value.toUpperCase() })} />
            </Campo>
          )}
          <Campo rotulo={aba === "primeiro" ? "Crie sua senha" : "Senha"} dica={aba === "primeiro" ? "Mínimo de 8 caracteres" : undefined}>
            <Input type="password" required minLength={aba === "primeiro" ? 8 : 1} autoComplete={aba === "primeiro" ? "new-password" : "current-password"} value={f.senha} onChange={(e) => setF({ ...f, senha: e.target.value })} />
          </Campo>
          <Botao type="submit" className="w-full" carregando={enviando}>{aba === "entrar" ? "Entrar" : "Ativar e entrar"}</Botao>
        </form>
      </Cartao>
    </div>
  );
}

function Inicio({ sair }: { sair: () => void }) {
  const me = useApi<AlunoMe>("/app/me");
  const ags = useApi<AgendamentoApp[]>("/app/agendamentos");
  const [escolher, setEscolher] = useState<{ modo: "agendar" } | { modo: "remarcar"; de: AgendamentoApp } | null>(null);
  const { avisar, erro, confirmar } = useAvisos();
  const recarregar = () => { void me.recarregar(); void ags.recarregar(); };

  if (!me.data || !ags.data) return <Carregando />;
  setFuso(me.data.fuso_horario); // horários sempre no fuso do estúdio
  const agora = new Date();
  const proximas = ags.data.filter((a) => a.status === "agendado" && new Date(a.inicio) > agora);
  const creditos = me.data.creditos_reposicao;
  const horas = me.data.antecedencia_cancelamento_horas;

  const cancelar = (a: AgendamentoApp) => confirmar({
    titulo: "Desmarcar esta aula?", botao: "Desmarcar", perigo: true,
    texto: a.cancela_com_credito
      ? `Você está dentro do prazo (${horas}h antes): ganha 1 crédito para repor em outro horário.`
      : `Faltam menos de ${horas}h: desmarcando agora você perde a aula (sem crédito).`,
    acao: async () => {
      try {
        const r = await api<Acao>(`/app/agendamentos/${a.id}/cancelar`, { method: "POST" });
        avisar(r.credito_gerado ? "sucesso" : "alerta", r.mensagem);
        recarregar();
      } catch (e) { erro(e); }
    },
  });

  return (
    <div className="space-y-5">
      <header className="flex items-start justify-between">
        <div>
          <p className="text-sm text-slate-500">{me.data.estudio_nome}</p>
          <h1 className="text-2xl font-bold text-slate-900">Olá, {me.data.nome.split(" ")[0]}!</h1>
        </div>
        <button onClick={sair} className="rounded-full p-2 text-slate-500 hover:bg-white" aria-label="Sair"><LogOut className="h-5 w-5" /></button>
      </header>

      <Cartao className="flex items-center gap-4 p-4">
        <div className={cx("flex h-12 w-12 items-center justify-center rounded-2xl", creditos ? "bg-violet-100 text-violet-700" : "bg-slate-100 text-slate-400")}>
          <Ticket className="h-6 w-6" />
        </div>
        <div className="flex-1">
          <p className="font-semibold text-slate-900">{creditos} crédito{creditos === 1 ? "" : "s"} de reposição</p>
          <p className="text-xs text-slate-500">
            {creditos && me.data.creditos_validade_ate ? `Válido(s) até ${fmtData(me.data.creditos_validade_ate)}` : `Desmarque com ${horas}h de antecedência para ganhar crédito`}
          </p>
        </div>
      </Cartao>
      <Botao className="w-full" disabled={!creditos} onClick={() => setEscolher({ modo: "agendar" })}>
        <CalendarPlus className="h-4 w-4" /> {creditos ? "Agendar reposição" : "Sem créditos para repor"}
      </Botao>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold tracking-wide text-slate-500 uppercase">Próximas aulas</h2>
        {proximas.length === 0 ? (
          <Vazio icone={<CalendarX2 className="h-6 w-6" />} titulo="Nenhuma aula marcada" texto="Suas aulas do plano aparecem aqui." />
        ) : proximas.map((a) => (
          <Cartao key={a.id} className="p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-slate-900">{fmtDiaLongo(a.inicio)}</p>
                <p className="text-sm text-slate-600">{fmtHora(a.inicio)} · {a.titulo} · {a.duracao_minutos} min</p>
              </div>
              {a.tipo === "reposicao" && <Selo cor="roxo">Reposição</Selo>}
            </div>
            <div className="mt-3 flex gap-2">
              <Botao tamanho="sm" variante="secundario" className="flex-1" disabled={!a.cancela_com_credito} onClick={() => setEscolher({ modo: "remarcar", de: a })}
                title={a.cancela_com_credito ? undefined : `Remarcação só com ${horas}h de antecedência`}>
                <Repeat className="h-4 w-4" /> Remarcar
              </Botao>
              <Botao tamanho="sm" variante="fantasma" className="flex-1 text-red-600" onClick={() => cancelar(a)}>Desmarcar</Botao>
            </div>
            {!a.cancela_com_credito && <p className="mt-2 text-xs text-amber-700">Menos de {horas}h para a aula: desmarcar agora não gera crédito.</p>}
          </Cartao>
        ))}
      </section>

      {escolher && (
        <EscolherHorario
          titulo={escolher.modo === "agendar" ? "Agendar reposição" : "Remarcar para…"}
          subtitulo={escolher.modo === "agendar" ? "Usa 1 crédito de reposição." : `Sai de ${fmtDiaLongo(escolher.de.inicio)}, ${fmtHora(escolher.de.inicio)}. Não gasta crédito.`}
          onFechar={() => setEscolher(null)}
          onEscolher={async (aula) => {
            try {
              const r = escolher.modo === "agendar"
                ? await api<Acao>(`/app/aulas/${aula.id}/agendar`, { method: "POST" })
                : await api<Acao>(`/app/agendamentos/${escolher.de.id}/remarcar`, { method: "POST", body: { aula_id: aula.id } });
              avisar("sucesso", `${r.mensagem} ${fmtDiaLongo(aula.inicio)}, ${fmtHora(aula.inicio)}.`);
              setEscolher(null);
              recarregar();
            } catch (e) { erro(e); }
          }}
        />
      )}
    </div>
  );
}

function EscolherHorario({ titulo, subtitulo, onFechar, onEscolher }: {
  titulo: string; subtitulo: string; onFechar: () => void; onEscolher: (a: AulaApp) => Promise<void>;
}) {
  const [periodo] = useState(() => { const de = new Date(); const ate = new Date(de.getTime() + 14 * 864e5); return { de: de.toISOString(), ate: ate.toISOString() }; });
  const q = useApi<AulaApp[]>("/app/aulas", periodo);
  const [enviando, setEnviando] = useState<string | null>(null);
  const livres = (q.data ?? []).filter((a) => a.tipo === "grupo" && a.vagas > 0 && !a.meu_agendamento && new Date(a.inicio) > new Date());
  const dias = [...new Set(livres.map((a) => chaveDia(a.inicio)))];

  return (
    <Modal aberto onFechar={onFechar} titulo={titulo} subtitulo={subtitulo}>
      {!q.data ? <Carregando /> : livres.length === 0 ? (
        <Vazio titulo="Nenhum horário com vaga" texto="Não há turmas com vaga nos próximos 14 dias." />
      ) : (
        <div className="space-y-4">
          {dias.map((d) => {
            const doDia = livres.filter((a) => chaveDia(a.inicio) === d);
            return (
              <div key={d}>
                <p className="mb-2 text-xs font-bold tracking-wide text-slate-500 uppercase">{DIAS_LONGOS[(new Date(`${d}T12:00:00`).getDay() + 6) % 7]} · {d.split("-").reverse().slice(0, 2).join("/")}</p>
                <div className="grid grid-cols-2 gap-2">
                  {doDia.map((a) => (
                    <button key={a.id} disabled={!!enviando} onClick={async () => { setEnviando(a.id); try { await onEscolher(a); } finally { setEnviando(null); } }}
                      className="rounded-xl border border-slate-200 bg-white p-3 text-left transition hover:border-brand-400 hover:bg-brand-50 disabled:opacity-50 cursor-pointer">
                      <span className="block font-semibold text-slate-900">{fmtHora(a.inicio)}</span>
                      <span className="block text-xs text-slate-500">{a.titulo} · {a.vagas} vaga{a.vagas > 1 ? "s" : ""}</span>
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Modal>
  );
}
