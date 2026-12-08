// Campo de cidade com sugestões enquanto a pessoa digita, e cidade salva no celular.
// Uso: CampoCidade.montar(input, { aoEscolher(local) { ... } })
(function () {
  const CHAVE_LOCAL = "agrofamily.local";
  const ESPERA_MS = 250;

  function lerLocal() {
    try { return JSON.parse(localStorage.getItem(CHAVE_LOCAL)); } catch (e) { return null; }
  }

  function salvarLocal(local) {
    try {
      localStorage.setItem(CHAVE_LOCAL, JSON.stringify(local));
      // Mantém a tela Vender no mesmo estado da cidade escolhida.
      if (local && local.uf) localStorage.setItem("agrofamily.estado", local.uf);
    } catch (e) { /* sem problema */ }
  }

  function rotulo(local) {
    if (!local) return "";
    if (local.cidade) return local.uf ? local.cidade + " (" + local.uf + ")" : local.cidade;
    return local.nome || "";
  }

  // Converte a resposta da API no formato salvo (o mesmo que as telas já usavam).
  function paraLocal(c) {
    return {
      nome: c.estado ? c.nome + " - " + c.estado : c.nome,
      cidade: c.nome,
      estado: c.estado,
      uf: c.uf,
      lat: c.latitude,
      lon: c.longitude,
    };
  }

  function semAcento(t) {
    return t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  let contador = 0;

  function montar(input, opcoes) {
    const id = "lista-cidades-" + (++contador);
    const caixa = document.createElement("div");
    caixa.className = "combo";
    input.parentNode.insertBefore(caixa, input);
    caixa.append(input);

    const lista = document.createElement("ul");
    lista.id = id;
    lista.className = "combo-lista";
    lista.setAttribute("role", "listbox");
    lista.hidden = true;
    caixa.append(lista);

    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", id);
    input.setAttribute("autocomplete", "off");
    input.setAttribute("spellcheck", "false");

    const cache = new Map();
    let itens = [];
    let ativo = -1;
    let timer = null;
    let controle = null;
    let escolhido = null;

    const salvo = lerLocal();
    if (salvo && salvo.cidade) {
      input.value = rotulo(salvo);
      escolhido = salvo;
    }

    function abrir() { lista.hidden = false; input.setAttribute("aria-expanded", "true"); }
    function fechar() {
      lista.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      ativo = -1;
    }

    function aviso(texto) {
      const li = document.createElement("li");
      li.className = "combo-aviso";
      li.textContent = texto;
      lista.replaceChildren(li);
      itens = [];
      abrir();
    }

    function marcarAtivo(indice) {
      const opcoesEl = lista.querySelectorAll("[role=option]");
      opcoesEl.forEach((el, i) => el.setAttribute("aria-selected", String(i === indice)));
      ativo = indice;
      if (indice >= 0 && opcoesEl[indice]) {
        input.setAttribute("aria-activedescendant", opcoesEl[indice].id);
        opcoesEl[indice].scrollIntoView({ block: "nearest" });
      } else {
        input.removeAttribute("aria-activedescendant");
      }
    }

    function nomeComDestaque(nome, busca) {
      const span = document.createElement("span");
      span.className = "combo-nome";
      const n = semAcento(busca.trim()).length;
      if (n && semAcento(nome).startsWith(semAcento(busca.trim()))) {
        const forte = document.createElement("strong");
        forte.textContent = nome.slice(0, n);
        span.append(forte, nome.slice(n));
      } else {
        span.textContent = nome;
      }
      return span;
    }

    function mostrar(cidades, busca) {
      if (!cidades.length) { aviso("Nenhuma cidade encontrada. Tente escrever de outro jeito."); return; }
      itens = cidades;
      lista.replaceChildren(...cidades.map((c, i) => {
        const li = document.createElement("li");
        li.id = id + "-" + i;
        li.className = "combo-opcao";
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", "false");
        const estado = document.createElement("span");
        estado.className = "combo-estado";
        estado.textContent = c.estado || "";
        const uf = document.createElement("span");
        uf.className = "combo-uf";
        uf.textContent = c.uf || "";
        const texto = document.createElement("span");
        texto.className = "combo-texto";
        texto.append(nomeComDestaque(c.nome, busca), estado);
        li.append(texto);
        if (c.uf) li.append(uf);
        li.addEventListener("pointerdown", (e) => { e.preventDefault(); escolher(i); });
        return li;
      }));
      abrir();
      marcarAtivo(-1);
    }

    async function buscar(busca) {
      const chave = semAcento(busca.trim());
      if (cache.has(chave)) { mostrar(cache.get(chave), busca); return; }
      if (controle) controle.abort();
      controle = new AbortController();
      aviso("Procurando...");
      try {
        const resposta = await fetch("/api/cidades?nome=" + encodeURIComponent(busca.trim()), { signal: controle.signal });
        if (!resposta.ok) throw new Error();
        const dados = await resposta.json();
        cache.set(chave, dados.cidades || []);
        if (semAcento(input.value.trim()) === chave) mostrar(dados.cidades || [], busca);
      } catch (e) {
        if (e.name === "AbortError") return;
        aviso("Sem conexão para buscar cidades. Verifique o sinal.");
      }
    }

    function escolher(indice) {
      const c = itens[indice];
      if (!c) return;
      escolhido = paraLocal(c);
      salvarLocal(escolhido);
      input.value = rotulo(escolhido);
      fechar();
      if (opcoes && opcoes.aoEscolher) opcoes.aoEscolher(escolhido);
    }

    input.addEventListener("input", () => {
      escolhido = null;
      clearTimeout(timer);
      const busca = input.value;
      if (busca.trim().length < 2) { fechar(); return; }
      timer = setTimeout(() => buscar(busca), ESPERA_MS);
    });

    input.addEventListener("focus", () => {
      // Ao tocar num campo já preenchido, seleciona tudo para facilitar a troca.
      if (escolhido) input.select();
    });

    input.addEventListener("keydown", (e) => {
      const aberto = !lista.hidden && itens.length > 0;
      if (e.key === "ArrowDown" && aberto) {
        e.preventDefault();
        marcarAtivo((ativo + 1) % itens.length);
      } else if (e.key === "ArrowUp" && aberto) {
        e.preventDefault();
        marcarAtivo(ativo <= 0 ? itens.length - 1 : ativo - 1);
      } else if (e.key === "Enter" && aberto) {
        e.preventDefault();
        e.stopImmediatePropagation();
        escolher(ativo >= 0 ? ativo : 0);
      } else if (e.key === "Escape" && !lista.hidden) {
        e.preventDefault();
        fechar();
      }
    });

    input.addEventListener("blur", fechar);

    return {
      escolhido: () => escolhido,
      definir(local) { escolhido = local; input.value = rotulo(local); },
      limpar() { escolhido = null; input.value = ""; fechar(); },
    };
  }

  // Sem cidade salva, manda para a tela de escolha da cidade e volta para esta depois.
  // (Não vai para a tela de login: quem já está logado seria mandado de volta ao menu, sem cidade.)
  function exigirLocal() {
    const local = lerLocal();
    if (local && local.lat !== undefined) return local;
    location.replace("/cidade?voltar=" + encodeURIComponent(location.pathname));
    return null;
  }

  const ICONE_PINO = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>';

  // Janela para trocar a cidade (criada uma vez só, na primeira vez que abre).
  let janela = null;
  function abrirJanela(aoTrocar) {
    if (!janela) {
      janela = document.createElement("dialog");
      janela.className = "janela-cidade";
      janela.setAttribute("aria-labelledby", "janela-cidade-titulo");
      janela.innerHTML =
        '<h2 id="janela-cidade-titulo">Trocar a cidade</h2>' +
        '<label for="janela-cidade-campo">Digite e escolha a cidade</label>' +
        '<input id="janela-cidade-campo" type="text" placeholder="Ex.: Cuiabá">' +
        '<button type="button" class="janela-fechar" data-acao="fechar" aria-label="Fechar">×</button>';
      document.body.append(janela);
      function concluir(local) {
        janela.close();
        if (janela.aoTrocar) janela.aoTrocar(local);
      }
      janela.campo = montar(janela.querySelector("input"), { aoEscolher: concluir });
      janela.querySelector('[data-acao="fechar"]').addEventListener("click", () => janela.close());
      // Toque fora da janela fecha.
      janela.addEventListener("click", (e) => { if (e.target === janela) janela.close(); });
    }
    janela.aoTrocar = aoTrocar;
    // Abre com o campo vazio, pronto para digitar a nova cidade.
    janela.campo.limpar();
    janela.showModal();
    janela.querySelector("input").focus();
  }

  // Mostra a cidade com o ícone; tocar nela abre a janela de troca.
  // aoTrocar(local) é chamado depois que a pessoa escolhe outra cidade.
  function mostrarFaixa(el, aoTrocar) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "cidade-atual";
    function atualizar() {
      const nome = rotulo(lerLocal()) || "Escolher cidade";
      botao.innerHTML = ICONE_PINO;
      const texto = document.createElement("span");
      texto.textContent = nome;
      botao.append(texto);
      botao.setAttribute("aria-label", "Sua cidade: " + nome + ". Toque para trocar.");
    }
    atualizar();
    botao.addEventListener("click", () => abrirJanela((local) => {
      atualizar();
      if (aoTrocar) aoTrocar(local);
    }));
    el.replaceChildren(botao);
  }

  window.CampoCidade = { montar, lerLocal, salvarLocal, rotulo, exigirLocal, mostrarFaixa };
})();
