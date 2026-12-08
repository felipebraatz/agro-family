// Tela "Minha conta": criar conta, entrar, trocar cidade e senha, culturas, sair e excluir.
// A cidade do celular (agrofamily.local, do cidade.js) nunca é apagada por esta tela.
(function () {
  const $ = (id) => document.getElementById(id);
  const statusGeral = $("status-geral");
  const vistaSemConta = $("vista-sem-conta");
  const vistaConta = $("vista-conta");

  // ---------- Conversa com o servidor ----------
  // Devolve o corpo da resposta; em erro, lança Error com a mensagem do servidor.
  async function api(metodo, caminho, corpo) {
    const opcoes = { method: metodo, credentials: "same-origin", headers: {} };
    if (corpo !== undefined) {
      opcoes.headers["Content-Type"] = "application/json";
      opcoes.body = JSON.stringify(corpo);
    }
    let resposta;
    try { resposta = await fetch(caminho, opcoes); } catch (e) { throw new Error("Sem conexão. Verifique o sinal e tente de novo."); }
    const dados = await resposta.json().catch(() => null);
    if (!resposta.ok) {
      const erro = new Error(mensagemDeErro(resposta.status, dados));
      erro.status = resposta.status;
      throw erro;
    }
    return dados;
  }

  function mensagemDeErro(status, dados) {
    const detalhe = dados && dados.detail;
    if (typeof detalhe === "string") return detalhe;
    // Erro de validação do FastAPI vem em inglês, como lista: troca por uma frase simples.
    if (status === 422) return "Confira o que foi digitado e tente de novo.";
    if (status === 429) return "Muitas tentativas. Espere um pouco e tente de novo.";
    return "Não deu certo agora. Tente de novo.";
  }

  // ---------- Mensagens ----------
  function aviso(el, texto, tipo) {
    el.textContent = texto || "";
    el.classList.toggle("erro", tipo === "erro");
    el.classList.toggle("ok", tipo === "ok");
  }
  const statusDe = (form) => form.querySelector(".status");

  // Trava o botão enquanto espera o servidor, para não mandar duas vezes.
  async function enviando(form, tarefa) {
    const botao = form.querySelector("button[type=submit]");
    if (botao) botao.disabled = true;
    try { await tarefa(); } finally { if (botao) botao.disabled = false; }
  }

  // ---------- Cidade: formato do celular <-> formato da conta ----------
  // A conta só aceita cidade com nome, UF de 2 letras e coordenadas.
  function localParaConta(local) {
    if (!local || typeof local.lat !== "number" || typeof local.lon !== "number") return null;
    const nome = local.cidade || local.nome;
    if (!nome || !local.uf || local.uf.length !== 2) return null;
    return { nome, uf: local.uf, lat: local.lat, lon: local.lon };
  }

  function cidadeDoCelularParaConta() {
    return localParaConta(CampoCidade.lerLocal());
  }

  function cidadeDaContaParaLocal(c) {
    return { nome: c.uf ? c.nome + " - " + c.uf : c.nome, cidade: c.nome, uf: c.uf, lat: c.lat, lon: c.lon };
  }

  function textoCidade(c) {
    if (!c) return "Nenhuma cidade ainda.";
    return c.uf ? c.nome + " (" + c.uf + ")" : c.nome;
  }

  function atualizarFaixa() {
    CampoCidade.mostrarFaixa($("faixa-cidade"), (local) => {
      // Trocou a cidade pelo topo: se estiver com a conta aberta, leva para a conta também.
      if (!vistaConta.hidden) salvarCidade(local);
    });
  }

  // ---------- Telas ----------
  let campoCidade = null;

  function mostrarSemConta() {
    vistaConta.hidden = true;
    vistaSemConta.hidden = false;
  }

  function mostrarConta(conta) {
    $("mostra-usuario").textContent = conta.usuario;
    $("mostra-cidade").textContent = textoCidade(conta.cidade);
    if (!campoCidade) campoCidade = CampoCidade.montar($("conta-cidade"), { aoEscolher: salvarCidade });
    if (conta.cidade) campoCidade.definir(cidadeDaContaParaLocal(conta.cidade));
    mostrarCulturas(conta.culturas || []);
    vistaSemConta.hidden = true;
    vistaConta.hidden = false;
  }

  async function carregar() {
    try {
      const conta = await api("GET", "/api/conta");
      // Celular sem cidade e conta com cidade: traz a cidade da conta para este aparelho.
      if (conta.cidade && !cidadeDoCelularParaConta()) {
        CampoCidade.salvarLocal(cidadeDaContaParaLocal(conta.cidade));
        atualizarFaixa();
      }
      mostrarConta(conta);
      return conta;
    } catch (erro) {
      if (erro.status === 401) { mostrarSemConta(); return null; }
      throw erro;
    }
  }

  // ---------- Criar conta e entrar ----------
  function lerUsuarioESenha(form, idUsuario, idSenha) {
    const usuario = $(idUsuario).value.trim();
    const senha = $(idSenha).value;
    if (!usuario || !senha) { aviso(statusDe(form), "Preencha o usuário e a senha.", "erro"); return null; }
    return { usuario, senha };
  }

  function limparFormularios() {
    document.querySelectorAll("input[type=password]").forEach((i) => { i.value = ""; });
    ["entrar-usuario", "cadastro-usuario", "cultura-nome", "cultura-area"].forEach((id) => { $(id).value = ""; });
    document.querySelectorAll(".status").forEach((s) => { if (s !== statusGeral) aviso(s, ""); });
  }

  $("form-cadastro").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const dados = lerUsuarioESenha(form, "cadastro-usuario", "cadastro-senha");
    if (!dados) return;
    if (dados.usuario.length < 3) { aviso(statusDe(form), "O usuário precisa ter pelo menos 3 letras.", "erro"); return; }
    if (dados.senha.length < 8) { aviso(statusDe(form), "A senha precisa ter pelo menos 8 caracteres.", "erro"); return; }
    enviando(form, async () => {
      try {
        aviso(statusDe(form), "Criando a conta...");
        // A conta nova já leva a cidade deste celular, se tiver.
        const cidade = cidadeDoCelularParaConta();
        await api("POST", "/api/conta/cadastro", cidade ? { ...dados, cidade } : dados);
        // O cadastro não abre a sessão: entra logo em seguida com o mesmo usuário e senha.
        await api("POST", "/api/conta/entrar", dados);
        limparFormularios();
        await carregar();
        aviso(statusGeral, "Pronto! Conta criada. Você já está dentro dela.", "ok");
      } catch (erro) {
        aviso(statusDe(form), erro.message, "erro");
      }
    });
  });

  $("form-entrar").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const dados = lerUsuarioESenha(form, "entrar-usuario", "entrar-senha");
    if (!dados) return;
    enviando(form, async () => {
      try {
        aviso(statusDe(form), "Entrando...");
        const conta = await api("POST", "/api/conta/entrar", dados);
        // Conta sem cidade e celular com cidade: manda a do celular para a conta.
        const cidade = cidadeDoCelularParaConta();
        if (!conta.cidade && cidade) await api("PUT", "/api/conta", { cidade }).catch(() => null);
        limparFormularios();
        await carregar();
        aviso(statusGeral, "Você entrou na conta.", "ok");
      } catch (erro) {
        aviso(statusDe(form), erro.message, "erro");
      }
    });
  });

  // ---------- Trocar a cidade ----------
  async function salvarCidade(local) {
    const status = $("status-cidade");
    const cidade = localParaConta(local);
    if (!cidade) { aviso(status, "Não deu para usar essa cidade. Escolha outra na lista.", "erro"); return; }
    aviso(status, "Salvando a cidade...");
    try {
      await api("PUT", "/api/conta", { cidade });
      $("mostra-cidade").textContent = textoCidade(cidade);
      atualizarFaixa();
      aviso(status, "Cidade trocada para " + textoCidade(cidade) + ".", "ok");
    } catch (erro) {
      aviso(status, erro.message, "erro");
    }
  }

  // ---------- Trocar a senha ----------
  $("form-senha").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const senhaAtual = $("senha-atual").value;
    const novaSenha = $("senha-nova").value;
    if (!senhaAtual || !novaSenha) { aviso(statusDe(form), "Preencha a senha de agora e a senha nova.", "erro"); return; }
    if (novaSenha.length < 8) { aviso(statusDe(form), "A senha nova precisa ter pelo menos 8 caracteres.", "erro"); return; }
    enviando(form, async () => {
      try {
        await api("PUT", "/api/conta", { senha_atual: senhaAtual, nova_senha: novaSenha });
        form.reset();
        aviso(statusDe(form), "Senha trocada.", "ok");
      } catch (erro) {
        aviso(statusDe(form), erro.message, "erro");
      }
    });
  });

  // ---------- Culturas ----------
  function textoArea(ha) {
    if (ha === null || ha === undefined || ha === "") return "";
    return Number(ha).toLocaleString("pt-BR") + " hectare" + (Number(ha) === 1 ? "" : "s");
  }

  function mostrarCulturas(culturas) {
    const lista = $("lista-culturas");
    if (!culturas.length) {
      const li = document.createElement("li");
      li.className = "vazio";
      li.textContent = "Nenhuma cultura ainda.";
      lista.replaceChildren(li);
      return;
    }
    lista.replaceChildren(...culturas.map((c) => {
      const li = document.createElement("li");
      const texto = document.createElement("span");
      texto.textContent = c.nome;
      const area = textoArea(c.area_ha);
      if (area) {
        const small = document.createElement("small");
        small.textContent = area;
        texto.append(small);
      }
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = "secundario";
      botao.textContent = "Remover";
      botao.setAttribute("aria-label", "Remover " + c.nome);
      botao.addEventListener("click", () => removerCultura(c, botao));
      li.append(texto, botao);
      return li;
    }));
  }

  async function recarregarCulturas() {
    const dados = await api("GET", "/api/conta/culturas");
    mostrarCulturas(Array.isArray(dados) ? dados : (dados && dados.culturas) || []);
  }

  $("form-cultura").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const status = $("status-culturas");
    const nome = $("cultura-nome").value.trim();
    const areaTexto = String($("cultura-area").value).replace(",", ".").trim();
    if (!nome) { aviso(status, "Escreva o nome da cultura.", "erro"); $("cultura-nome").focus(); return; }
    const corpo = { nome };
    if (areaTexto) {
      const area = Number(areaTexto);
      if (!(area > 0)) { aviso(status, "A área precisa ser um número maior que zero. Ex.: 2", "erro"); return; }
      corpo.area_ha = area;
    }
    enviando(form, async () => {
      try {
        await api("POST", "/api/conta/culturas", corpo);
        form.reset();
        await recarregarCulturas();
        aviso(status, nome + " adicionado.", "ok");
        $("cultura-nome").focus();
      } catch (erro) {
        aviso(status, erro.message, "erro");
      }
    });
  });

  async function removerCultura(cultura, botao) {
    const status = $("status-culturas");
    botao.disabled = true;
    try {
      await api("DELETE", "/api/conta/culturas/" + encodeURIComponent(cultura.id));
      await recarregarCulturas();
      aviso(status, cultura.nome + " removido.", "ok");
      // O botão sumiu junto com o item: devolve o foco para um lugar que existe.
      $("cultura-nome").focus();
    } catch (erro) {
      botao.disabled = false;
      aviso(status, erro.message, "erro");
    }
  }

  // ---------- Sair e excluir ----------
  // Nada da conta fica guardado no celular: basta limpar a tela. A cidade continua.
  function saiuDaConta(texto) {
    limparFormularios();
    $("lista-culturas").replaceChildren();
    mostrarSemConta();
    aviso(statusGeral, texto, "ok");
    statusGeral.scrollIntoView({ block: "center" });
  }

  $("btn-sair").addEventListener("click", async (e) => {
    const botao = e.currentTarget;
    botao.disabled = true;
    try {
      await api("POST", "/api/conta/sair");
      saiuDaConta("Você saiu da conta. A cidade continua salva neste celular.");
    } catch (erro) {
      aviso(statusGeral, erro.message, "erro");
    } finally {
      botao.disabled = false;
    }
  });

  $("form-excluir").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const senha = $("excluir-senha").value;
    if (!senha) { aviso(statusDe(form), "Digite a sua senha para excluir a conta.", "erro"); return; }
    if (!confirm("Excluir a conta para sempre? Não dá para desfazer.")) return;
    enviando(form, async () => {
      try {
        await api("DELETE", "/api/conta", { senha });
        saiuDaConta("Conta excluída. A cidade continua salva neste celular.");
      } catch (erro) {
        aviso(statusDe(form), erro.message, "erro");
      }
    });
  });

  // ---------- Início ----------
  atualizarFaixa();
  carregar()
    .then(() => aviso(statusGeral, ""))
    .catch((erro) => {
      mostrarSemConta();
      aviso(statusGeral, erro.message, "erro");
    });
})();
