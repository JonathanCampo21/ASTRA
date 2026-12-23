# ASTRA — sua IA local que aprende com a internet

ASTRA roda **no seu computador**, com um modelo de linguagem aberto (via [Ollama](https://ollama.com)).
Ela estuda sozinha os temas que você escolher na internet, guarda o que aprendeu numa memória
de longo prazo, conversa com personalidade própria, percebe seu humor, usa ferramentas e
lembra de você entre as conversas. Tem uma **interface visual** no navegador e um **acervo**:
uma pasta com os seus documentos que ela consulta sempre que precisa.
Nada sai do seu PC, exceto as buscas na web.

![Interface da ASTRA](docs/interface.png)

```
 Internet ──► Coletor (busca + extração de texto) ──► Memória vetorial (Chroma)
                                                            │
 Você ──► Leitura de humor/intenção ──► ASTRA (modelo local no Ollama) ◄──┘
                                          │   ▲
                                          ▼   │
                               Ferramentas (buscar, ler página, calcular,
                               lembrar de você, arquivos, plugins...)
```

## O que ela faz

| Recurso | Como funciona |
|---|---|
| **Interface visual** | `servidor` abre a ASTRA no navegador: um orbe animado que muda de cor com o seu humor e reage quando ela pensa, usa ferramentas e fala. Mostra fontes, raciocínio e pode ler as respostas em voz alta. |
| **Computador, celular e TV** | A ASTRA roda no PC e abre em qualquer aparelho da casa pelo navegador: QR code para o celular, **modo TV** com letras grandes e a mesma conversa ao vivo em todos. No PC ela vira app com ícone próprio e pode iniciar junto com o Windows. |
| **Acervo (seus documentos)** | Uma pasta (no PC, em outro disco ou na rede) com PDF, Word (.docx e .doc), Excel (.xlsx e .xls), PowerPoint, LibreOffice (.odt/.ods/.odp), RTF, e-books (.epub), e-mails (.eml e .msg), CSV, textos, código e qualquer outro arquivo de texto... Ela lê tudo, busca ali sempre que a pergunta tem a ver e cita o arquivo. Dá para enviar arquivos pela interface e pedir para ela anotar coisas. |
| **Aprende com a internet** | `aprender` pesquisa cada tema do `config.yaml`, baixa as páginas, extrai só o texto útil e guarda na memória. `auto` repete isso de tempos em tempos. |
| **Memória de longo prazo (RAG)** | Cada resposta consulta a memória e cita as fontes como [1], [2]. |
| **Personalidade** | Definida no `config.yaml`. Ela também pode **absorver** uma personalidade de um texto (`persona --absorver arquivo.txt`). |
| **Lembra de você** | Anota fatos e preferências seus durante a conversa (e revisa a conversa a cada N mensagens). Fica em `data/persona.json`. |
| **Lê o humor de quem pergunta** | Antes de responder, classifica humor (alegre, irritado, triste, ansioso, brincalhão...), intenção e complexidade, e ajusta o tom e o tamanho da resposta. |
| **Raciocina passo a passo** | Em perguntas complexas liga o modo "pensar" do modelo (Qwen3 e outros suportam). `/pensar` no chat mostra o raciocínio. |
| **Ferramentas (agente)** | Decide sozinha quando pesquisar na web, ler uma página, estudar um assunto, calcular, ver data/hora, ler/salvar arquivos, executar Python (desligado por padrão). |
| **Conversas separadas** | Cada aparelho tem a sua conversa. **Nova conversa** começa outra sem apagar a anterior, e o painel **Conversas** guarda todas (abrir, renomear, apagar), em qualquer aparelho. A TV acompanha ao vivo quem estiver perguntando. |
| **Conversa por voz** | Clique no 🎙️ e fale: ela responde falando e volta a ouvir sozinha, como uma conversa. Silêncio ou `Esc` encerra. |
| **Lembretes** | "Me lembra de ligar pro cliente amanhã às 9h": na hora, aparece um aviso em todos os aparelhos abertos (e ela fala, se a voz estiver ligada). |
| **Obsidian** | Lê o seu vault, busca nas notas, cria notas novas e escreve na nota do dia. As fontes abrem direto no Obsidian. |
| **Controle do PC (Windows)** | Abre programas e sites, controla a música (tocar/pausar, próxima, volume) e bloqueia o PC. |
| **Notícias e resumo do dia** | "Me dá o resumo do dia": data, clima da sua cidade, lembretes de hoje e as principais notícias. |
| **Plugins** | Qualquer `.py` em `plugins/` vira ferramenta nova. Veja `plugins/exemplo_cotacao.py`. |
| **Fine-tuning (opcional)** | Gera perguntas/respostas do que aprendeu e treina um LoRA (Unsloth), que vira um modelo novo no Ollama. |

## Seja realista: limites de uma IA local

- **Não é um ChatGPT/Claude em casa.** Modelos que cabem num PC (4B a 30B parâmetros) são bem
  bons, mas erram mais, raciocinam menos e seguem instruções pior que os grandes da nuvem.
  Quanto mais VRAM, melhor o modelo que você consegue rodar.
- **"Aprender da internet" aqui = ler e guardar na memória (RAG)**, não re-treinar o cérebro.
  É o jeito mais eficaz e barato. O fine-tuning é opcional e serve mais para estilo/personalidade
  do que para "decorar" fatos.
- **Leitura de humor é uma estimativa** feita pelo próprio modelo a partir do texto. Ela erra,
  principalmente com ironia.
- **Não tem consciência nem sentimentos.** A personalidade é um conjunto de instruções e memórias.
- **Ela pode aprender coisa errada** da internet. Escolha bem os temas, bloqueie sites ruins
  em `dominios_bloqueados` e use `urls_fixas` para fontes confiáveis.
- **Imagens, microfone e geração de imagem** ainda não estão aqui (próximos passos naturais:
  modelos de visão como `gemma3`/`qwen2.5vl`, Whisper para ouvir, Stable Diffusion para imagens).
  A voz da interface usa as vozes do próprio sistema.
- **A conversa é uma só para a casa toda**: todos os aparelhos conectados veem a mesma conversa.
  Ela é pensada para uma pessoa (ou uma família), não para vários usuários separados.
- **O PC precisa estar ligado** para os outros aparelhos usarem a ASTRA.
- **Respeite os sites**: a coleta obedece ao `robots.txt` e faz pausas entre páginas. Não use
  para copiar conteúdo protegido.

## Do que você precisa

- Windows 10/11 ou Linux (macOS também funciona, mas não foi o foco).
- Python 3.10 ou mais novo.
- Pelo menos 8 GB de RAM (16 GB recomendado) e ~10 GB livres no disco.
- GPU é opcional. Com NVIDIA fica muito mais rápido. AMD funciona pelo Ollama em muitos modelos.

### Qual modelo usar (perfil)

O `perfil: auto` detecta sua GPU NVIDIA e escolhe sozinho. Para escolher na mão, edite `config.yaml`:

| perfil | VRAM | modelo | exemplos de placa |
|---|---|---|---|
| `cpu` | sem GPU | `qwen3:1.7b` | qualquer PC (lento) |
| `4gb` | 4 GB | `qwen3:4b-instruct-2507-q4_K_M` | GTX 1650, RTX 3050 4GB |
| `6gb` | 6 GB | `qwen3:4b-instruct-2507-q4_K_M` | RTX 2060, 3050 6GB |
| `8gb` | 8 GB | `qwen3:8b` | RTX 3060 Ti, 3070, 4060 |
| `12gb` | 12 GB | `qwen3:14b` | RTX 3060 12GB, 4070 |
| `16gb` | 16 GB | `qwen3:14b` | RTX 4060 Ti 16GB, 4080 |
| `24gb` | 24 GB+ | `qwen3:30b` | RTX 3090, 4090 |

Nos perfis de 4 e 6 GB usamos a versão *instruct* do Qwen3 4B, que responde direto. O `qwen3:4b`
comum pensa sempre antes de responder (mais lento); se usar ele, a ASTRA esconde esse rascunho em
"💭 raciocínio".

Quer outro modelo? Ponha em `modelo_chat`, por exemplo `llama3.1:8b`, `mistral:7b` ou `gemma3:12b`.
Para usar ferramentas, prefira modelos com suporte a *tools* (Qwen3, Llama 3.1+, Mistral).

## Instalação no Windows

1. **Instale o Python 3.12**: <https://www.python.org/downloads/> (marque **"Add python.exe to PATH"**).
2. **Instale o Ollama**: <https://ollama.com/download/windows> e abra o app (ícone perto do relógio).
3. Baixe/descompacte a pasta `astra` onde quiser, por exemplo `C:\astra`.
4. Abra o **PowerShell** nessa pasta (Shift + botão direito > "Abrir janela do PowerShell aqui") e rode:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\instalar_windows.ps1
   ```

   O script cria o ambiente virtual, instala as dependências, mostra o diagnóstico da sua GPU
   e baixa os modelos certos.

5. Use: dê dois cliques em **`Abrir ASTRA.bat`** (abre a interface no navegador) ou, no PowerShell:

   ```powershell
   .\astra.bat servidor        # interface visual
   .\astra.bat aprender        # estuda os temas do config.yaml
   .\astra.bat chat            # conversa pelo terminal
   ```

<details><summary>Instalação manual (se o script der problema)</summary>

```powershell
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python -m astra doctor
python -m astra instalar
```
</details>

## Instalação no Linux

```bash
cd astra
bash scripts/instalar_linux.sh
```

O script instala o Ollama (se faltar), cria o `.venv`, instala tudo e baixa os modelos. Depois:

```bash
./astra.sh aprender
./astra.sh chat
```

<details><summary>Instalação manual</summary>

```bash
curl -fsSL https://ollama.com/install.sh | sh     # instala o Ollama
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m astra doctor
python -m astra instalar
```
</details>

## Como usar

> No Windows troque `./astra.sh` por `.\astra.bat`. Com o `.venv` ativado, `python -m astra` também funciona.

```bash
./astra.sh servidor                       # abre a interface visual em http://localhost:8800
./astra.sh acervo sincronizar             # lê os arquivos novos/alterados da pasta do acervo
./astra.sh acervo buscar "contrato"       # procura nos seus documentos
./astra.sh doctor                         # checa GPU, Ollama e modelos
./astra.sh aprender                       # estuda todos os temas do config.yaml
./astra.sh aprender -t "energia solar"    # estuda um tema específico
./astra.sh auto                           # fica aprendendo a cada 6 h (deixe a janela aberta)
./astra.sh ensinar minhas_notas/          # ensina seus arquivos .txt/.md
./astra.sh chat                           # conversa
./astra.sh perguntar "o que é um buraco negro?"
./astra.sh stats                          # o que ela já sabe
./astra.sh persona --absorver exemplos/personalidade_exemplo.txt
./astra.sh persona --resetar
```

Dentro do chat: `/lembrar <fato>`, `/esquecer <palavra>`, `/aprender <tema>`, `/persona`,
`/memoria`, `/pensar`, `/nova`, `/sair`.

## Interface visual

```bash
./astra.sh servidor            # Windows: .\astra.bat servidor  (ou dois cliques em "Abrir ASTRA.bat")
```

Abre `http://localhost:8800` no navegador. Lá você tem:

- **A rede neural 3D da ASTRA**: uma esfera de neurônios que gira e dispara sinais. Muda de cor
  conforme o humor que ela percebe em você (dourado = alegre, violeta = curioso, rosa = brincalhão,
  azul profundo = triste, verde-água = ansioso, vermelho = irritado, cinza = cansado) e acelera
  quando ela pensa, usa uma ferramenta ou fala. Dá para girar arrastando; dois cliques "cutucam" a rede.
- **Conversa em tempo real**, com o que ela está fazendo enquanto pensa, o raciocínio (quando o
  modelo pensa) e as fontes clicáveis: as do acervo abrem o seu arquivo. Cada resposta tem
  **Copiar** e **Ouvir**.
- **Voz**: lê as respostas em voz alta com a voz do próprio Windows (offline).
- **NAS**: envie, organize em pastas, baixe e apague arquivos de qualquer aparelho.
- **Claude**: o botão na caixa de texto manda só aquela mensagem para o Claude.

### Mexendo na interface (React)

A interface é feita em **React + TypeScript** (pasta `frontend/`). A versão pronta já vem montada
em `astra/web/`, então **para usar a ASTRA você não precisa de Node.js**. Só para mudar a interface:

```bash
cd frontend
npm install
npm run dev      # abre em http://localhost:5173 e recarrega sozinho; a ASTRA precisa estar rodando (porta 8800)
npm run build    # gera a versão pronta em astra/web/
```

## Computador, celular e TV

A ASTRA roda no seu PC. Os outros aparelhos da casa abrem ela pelo navegador, sem instalar nada,
e **todos veem a mesma conversa ao vivo**: pergunte pelo celular e a resposta aparece na TV.

### No computador

- **Como app**: no Edge ou no Chrome, com a ASTRA aberta, clique no ícone de instalar na barra de
  endereço (ou menu ⋯ → *Aplicativos* → *Instalar*). Ela ganha janela e ícone próprios.
- **Iniciar junto com o Windows**:

  ```powershell
  .\astra.bat windows instalar          # só neste PC
  .\astra.bat windows instalar --rede   # já aberta para celular e TV (precisa de senha)
  .\astra.bat windows remover           # desfaz
  ```

  Ela passa a rodar escondida (sem janela preta) quando você entra no Windows, e aparece um
  atalho **ASTRA** na área de trabalho. O registro fica em `data/servidor.log`.

### Liberar para a rede da casa (uma vez)

1. No `config.yaml`, escolha uma senha:

   ```yaml
   servidor:
     senha: "uma-senha-sua"
   ```

2. Abra com `.\astra.bat servidor --rede` (ou use `windows instalar --rede`).
3. Na primeira vez, o Windows pergunta se libera o acesso: marque **Redes privadas**.

Sem senha, a ASTRA se recusa a abrir para a rede.

### No celular

Na interface do PC, clique em **📱 Aparelhos** e aponte a câmera do celular para o QR code:
ele já entra com a senha. Para virar app: no Android, menu ⋮ → *Adicionar à tela inicial*;
no iPhone, Safari → *Compartilhar* → *Adicionar à Tela de Início*.
Para falar em vez de digitar, use o microfone do próprio teclado do celular.

### Na TV

Abra o navegador da TV e digite o endereço que aparece em **📱 Aparelhos**, terminando em `/tv`
(ex.: `http://192.168.0.10:8800/tv`).

- **Samsung**: app *Internet*. **LG**: *Navegador da Web*.
- **Android TV / Google TV / Fire TV**: instale um navegador, como o *TV Bro* ou o *Silk*.
- O modo TV mostra o orbe grande e a conversa em letras grandes. Dá para usar com o controle
  remoto, mas o mais prático é perguntar pelo celular e ver a resposta no telão.
- Ligue **🔊 Voz** na TV para ela ler as respostas pelas caixas de som da TV.

### Fora de casa (de qualquer lugar com internet)

Para usar a ASTRA na rua sem abrir portas no roteador, use o [Tailscale](https://tailscale.com)
(gratuito para uso pessoal). Ele cria uma rede privada só entre os **seus** aparelhos.

1. Instale o Tailscale no PC (tailscale.com/download) e entre com uma conta (Google serve).
2. Instale o app **Tailscale** no celular e entre com **a mesma conta**.
3. No painel do Tailscale (login.tailscale.com → DNS), ative **MagicDNS** e **HTTPS Certificates** (uma vez só).
4. No PC, com a ASTRA rodando:

   ```powershell
   .\astra.bat remoto ligar      # mostra o endereço https://seu-pc.xxxx.ts.net
   .\astra.bat remoto status     # vê se está ligado
   .\astra.bat remoto desligar
   ```

Abra esse endereço no celular, de qualquer lugar (4G, outro Wi-Fi), com o Tailscale ligado no celular.
Como é **https**, o microfone do celular também funciona e ela vira um app completo.
O PC de casa precisa estar ligado e com a ASTRA aberta. **Não** redirecione a porta 8800 no roteador:
a ASTRA não foi feita para ficar exposta na internet.

## Voz, lembretes, Obsidian e controle do PC

**Conversa por voz.** O botão 🎙️ ao lado da caixa de texto usa o reconhecimento de voz do navegador
(Chrome e Edge no PC, Chrome no Android, Safari no iPhone; o Firefox não tem). Ela mostra o que está
ouvindo, envia quando você para de falar, responde em voz alta e volta a ouvir. Fique em silêncio ou
aperte `Esc` para encerrar. No PC funciona em `localhost`; no celular, só pelo endereço `https` do Tailscale
(em `http://192.168...` o navegador bloqueia o microfone).

**Voz natural.** As respostas faladas usam uma voz neural (a mesma do "Ler em voz alta" do Edge), que soa como
uma pessoa. Precisa de internet: o texto da resposta passa pelo serviço de voz da Microsoft para virar áudio
(o resto continua no seu PC). Sem internet, ela usa a voz do aparelho. No `config.yaml`:

```yaml
voz:
  motor: natural                  # ou "navegador" para 100% local (voz mais robótica)
  nome: pt-BR-FranciscaNeural     # ou pt-BR-ThalitaMultilingualNeural, pt-BR-AntonioNeural (masculina)
  velocidade: "+5%"               # "-10%" mais devagar, "+15%" mais rápido
```

**Lembretes.** Peça do jeito que você fala: "em 20 minutos", "amanhã às 9h", "sexta às 14h", "25/12 às 10h",
"8 da noite". Também dá para listar e cancelar ("cancela o lembrete do dentista"). Ficam em
`data/lembretes.json`. Na hora, aparece um aviso em todos os aparelhos com a ASTRA aberta, além de uma
notificação do sistema, se você permitir. Se nenhum aparelho estiver aberto, o aviso aparece assim que você abrir um.

**Obsidian.** No `config.yaml`:

```yaml
obsidian:
  vault: "C:/Users/voce/Documents/MeuVault"   # a pasta do vault
  pasta: "ASTRA"                               # onde ela cria as notas novas
  nota_diaria: "Diário/{data}.md"              # nota do dia ("anota na nota de hoje...")
```

Ela indexa as notas `.md` junto com o acervo (`.\astra.bat servidor` sincroniza ao abrir). Depois é só pedir:
"o que eu anotei sobre o projeto Lumos?", "cria uma nota com as ideias da reunião", "anota na nota de hoje que...".

**Controle do PC (só Windows).** "Abre o Spotify", "abre o YouTube", "pausa a música", "próxima",
"aumenta o volume", "bloqueia o PC". Para desligar: `pc: controle: false` no `config.yaml`.

**Sua cidade.** Para o clima e o resumo do dia: `local: cidade: "Curitiba, PR"` no `config.yaml`.

## NAS: sua nuvem particular

O botão **NAS** abre os arquivos guardados no PC, no computador, no celular ou na TV (fora de casa, pelo Tailscale).
Guarda qualquer tipo de arquivo, com pastas, busca por nome e por assunto, download (pasta vira `.zip`), miniaturas e
lixeira de 30 dias. O limite por arquivo é `nas.tamanho_max_gb`. Os arquivos ficam na pasta do acervo: o que a ASTRA
souber ler entra na memória dela. Ela também organiza: *"acha a nota fiscal da geladeira"*, *"move para notas/2026"*.

Isto guarda **uma** cópia, no disco do PC. Para o que não pode perder, mantenha também um backup em outro lugar.

## Claude, quando você pedir

Use o botão **Claude** da caixa de texto ou comece com o nome: *"Claude, revisa o contrato.pdf"*, *"pergunta pro Claude
se compensa"*. Sem isso, nada sai do computador para ele. Vão para o Claude: a mensagem, as imagens dela, o fim
desta conversa e os arquivos citados pelo nome completo (a resposta mostra quais foram). O que ela sabe sobre você e
os outros arquivos não vão. Ele só responde: não mexe no computador.

Precisa do [Claude Code](https://code.claude.com/docs) instalado e com login no PC da ASTRA, ou da API (paga por uso):
`ant auth login   # ou defina ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
As opções ficam em `claude:` no `config.yaml`.

## Acervo: seus documentos

É o "servidor de informações" da ASTRA: uma pasta onde ficam os seus documentos.

- Por padrão é a pasta `acervo/` dentro do projeto. Para usar outra, mude `acervo.pasta` no
  `config.yaml`, por exemplo `D:/Documentos/ASTRA` ou uma pasta da rede como `//NAS/documentos`.
- Formatos: **PDF, Word (.docx), CSV, TXT, Markdown, HTML, JSON** e arquivos de código.
  PDFs escaneados (só imagem) ainda não são lidos.
- Coloque arquivos direto na pasta (e clique em **⟳ Sincronizar** ou rode `acervo sincronizar`),
  ou arraste pela interface. Arquivos alterados são relidos e os apagados são esquecidos.
- Ao abrir o servidor, ela sincroniza a pasta sozinha (`acervo.sincronizar_ao_iniciar`).
- Na conversa ela consulta o acervo sozinha e cita o arquivo. Também dá para pedir:
  *"o que tem no meu acervo?"*, *"procure no acervo o contrato do galpão"*,
  *"anote que a reunião com o cliente é sexta às 14h"* (vira um arquivo em `acervo/notas/`).

### Personalizar

Tudo fica no `config.yaml`: nome, personalidade, temas, sites bloqueados, intervalo de aprendizado,
ferramentas desligadas, se ela pode executar código, etc.

### Criar uma ferramenta nova

Crie `plugins/clima.py`:

```python
from astra.ferramentas import ferramenta

@ferramenta("Diz a previsão do tempo de uma cidade.", cidade="Nome da cidade")
def clima(ctx, cidade: str) -> str:
    ...  # chame uma API e retorne um texto
    return "Ensolarado, 28 °C"
```

Na próxima vez que abrir o chat, a ASTRA já sabe usar. `ctx` dá acesso a `ctx.memoria`,
`ctx.persona`, `ctx.coletor`, `ctx.cfg` e `ctx.pasta_trabalho`.

## Fine-tuning (opcional, avançado)

Isso "grava" o estilo e parte do conhecimento nos pesos do modelo. Precisa de **GPU NVIDIA
(6 GB+)** e Linux. No Windows, use o **WSL2** (`wsl --install` no PowerShell como administrador,
depois siga a instalação Linux dentro do Ubuntu).

```bash
./astra.sh dataset          # a ASTRA cria perguntas/respostas do que aprendeu (data/finetune/dataset.jsonl)
pip install torch --index-url https://download.pytorch.org/whl/cu124   # PyTorch com CUDA
pip install -r requirements-finetune.txt
./astra.sh finetune         # treina o LoRA, exporta GGUF e registra "astra-ft" no Ollama
```

Depois ponha `modelo_chat: "astra-ft"` no `config.yaml`. O modelo base de cada perfil está na
tabela do `doctor`. Revise o dataset antes de treinar: lixo entra, lixo sai.

## Onde ficam as coisas

```
config.yaml           configuração
astra/                código
  agente.py           o "cérebro": junta persona, humor, memória e ferramentas
  coletor.py          busca na web (DuckDuckGo via ddgs) e extração (trafilatura)
  memoria.py          banco vetorial Chroma
  persona.py          personalidade e memória sobre o usuário
  humor.py            leitura de humor/intenção
  ferramentas.py      ferramentas e sistema de plugins
  acervo.py           leitura e indexação dos seus documentos
  nas.py              arquivos, pastas, lixeira e envio (NAS)
  claude.py           pergunta ao Claude quando o usuário pede
  servidor.py         servidor web local (interface e API)
  web/                a interface visual (HTML, CSS e JavaScript, sem internet) e o modo TV
  rede.py             endereço na rede e QR code
  sistema.py          iniciar com o Windows e atalho
  dataset.py, finetune.py
plugins/              suas ferramentas extras
data/                 tudo que ela aprende (apague para "zerar" a ASTRA)
  memoria/            vetores
  bruto/              páginas baixadas (jsonl por dia)
  persona.json        personalidade e fatos sobre você
  conversas/          histórico das conversas
  acervo_indice/      índice dos seus documentos
acervo/               seus documentos (a pasta pode ser trocada no config.yaml)
workspace/            única pasta onde ela pode ler/escrever arquivos
```

## Problemas comuns

- **"Não consegui falar com o Ollama"**: abra o app Ollama (Windows) ou rode `ollama serve` (Linux).
- **Muito lenta**: use um perfil menor, ou desligue `analisar_humor` (economiza uma chamada por mensagem).
- **Fica sem memória de vídeo**: diminua `contexto_tokens` ou use um perfil menor.
- **A busca falha às vezes**: o buscador limita muitas buscas seguidas; aumente `pausa_entre_requisicoes`
  ou rode de novo mais tarde.
- **Rodar os testes**: `pip install pytest && python -m pytest`.

## Próximos passos sugeridos

Agenda e Gmail (Google), palavra de ativação ("ASTRA..."), casa inteligente, ler PDFs escaneados (OCR), visão (modelos multimodais),
agendador do sistema (Agendador de Tarefas do Windows / cron) para o modo `auto`, e
avaliação automática da qualidade das respostas.
