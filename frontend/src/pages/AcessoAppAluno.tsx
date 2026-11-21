import { Copy, KeyRound, Smartphone } from "lucide-react";
import { useState } from "react";
import { Botao, Cartao, Carregando, Modal, Selo, useAvisos } from "../components/ui";
import { api } from "../lib/api";
import { fmtData, fmtDataHora } from "../lib/datas";
import { useApi } from "../lib/hooks";
import type { AcessoApp, Aluno, Convite } from "../lib/types";

/** Na ficha do aluno: liberar o app (código de convite), ver o status e revogar. */
export default function AcessoAppAluno({ aluno }: { aluno: Aluno }) {
  const q = useApi<AcessoApp>(`/alunos/${aluno.id}/acesso-app`);
  const [convite, setConvite] = useState<Convite | null>(null);
  const [gerando, setGerando] = useState(false);
  const { avisar, erro, confirmar } = useAvisos();
  const link = `${window.location.origin}/aluno`;

  const gerar = async () => {
    setGerando(true);
    try { setConvite(await api<Convite>(`/alunos/${aluno.id}/acesso-app/convite`, { method: "POST" })); void q.recarregar(); }
    catch (e) { erro(e); } finally { setGerando(false); }
  };
  const revogar = () => confirmar({
    titulo: "Revogar o acesso ao app?", perigo: true, botao: "Revogar",
    texto: "O aluno sai do app na hora e não consegue mais entrar até você gerar um novo código.",
    acao: async () => {
      try { await api(`/alunos/${aluno.id}/acesso-app`, { method: "DELETE" }); avisar("sucesso", "Acesso revogado."); void q.recarregar(); } catch (e) { erro(e); }
    },
  });

  if (!q.data) return <Carregando />;
  const a = q.data;
  const situacao = !a.possui_acesso || !a.ativo
    ? <Selo>Sem acesso</Selo>
    : a.senha_criada ? <Selo cor="verde">Usando o app</Selo> : <Selo cor="laranja">Convite pendente</Selo>;

  return (
    <Cartao className="space-y-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-50 text-brand-700"><Smartphone className="h-5 w-5" /></div>
          <div>
            <p className="font-semibold text-slate-900">App do aluno</p>
            <p className="text-sm text-slate-500">Agendar, desmarcar e remarcar sem mensagem no WhatsApp</p>
          </div>
        </div>
        {situacao}
      </div>
      {a.possui_acesso && a.ativo && (
        <ul className="space-y-1 text-sm text-slate-600">
          <li>Login: <b>{a.email}</b></li>
          {a.ultimo_login_em && <li>Último acesso: {fmtDataHora(a.ultimo_login_em)}</li>}
          {a.convite_pendente && a.convite_expira_em && <li>Código válido até {fmtData(a.convite_expira_em)}</li>}
        </ul>
      )}
      {!aluno.email && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800">Cadastre o e-mail do aluno (botão Editar) para liberar o app.</p>}
      <div className="flex flex-wrap gap-2">
        <Botao onClick={gerar} carregando={gerando} disabled={!aluno.email || !aluno.ativo}>
          <KeyRound className="h-4 w-4" /> {a.senha_criada && a.ativo ? "Gerar novo código (esqueceu a senha)" : "Gerar código de acesso"}
        </Botao>
        {a.possui_acesso && a.ativo && <Botao variante="fantasma" className="text-red-600" onClick={revogar}>Revogar acesso</Botao>}
      </div>

      <Modal aberto={!!convite} onFechar={() => setConvite(null)} titulo="Código de acesso" subtitulo="Anote agora: por segurança ele não aparece de novo.">
        {convite && (
          <div className="space-y-4 text-center">
            <p className="rounded-2xl bg-brand-50 py-5 font-mono text-4xl font-bold tracking-widest text-brand-800">{convite.codigo}</p>
            <div className="space-y-1 text-sm text-slate-600">
              <p>1. O aluno abre <b className="break-all">{link}</b></p>
              <p>2. Toca em <b>Primeiro acesso</b> e usa o e-mail <b>{convite.email}</b></p>
              <p>3. Digita o código e cria a própria senha</p>
              <p className="text-xs text-slate-500">Válido até {fmtData(convite.expira_em)}.</p>
            </div>
            <Botao variante="secundario" className="w-full" onClick={async () => {
              const texto = `Seu acesso ao app do estúdio: abra ${link}, toque em "Primeiro acesso", use o e-mail ${convite.email} e o código ${convite.codigo}.`;
              try { await navigator.clipboard.writeText(texto); avisar("sucesso", "Mensagem copiada! Cole no WhatsApp ou e-mail do aluno."); } catch { avisar("alerta", "Não foi possível copiar automaticamente."); }
            }}><Copy className="h-4 w-4" /> Copiar mensagem para o aluno</Botao>
          </div>
        )}
      </Modal>
    </Cartao>
  );
}
