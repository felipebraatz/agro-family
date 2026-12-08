// Efeito de toque: uma onda clara que cresce a partir do ponto clicado.
// O estilo da onda está em estilo.css (.onda). Funciona em botões, cartões do menu e checklist.
document.addEventListener("pointerdown", (e) => {
  const alvo = e.target.closest("button, nav a, .checklist label");
  if (!alvo || alvo.disabled) return;

  const caixa = alvo.getBoundingClientRect();
  const tamanho = Math.max(caixa.width, caixa.height);
  const onda = document.createElement("span");
  onda.className = "onda";
  onda.style.width = onda.style.height = tamanho + "px";
  onda.style.left = e.clientX - caixa.left - tamanho / 2 + "px";
  onda.style.top = e.clientY - caixa.top - tamanho / 2 + "px";
  alvo.append(onda);
  onda.addEventListener("animationend", () => onda.remove());
});

// Ícones do menu: cada traço vira "comprimento 1" para o CSS conseguir desenhá-lo do começo ao fim.
document.querySelectorAll(".icone svg *").forEach((forma) => forma.setAttribute("pathLength", "1"));

// Animações ligadas / desligadas (no menu). Sem escolha salva, vale o ajuste do aparelho.
// A escolha salva é aplicada em <html data-animacoes> pelo script no <head> de cada tela.
(function () {
  const grupo = document.getElementById("escolha-animacoes");
  if (!grupo) return;
  const raiz = document.documentElement;
  const botoes = grupo.querySelectorAll("button");

  function atualizar() {
    // Sem escolha salva, mostra marcado o que o aparelho está fazendo.
    const atual = raiz.dataset.animacoes ||
      (matchMedia("(prefers-reduced-motion: reduce)").matches ? "desligadas" : "ligadas");
    botoes.forEach((b) => {
      const marcado = b.dataset.valor === atual;
      b.setAttribute("aria-pressed", String(marcado));
      b.classList.toggle("secundario", !marcado);
    });
  }

  botoes.forEach((b) => b.addEventListener("click", () => {
    raiz.dataset.animacoes = b.dataset.valor;
    try { localStorage.setItem("agrofamily.animacoes", b.dataset.valor); } catch (e) { /* sem problema */ }
    atualizar();
  }));
  atualizar();
})();

// Modo claro / noturno: o botão troca o tema e a escolha fica guardada neste aparelho.
// O tema é aplicado em <html data-tema="escuro">; todas as cores vêm das variáveis do estilo.css.
(function () {
  const CHAVE = "agrofamily.tema";
  const raiz = document.documentElement;
  const traco = 'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"';
  const LUA = `<svg class="lua" ${traco}><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>`;
  const SOL = `<svg class="sol" ${traco}><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>`;

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "tema";
  botao.innerHTML = LUA + SOL;

  function atualizar() {
    const escuro = raiz.dataset.tema === "escuro";
    const texto = escuro ? "Voltar ao modo claro" : "Ativar o modo noturno";
    botao.setAttribute("aria-pressed", String(escuro));
    botao.setAttribute("aria-label", texto);
    botao.title = texto;
  }

  botao.addEventListener("click", () => {
    const escuro = raiz.dataset.tema !== "escuro";
    if (escuro) raiz.dataset.tema = "escuro"; else raiz.removeAttribute("data-tema");
    try { localStorage.setItem(CHAVE, escuro ? "escuro" : "claro"); } catch (e) { /* sem problema */ }
    botao.classList.remove("gira");
    void botao.offsetWidth;            // reinicia a animação
    botao.classList.add("gira");
    atualizar();
  });

  // Nas telas com topo, o botão fica no fim dele; na capa, fica no canto.
  const topo = document.querySelector(".topo-in");
  if (topo) topo.append(botao);
  else { botao.classList.add("tema-canto"); document.body.append(botao); }
  atualizar();
})();
