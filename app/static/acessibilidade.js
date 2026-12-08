// Botão de acessibilidade: fica flutuando na tela, pode ser arrastado e abre um painel
// com animações, tamanho do texto e contraste. As escolhas ficam salvas neste aparelho
// e são aplicadas em <html data-animacoes / data-texto / data-contraste> pelo script no <head> de cada tela.
(function () {
  const raiz = document.documentElement;
  const POSICAO = "agrofamily.acessibilidade.posicao";
  const OPCOES = {
    animacoes: { chave: "agrofamily.animacoes", padrao: () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "desligadas" : "ligadas") },
    texto: { chave: "agrofamily.texto", padrao: () => "normal" },
    contraste: { chave: "agrofamily.contraste", padrao: () => "normal" },
  };

  function ler(chave) { try { return localStorage.getItem(chave); } catch (e) { return null; } }
  function salvar(chave, valor) { try { localStorage.setItem(chave, valor); } catch (e) { /* sem problema */ } }
  function apagar(chave) { try { localStorage.removeItem(chave); } catch (e) { /* sem problema */ } }

  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "acess-botao";
  botao.setAttribute("aria-label", "Acessibilidade: animações, tamanho do texto e contraste");
  botao.setAttribute("aria-haspopup", "dialog");
  botao.setAttribute("aria-expanded", "false");
  botao.setAttribute("aria-controls", "acess-painel");
  botao.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="4.5" r="2"/><path d="M4.5 8.5 12 10l7.5-1.5"/><path d="M12 10v4.5"/><path d="m8.5 21 3.5-6.5 3.5 6.5"/></svg>';

  function grupo(nome, titulo, a, b) {
    return `<h3 id="acess-${nome}">${titulo}</h3>
      <div class="escolha" role="group" aria-labelledby="acess-${nome}">
        <button type="button" data-nome="${nome}" data-valor="${a[0]}">${a[1]}</button>
        <button type="button" data-nome="${nome}" data-valor="${b[0]}">${b[1]}</button>
      </div>`;
  }

  const painel = document.createElement("dialog");
  painel.id = "acess-painel";
  painel.className = "janela acess-painel";
  painel.setAttribute("aria-labelledby", "acess-titulo");
  painel.innerHTML = `<h2 id="acess-titulo">Acessibilidade</h2>
    <div class="janela-corpo">
      ${grupo("animacoes", "Animações", ["ligadas", "Ligadas"], ["desligadas", "Desligadas"])}
      ${grupo("texto", "Tamanho do texto", ["normal", "Normal"], ["maior", "Maior"])}
      ${grupo("contraste", "Contraste", ["normal", "Normal"], ["alto", "Alto"])}
    </div>
    <div class="acoes">
      <button type="button" class="secundario" data-acao="restaurar">Restaurar padrão</button>
      <button type="button" data-acao="fechar">Fechar</button>
    </div>`;

  function atualizar() {
    painel.querySelectorAll("[data-nome]").forEach((b) => {
      const atual = raiz.dataset[b.dataset.nome] || OPCOES[b.dataset.nome].padrao();
      const marcado = b.dataset.valor === atual;
      b.setAttribute("aria-pressed", String(marcado));
      b.classList.toggle("secundario", !marcado);
    });
  }

  painel.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.nome) {
      raiz.dataset[b.dataset.nome] = b.dataset.valor;
      salvar(OPCOES[b.dataset.nome].chave, b.dataset.valor);
    } else if (b.dataset.acao === "restaurar") {
      for (const nome in OPCOES) { delete raiz.dataset[nome]; apagar(OPCOES[nome].chave); }
    } else if (b.dataset.acao === "fechar") {
      painel.close();
      return;
    }
    atualizar();
  });
  // Esc também fecha (o próprio <dialog> faz isso); em qualquer caso o foco volta ao botão.
  painel.addEventListener("close", () => {
    botao.setAttribute("aria-expanded", "false");
    botao.focus();
  });

  // Posição: fica dentro da tela, mesmo depois de girar o celular ou mudar o tamanho da janela.
  function mover(x, y) {
    const margem = 8;
    const largura = document.documentElement.clientWidth;
    const altura = document.documentElement.clientHeight;
    x = Math.min(Math.max(x, margem), largura - botao.offsetWidth - margem);
    y = Math.min(Math.max(y, margem), altura - botao.offsetHeight - margem);
    botao.style.left = x + "px";
    botao.style.top = y + "px";
    botao.style.right = "auto";
    botao.style.bottom = "auto";
  }

  // Arrastar com mouse ou dedo. Só conta como arraste depois de andar alguns pixels,
  // assim um toque curto abre o painel e um arraste não abre.
  let inicio = null;
  let arrastou = false;
  botao.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    const caixa = botao.getBoundingClientRect();
    inicio = { x: e.clientX, y: e.clientY, esquerda: caixa.left, topo: caixa.top };
    arrastou = false;
    botao.setPointerCapture(e.pointerId);
  });
  botao.addEventListener("pointermove", (e) => {
    if (!inicio) return;
    const dx = e.clientX - inicio.x;
    const dy = e.clientY - inicio.y;
    if (!arrastou && Math.hypot(dx, dy) < 8) return;
    arrastou = true;
    botao.classList.add("arrastando");
    mover(inicio.esquerda + dx, inicio.topo + dy);
  });
  function soltar() {
    if (!inicio) return;
    inicio = null;
    botao.classList.remove("arrastando");
    if (arrastou) salvar(POSICAO, JSON.stringify({ x: botao.offsetLeft, y: botao.offsetTop }));
  }
  botao.addEventListener("pointerup", soltar);
  botao.addEventListener("pointercancel", soltar);
  botao.addEventListener("click", () => {
    if (arrastou) { arrastou = false; return; }
    atualizar();
    painel.showModal();
    botao.setAttribute("aria-expanded", "true");
  });

  document.body.append(botao, painel);

  function posicaoSalva() {
    try {
      const p = JSON.parse(ler(POSICAO));
      if (p && Number.isFinite(p.x) && Number.isFinite(p.y)) mover(p.x, p.y);
    } catch (e) { /* sem posição salva: fica no canto */ }
  }
  posicaoSalva();
  addEventListener("resize", () => { if (botao.style.left) mover(botao.offsetLeft, botao.offsetTop); });
})();
