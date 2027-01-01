# Organograma do projeto

> Leia este arquivo antes de começar qualquer tarefa e atualize-o ao terminar.
> Última atualização: 2026-12-31

## Objetivo

Portar o *CNST Nanolithography Toolbox* (NIST, Java) para PCells do KLayout em Python (`pya`).

## Estrutura do código

```
KLayout (inicialização)
└── pymacros/register_library.lym        macro autorun; põe python/ no sys.path
    └── python/register_library.py       PCells básicas + registro das bibliotecas
        ├── NIST_LithoToolbox            65 nomes registrados
        ├── NIST_MEMS_NEMS               101 nomes registrados
        ├── python/cnst_extended_pcells.py   demais classes PCell (parâmetros e produce_impl)
        └── python/cnst_extended.py          funções de desenho (geometria)

pymacros/litho_menu.lym     cria o menu "Litho Toolbox" no KLayout do computador
└── python/litho_menu.py    janelas e ações do menu (usa o Qt do KLayout; não vai no app)
    ├── python/litho_barcodes.py    códigos de barras, QR e Data Matrix  ─┐ usados também
    └── python/litho_gerber.py      lê e grava Gerber                    ─┘ pelo app
python/install_packages.py  baixa segno e ppf.datamatrix, com hash (install.sh e android/klayout/build.py)

python/test_menu.py         testa o menu dentro do programa KLayout
python/test_all_pcells.py   instancia todas as PCells com os valores padrão
install.sh                  copia o pacote para ~/.klayout/salt (Linux/macOS)
grain.xml                   metadados do pacote (versão 0.0.1)
```

Para adicionar uma PCell: função de desenho em `cnst_extended.py` → classe em
`cnst_extended_pcells.py` → `register_pcell(...)` em `register_library.py`.

## App para Android (branch `feature/app-android`)

Objetivo: app nativo com a **mesma geometria do Linux**, sem reescrever as PCells.

```
android/
├── app/                        app em Kotlin (Compose) + Chaquopy; usa os arquivos de `python/` da raiz
├── klayout/                    receita que compila o motor do KLayout para Android
├── python/editor.py            o editor: traduz toques e ações para a tela do KLayout
├── python/documents.py         os layouts abertos ao mesmo tempo, cada um com o seu editor
├── python/app_bridge.py        lista das PCells e seus parâmetros
└── python/test_editor.py       testa o editor no Linux, com as 166 PCells
```

- [x] Ponte em Python testada no Linux
- [x] Pesquisa do que já existe (não foi achado nenhum app com PCells, nem o KLayout empacotado para Android):
      `dormail/gds-viewer-android` (Kotlin, MIT; referência para a tela, só visualiza), `matanco64/klayout-wasm`
      (GPL-3; mostra que o motor do KLayout compila fora do desktop), `s910324/KLayoutOnAndroid` (KLayout completo
      no Termux, via VNC)
- [x] Motor do KLayout 0.30.14 compilado para `arm64-v8a` e `x86_64` (`android/klayout/build.py`). Nas duas versões:
      200 testes da biblioteca aprovados e 664 desenhos (166 PCells em 4 escalas) idênticos aos do Linux.
      A ARM foi testada com `qemu`, não em celular
- [x] Tela em Kotlin: lista com busca, parâmetros, zoom, camadas, régua que gruda nos vértices, salvar GDS/OASIS
- [x] APK testado no emulador (Android 8, x86_64): busca, edição, erro, régua, tela deitada; GDS e OASIS salvos
      iguais aos do Linux
- [x] Licença: `android/LICENSE` (GPL-3, exigida pelo KLayout embutido)
- [ ] Testar o APK ARM em **celular real** (gesto de pinça, desempenho, compartilhar, textos em português)
- [x] Chave de assinatura própria desde a 0.5.1 (certificado SHA-256 `17:DB:12:D2…42:D4:4A`). **Fora do repositório:** o dono
      recebeu `litho-toolbox.p12` e `signing.properties`; peça os dois a ele para montar uma atualização. Trocar da 0.5.0
      ou anterior para a 0.5.1 exige desinstalar uma vez
- [x] Licença na raiz GPL-3 ou posterior, aprovada pelo usuário

#### Versão 0.2: editor de layout (pedido do usuário: "algo bem parecido com o KLayout ou LayoutEditor")

A versão 0.1 funcionou no tablet do usuário. A 0.2 troca a tela de PCell única por um editor completo.
Decisão: não imitar o KLayout, e sim **usar a própria tela dele** (`klayout.lay.LayoutView`, que compila sem Qt):
desenho, seleção, ferramentas, réguas e desfazer são os originais. `android/python/editor.py` traduz os toques em
eventos de mouse e refaz as ações que o KLayout só tem em janelas do Qt (apagar, girar, expandir, propriedades...).

- [x] `editor.py` testado no Linux (`android/python/test_editor.py`): desenho, seleção, booleanas, propriedades,
      células, camadas, arquivos e as 166 PCells inseridas por toque
- [x] Tela em Kotlin (menus, ferramentas, células, camadas, propriedades, PCells com prévia): compila
- [x] Motor com `laybasic`, `layview`, `edt`, `ant` e `img` compilado para x86_64: testes do editor e 200 da
      biblioteca aprovados dentro do Android
- [x] Editor testado no emulador (tablet 1280x800): desenho, PCell com prévia, propriedades, união, salvar e abrir
      GDS (o arquivo abre no Linux com as PCells editáveis), zoom com dois dedos, recuperação ao reabrir, português
- [x] Motor arm64-v8a: mesmos testes aprovados com `qemu`; APK 0.2.0 (46 MB) montado e enviado ao usuário
- [x] Usuário confirmou que a 0.2.0 funciona no tablet
- [ ] Não testado na tela: caminho, texto, parcial, girar, arredondar, células, compartilhar (só pelo `test_editor.py`,
      exceto compartilhar)
- [ ] Fora do escopo por enquanto: LVS, scripts, visão 3D

#### Versão 0.3: DXF e CIF (pedido do usuário)

- [x] Leitores e gravadores do próprio KLayout compilados no motor (x86_64 e arm64-v8a)
- [x] `android/python/dxf.py`: o que o KLayout deixa para o usuário. Ele ignora a unidade gravada no DXF
      (`$INSUNITS`) e recusa arquivo sem a seção `HEADER`; o app lê a unidade, mostra o tamanho em cada uma e
      deixa trocar
- [x] "Unir linhas soltas em polígonos" (modo 3 do KLayout) fica desligado por padrão: ele abre buracos onde
      polígonos se sobrepõem, e o modo automático já fecha contornos quando o arquivo só tem linhas
- [x] DXF e CIF são **exportação**: não guardam PCells, então o layout continua marcado como não salvo
- [x] Testes: 586 camadas (166 PCells em DXF e CIF) relidas com diferença de até 1 nm por borda; editor e 200 da
      biblioteca aprovados no Android x86_64 e no ARM (`qemu`); abrir e exportar testados na tela do emulador
- [x] Corrigido: em português do Brasil a barra não mostrava quantos itens estão selecionados (nome de texto igual
      ao de uma biblioteca do Android; não usar nomes genéricos em `strings.xml`)
- [ ] Testar com DXF e CIF **reais** de outros programas (só foram usados arquivos feitos para o teste)
- [ ] Limites dos formatos: CIF grava camadas em maiúsculas e tira símbolos dos nomes de células; acentos em textos
      se perdem nos dois

#### Versão 0.4: DRC (pedido do usuário)

O usuário confirmou que a 0.3 funciona. O DRC do KLayout roda em Ruby, que o app não tem; `android/python/drc.py` usa as
mesmas funções do motor (`width_check` etc.).

- [x] Nove verificações: largura, espaço, espaço entre camadas, margem, sobreposição, área, grade, dentro de, não sobrepor
- [x] Regras guardadas em um script `.drc` que o KLayout do computador também executa. O app só lê esse subconjunto
      (uma regra por linha) e recusa o arquivo, dizendo a linha, se houver algo que não entende
- [x] Erros marcados no desenho, com navegação e medida; exportação em `.lyrdb` (Marker Browser do KLayout)
- [x] Conferido com o DRC do KLayout 0.28.16 (Ubuntu) sobre 163 PCells e 13 regras: 457 mil erros idênticos quando
      `drc.py` roda no mesmo motor. Entre a 0.28 e a 0.30 (a do app) o próprio KLayout muda até 1% em curvas
- [x] Testes do editor e 200 da biblioteca aprovados no Android x86_64 e no ARM (`qemu`); criar regra, verificar, ir ao
      erro, salvar regras, exportar erros e reabrir o app testados no emulador
- [ ] Desempenho: uma regra grande demais para o desenho (3 µm no `Photonic_Crystal`: 148 mil erros) leva 35 s no
      computador. O app mostra o progresso e cancela entre regras, não no meio de uma
- [x] O `.drc` salvo pelo app roda sem alteração na janela do KLayout 0.28.16, com um layout aberto
- [ ] Não testado: abrir o `.lyrdb` no Marker Browser; botão Cancelar da verificação e "Abrir regras" pela tela
- [x] Mensagens de erro do Python em português: feito na 0.9.1

#### Versão 0.5: ferramentas do KLayout e do LayoutEditor (pedido do usuário: "todas")

`android/python/tools.py` é um catálogo: cada ferramenta declara a categoria, o título (inglês e português) e os campos; a
tela (`Tools.kt`) monta o menu, a busca e o formulário a partir dele. **Para acrescentar uma ferramenta basta uma função
com `@tool` nesse arquivo e um teste**; `test_editor.py` falha se houver ferramenta sem teste.

- [x] Desenhar: círculo, elipse, anel, arco/setor, polígono regular, caixa com cantos, cruz, espiral, Bézier, texto em polígonos
- [x] Seleção: mover, girar por ângulo, escala, matriz, cópias em torno de um ponto, alinhar, distribuir, chanfro, contorno,
      furos, simplificar, ajustar à grade, trapézios, cortar, XOR, separar, trocar camada, desfazer matriz, PCell em comum
- [x] Camadas: booleanas, unir, expandir, copiar, esvaziar, renumerar, apagar vazias, preenchimento
- [x] Células: copiar, trocar, achatar, esvaziar, origem, transformar, recortar, apagar não usadas
- [x] Análise: estatísticas, área, densidade, buscar formas e textos, seguir conexão (net)
- [x] Exibição: ir para posição, níveis de hierarquia, tipos de régua, vistas guardadas (só enquanto o app está aberto)
- [x] Arquivos: importar como célula, comparar (XOR), salvar uma célula, cores `.lyp`, imagem PNG, imagem de fundo (não é salva)
- [x] Scripts em Python com `pya` (macros `.py`; param após 60 s). Uma ferramenta que falha não deixa mudanças pela metade
- [x] 79 ferramentas. Corrigido no motor (`android/klayout/android.patch`): imagem com um canal de cor constante saía com
      cores erradas no ARM (0/0 em `tlDataMapping.cc`; defeito do KLayout 0.30.14). O motor do app não tem libpng:
      `tools.py` grava o PNG
- [x] Testado na tela do emulador: anel, área, script, salvar PNG, imagem de fundo, busca de ferramenta e de formas. As
      outras ferramentas foram testadas só pelo editor (Linux, Android x86_64 e ARM em `qemu`), não pela tela
- [ ] **Falta do KLayout:** LVS e extração de netlist, LEF/DEF, tecnologias, propriedades de usuário,
      macros e DRC em Ruby, camadas agrupadas, sessões, pacotes
- [ ] **Falta do LayoutEditor:** editor de esquemas, macros em C++, vetorizar imagem.
      Inventário feito só pela documentação pública: o programa não foi instalado
- [x] Arquivo vazio deixado por um salvamento que falha: tratado na 0.9.1
- Atenção: os testes no Android extraído usam uma **cópia** de `android/python` e `python`; atualize-a antes de rodar

#### Versão 0.6: visão 3D das camadas (pedido do usuário)

`android/python/view3d.py` faz de cada camada um sólido (triângulos do topo, da base e das paredes); `View3d.kt` desenha com
OpenGL ES 2. As alturas são aplicadas só no desenho: mudá-las não refaz a geometria.

- [x] Exibir → Visão 3D: girar, mover e zoom com os dedos; vistas 3D, Topo e Lado; mostrar e ocultar camadas
- [x] Base e espessura por camada (padrão: 1 µm, uma sobre a outra), guardadas no app **por número de camada**, e valem
      para todos os layouts; ampliação das alturas, porque filmes finos somem na escala real
- [x] Só a área visível, para desenhos com mais de 300 mil triângulos (nenhuma das 166 PCells chega a isso)
- [x] Conferido: volume e área do topo iguais aos do KLayout, normais para fora. Na tela do emulador: giro, alturas,
      vistas, ocultar, voltar ao app e `Bolometer`
- [ ] Não testado: gesto de dois dedos na visão 3D (o emulador não simula) e desempenho no tablet
- [ ] Possível próximo passo: ler o script 2.5D (`.lyd25`) do KLayout

#### Versão 0.7: corte transversal (pedido do usuário)

- [x] Exibir → Corte transversal: a próxima régua é a linha do corte; o perfil abre no lugar do editor (`Section.kt`)
- [x] Mesmas alturas da visão 3D; tocar em uma peça mostra largura, espessura e posição; zoom, ampliação das alturas,
      ocultar camadas, traçar outra linha
- [x] Cálculo em `view3d.section`, com inteiros para decidir o lado de cada vértice (um canto nunca conta duas vezes).
      Conferido com o KLayout (`Edges.inside_part`) em linhas retas e inclinadas; e na tela do emulador
- [ ] Onde as alturas de duas camadas se sobrepõem, a de base mais alta cobre a outra: não simula relevo nem corrosão
- [ ] Não testado: gesto de dois dedos no perfil e uso em um tablet real
- [ ] Possíveis próximos passos: ver a versão 0.8

#### Versão 0.8: salvar a visão 3D e o corte como imagem (pedido do usuário)

- [x] Botão "Salvar imagem…" nas duas telas (`Picture.kt`): PNG com fundo branco e, embaixo, legenda com as camadas
      visíveis, as alturas e a ampliação usada
- [x] O corte é redesenhado com até o dobro de pontos da tela; a 3D sai com os pontos da tela (lida do OpenGL)
- [x] Conferido no emulador: as duas imagens salvas e abertas
- [ ] Não testado: tablet real
- [ ] Possíveis próximos passos: imagem 3D com mais pontos, simular deposição e corrosão

#### Versão 0.9: códigos de barras (pedido do usuário)

- [x] Ferramentas → Desenhar formas → "Código de barras, QR ou Data Matrix" e "Série numerada de códigos" (`python/litho_barcodes.py`,
      `tools.py`): Data Matrix, QR e Code 128; texto legível embaixo; versão invertida (desenha o fundo)
- [x] Cada código é uma célula `CODE_...`; a série troca `###` pelo número e recusa códigos encostados
- [x] QR vem do `segno` (BSD) e Data Matrix do `ppf.datamatrix` (MIT): Python puro, baixados com hash por `klayout/build.py`
      (`--pure` baixa só eles)
- [x] Conferido com um leitor independente (`pip install zxing-cpp numpy`; sem ele o teste pula a leitura): os três tipos,
      normais e invertidos. Na tela do emulador: série Data Matrix e QR
- [ ] Data Matrix e Code 128 não aceitam acentos (o QR aceita; o texto embaixo depende da fonte do KLayout)
- [ ] Quadrados na diagonal se tocam só pelo canto: pode virar erro em DRC ou no processo. Não há opção de folga
- [ ] Não testado: tablet real, leitura de um código fabricado

#### Versão 0.9.1: mensagens em português e salvamento mais seguro

- [x] `messages.py`: tradução das mensagens de erro do editor, DRC, 3D e PCells. O código continua levantando em inglês, e
      `Bridge.kt` chama `translate` antes de mostrar. O teste `messages` falha se faltar a tradução de alguma mensagem nova
- [ ] Continuam em inglês: erros do próprio motor do KLayout (arquivo corrompido, por exemplo) e os nomes dos parâmetros das PCells
- [x] Se um salvamento falha, o app apaga o arquivo vazio que o Android criou. Só apaga se ele já estava com 0 bytes antes de
      gravar: um arquivo com conteúdo nunca é apagado (`removingEmpty`, em `EditorModel.kt`)
- [x] Testes do editor e da biblioteca: Linux, Android x86_64 e ARM simulado, sem falhas
- [x] Na tela do emulador: salvamento de imagem que falha não deixa arquivo, salvamentos válidos (PNG e GDS) saem completos,
      e o erro de célula repetida aparece em português

#### Versão 0.10: exportar STL (pedido do usuário)

- [x] Visão 3D → "Exportar STL…": escala (mm no arquivo para cada µm; padrão 1), aumento das alturas (padrão 1) e tamanho
      final na tela. Só entram as camadas visíveis e, se ligada a opção, só a área visível
- [x] `view3d.stl`: STL binário, um sólido fechado por polígono. As paredes saem das bordas da triangulação (`_closed`),
      porque o Delaunay do KLayout acrescenta pontos nas bordas. A malha da tela (`_solid`) **não** é fechada: não usar no STL
- [x] Teste `stl`: nenhuma borda aberta, nenhuma face invertida e volume igual ao do KLayout nas PCells com até 5.000 bordas.
      Cinco arquivos conferidos também com um programa independente (`trimesh`)
- [x] `CreateFile.kt`: pergunta ao Android o tipo de cada extensão. Com outro tipo, um nome repetido virava `a.stl (1)`
- [x] Android x86_64 e ARM simulado sem falhas (ARM: 9,5 min com o emulador ligado). Na tela do emulador: exportar tudo,
      exportar com uma camada oculta em tamanho real, nome repetido
- [ ] Não testado: tablet real, abrir o STL em um fatiador ou programa de CAD
- [ ] Camadas encostadas ou sobrepostas são sólidos separados: não há união booleana. Limite: 300 mil triângulos
- [ ] O STL não guarda cores nem nomes de camadas: para separar materiais, exportar uma camada por vez (a posição
      em X e Y é a mesma; em Z, cada arquivo começa em 0)

#### Versão 0.11: Gerber (pedido do usuário)

- [x] `python/litho_gerber.py`, leitura: Gerber RS-274X e furação Excellon, sozinhos ou em ZIP (uma camada por arquivo, com o nome dele).
      O KLayout lê por um projeto `.pcb` temporário. ZIP: até 200 arquivos e 200 MB descompactados
- [x] Gravação: ZIP com um `.gbr` por camada da célula mostrada, em mm com 6 decimais (exato para 1 nm). O KLayout não grava
      Gerber. O número da camada vai em um comentário (`G04 Layer 5/0 nome*`), que o app lê de volta
- [x] Motor: módulo `pcb` incluído no `CMakeLists.txt`, e dois defeitos do KLayout corrigidos em `android.patch`: arcos com só
      32 lados por volta e furo redondo ignorado em aberturas retangulares e poligonais. **O KLayout do computador (0.30.14)
      continua com os dois defeitos.** Quem já tem o motor compilado precisa apagar a pasta `work` para aplicar o patch
- [x] Conferido: 166 PCells gravadas e lidas sem nenhuma diferença; 4 arquivos do KiCad comparados com um leitor independente
      (`gerbonara`), com até 0,03% de diferença, nas curvas
- [x] Defeito antigo do editor corrigido: o desenho saía incompleto em layouts pesados ou aparelhos lentos, porque o KLayout
      desenhava em outra thread e `frame` não esperava. Agora `drawing-workers` é 0 (teste `complete_frame`)
- [x] Testes do editor e da biblioteca: passam no Linux e no motor Android x86_64 e ARM (simulado)
- [x] No emulador: ZIP do KiCad aberto pela tela (4 camadas) e exportado de novo, sem nenhuma diferença
- [x] Tablet real: testado pelo usuário em 31/12/2026: "aparentemente tudo ok" (sem detalhes por função)
- [x] No KLayout do computador, os dois defeitos são contornados pelo item Abrir Gerber do menu
- [ ] Não grava furação (Excellon) nem rótulos. Macros com comentários `G04` no meio não abrem (o app mostra o erro)
- [x] Furação sem unidade ou formato: o KLayout a deixava vazia sem avisar; o app mostra um erro (`_check_drills`)

#### Versão 0.12: vários layouts abertos (pedido do usuário)

- [x] `documents.py`: até 10 layouts, cada um com o seu `Editor` (desfazer, seleção, zoom e erros de DRC próprios). O app
      fala com `Documents`, que repassa ao editor mostrado o que não é dele. Regras de DRC, alturas, grade, fundo e
      script acompanham a troca de aba
- [x] Tela: uma aba por layout quando há mais de um; Novo e Abrir criam uma aba; **Arquivo → Fechar** pergunta se há alterações
- [x] Copiar e colar entre layouts (`copy_cell`): células, PCells ainda editáveis e tamanho em µm mantido com outro `dbu`.
      Não usa `copy_tree` do KLayout, que transforma as PCells em desenho fixo. Uma célula com nome já usado vira `NOME$1`
- [x] Sessão: `files/session/` guarda todos os layouts com alterações; a `session.oas` até a 0.11 ainda é lida
- [x] Desfazer: uma ação que cria camada (nova camada, colar) agora volta com um só toque
- [x] Testes: editor e biblioteca passam no Linux e no motor Android x86_64 e ARM (simulado). No emulador: atualização da
      0.11.0 com desenho não salvo, copiar/colar entre abas, encerramento forçado, fechar, abrir e salvar em GDS
- [x] Tablet real: testado pelo usuário em 31/12/2026: "aparentemente tudo ok" (sem detalhes por função)
- [x] Corte do desenho ao aparecer a barra de abas: corrigido na 0.13
- [ ] Layouts abertos sem alterações não voltam se o Android fechar o app (como antes)

#### Versão 0.13: comparar abas e enquadramento (pedido do usuário)

- [x] Ao mudar o tamanho da tela (barra de abas, girar o tablet), o desenho enquadrado é enquadrado de novo (`Editor.fitted`).
      Um zoom escolhido pelo usuário, ou um desenho alterado depois do enquadramento, mantém a escala
- [x] **Ferramentas → Comparar com outro layout aberto (XOR)**: célula mostrada em cada aba, por camada, separando o que
      existe só em um ou só no outro. Aceita outra unidade (`dbu`) e camada com nome em só um dos dois. Não compara rótulos
- [x] Comparar com um arquivo e importar como célula agora aceitam Gerber
- [x] Conferido no emulador: abas sem corte, comparação de layouts diferentes e do mesmo desenho em Gerber e GDS
- **Não é defeito:** salvar em GDS ou OASIS corta polígonos com furos até a borda, na grade de 1 nm, e a comparação exata mostra
      lascas menores que isso. Com tolerância de 0,002 µm elas somem
- [x] Tablet real: testado pelo usuário em 31/12/2026: "aparentemente tudo ok" (sem detalhes por função)

### Como montar o APK

Precisa do Android SDK (platform 36, build-tools 36.0.0, NDK 28.2.13676358), JDK 17+, Python 3.13, CMake e Ninja.

```bash
cd android
ANDROID_HOME=... python3 klayout/build.py --abi arm64-v8a --out klayout/wheels   # demora; só na primeira vez
./gradlew -Pabis=arm64-v8a :app:testReleaseUnitTest :app:assembleRelease
# app/build/outputs/apk/release/app-release.apk
```

Para assinar com a chave do app, copie `litho-toolbox.p12` e `signing.properties` para `android/` (o Git os ignora). Sem eles
o APK sai com a chave de depuração da máquina e o Android não o aceita como atualização. Confira com
`apksigner verify --print-certs`.

Cuidado: uma função Python sem retorno chega ao Kotlin como `null` (ver `Bridge.run`).

## Menu Litho Toolbox no KLayout do computador (branch `feature/menu-klayout`, pedido do usuário)

Decisão: levar as ferramentas exclusivas do app para um menu do próprio KLayout, em vez de criar outro programa.

- [x] Código de barras/QR/Data Matrix, série numerada e **Salvar como Gerber (.zip)**, com a mesma geometria do app
      (`litho_barcodes.py` e `litho_gerber.py` saíram de `android/python/` e servem aos dois). Português ou inglês, conforme o sistema
- [x] Um desfazer remove cada ação; se a gravação falha, o arquivo que já existia é mantido
- [x] `install.sh` baixa `segno` e `ppf.datamatrix`; sem eles (Windows, sem internet), o menu oferece o download
- [x] Testado no KLayout 0.28.16, sem tela (`python/test_menu.py`); os 10 códigos do GDS foram lidos com o ZXing
- [x] App com os arquivos movidos: APK montado, testes no Linux e no motor Android (x86_64 e ARM simulado) aprovados
- [x] KLayout do computador do usuário: testado pelo usuário em 31/12/2026: "aparentemente tudo ok" (sem detalhes por função); versão do programa não informada
- [ ] Ver quais das outras ferramentas do app fazem falta no KLayout

#### Abrir Gerber (branch `feature/abrir-gerber`, pedido do usuário)

- [x] Item **Abrir Gerber**: um ou mais arquivos ou ZIP, uma camada por arquivo, em uma aba nova (`litho_menu.show_gerber`)
- [x] Contorna os dois defeitos do KLayout (até a 0.30.14) sem alterá-lo: `litho_gerber.corrected` reescreve o Gerber antes da
      leitura, com arcos em 128 segmentos por volta e furos redondos como macros. No app não é usado, porque o motor dele já
      é corrigido (`CORRECTED_KLAYOUT`)
- [x] Conferido: 40 Gerber aleatórios e 5 de exemplo iguais aos do motor corrigido, a menos do arredondamento de 0,25 µm dos
      arquivos; KLayout 0.28.16 e 0.30.14 idênticos; 5 arquivos comparados com o `gerbonara`, até 0,03% de diferença
- [x] Testes do editor e da biblioteca: passam no Linux e no motor Android (x86_64 e ARM simulado). Menu testado no 0.28.16
- [x] KLayout do computador do usuário: testado pelo usuário em 31/12/2026: "aparentemente tudo ok" (sem detalhes por função)
- [ ] **Macros com comentários `G04` no meio** continuam sem abrir

## Como testar

Com o KLayout: `klayout -b -r python/test_all_pcells.py`

Sem o KLayout: `pip install klayout` e `python python/test_all_pcells.py`

Menu do KLayout: `./install.sh` e depois `klayout -e -rm python/test_menu.py` (sem tela: `QT_QPA_PLATFORM=offscreen`; nunca
com `-z`, porque o Qt encerra ao fechar a primeira janela). O KLayout 0.28.16 do Ubuntu pode travar ao fechar no modo
de visualização (`double free`), mesmo sem nada deste projeto instalado

Editor do app Android: `python android/python/test_editor.py`

## Feito

- [x] Port inicial (53 PCells) e formas adicionais com os nomes nativos do Java
- [x] READMEs em inglês e português
- [x] 19 PCells que faltavam (junções, acopladores, meandros, curvas)
- [x] Leitura do repositório (2026-12-26, klayout 0.30.14 via pip): 166/166 instanciadas
      com os valores padrão, sem erro e nenhuma vazia. Não houve comparação com o original em Java.
- [x] `test_all_pcells.py` agora falha se a PCell gerar erro em `produce_impl` (lido em
      `layout.error_layer()`) ou não produzir geometria. Só cobre os valores padrão.
- [x] Removidas as definições sobrescritas de `draw_comb_drive_v1` e `CantileverCEPaddlePCell`;
      parâmetros e geometria padrão das 166 PCells ficaram idênticos.
- [x] `draw_text` avisa quando o rótulo não pode ser criado (`error_layer` + log) e mantém o
      resto da geometria; antes a falha era ignorada.
- [x] Medição do efeito de `int` x arredondamento nas coordenadas (sem alterar o código)
- [x] Coordenadas arredondadas por `snap()` (`cnst_extended.py`) em vez de `int()`. Usar sempre
      `snap(x/dbu)` em código novo. Muda 90 das 166 PCells nos valores padrão (em geral até 3 nm).
      Para medir com outra grade, alterar o `dbu` do layout da biblioteca, não só o do usuário.
- [x] Contagens usam `count()` (`cnst_extended.py`) em vez de `int()`, sem perder o último elemento por
      ruído de ponto flutuante; `meanderSqr` não desenha mais um período extra. Geometria padrão inalterada.
- [x] Os três arrays repetem uma PCell/célula de biblioteca (`lib_name` + `cell_name`, resolvidos por
      `find_array_target()`) e dão erro se ela não existir. Nome vazio ou `target_cell` (padrão antigo)
      desenha a forma simples. `test_all_pcells.py` cobre isso (as linhas `ERROR` de `missing` são esperadas).
- [x] `Polar_Array` não repete cópias coincidentes (0° e 360°, voltas múltiplas) e, no centro (raio zero), coloca uma só
      cópia, no ângulo inicial, mesmo com rotação
- [x] Arrays aceitam `cell_params` (`nome=valor; nome=valor`), validado por `parse_pcell_params()`
- [x] Fenda do `Polar_Array`: não é defeito, são duas formas distintas que ficaram a 1 nm naquela dimensão
- [x] `directionalCoupler4`: curva em S desenhada pelas normais exatas da Bézier, sem a ponte de 2-4 nm entre os
      guias e com as pontas verticais. O contorno padrão muda em até 12 nm.
- [x] Acopladores de grade: mensagem clara para comprimento de onda, índice e período incompatíveis, com a faixa
      de períodos válida (`grating_coupling_angle()`), no lugar de `math domain error`
- [x] Acopladores de grade: período dos dentes igual ao pedido (`cos(theta)` agora divide por `n_clad`); padrão passou
      de 0,6285 para 0,6 µm. Não comparado com o Java. Guia do `Grating_Coupler_With_Waveguide` inserida uma só vez.
- [x] Removidas as formas idênticas sobrepostas de `align3Level` e dos pentes radiais; `test_all_pcells.py` reprova
      qualquer PCell com duplicatas nos valores padrão
- [x] Formas sobrepostas da mesma camada são unidas pela classe-base `MergedPCell` (`cnst_extended.py`); usar essa
      classe em toda PCell nova, exceto arrays. Contorno inalterado (XOR vazio em 1.051 casos). O teste reprova
      sobreposições.
- [x] Rótulos: `alignVernLb1` recorta o número da camada 2 na área cheia; `resoPatternLSA` (estilos LSA e RSA) reduz
      o rótulo que não cabe em 70% do espaço do padrão (`draw_text` com `cut_from` e `max_width`)
- [x] `Grating_Coupler_With_Waveguide`: pontas da guia verticais e curva com 128 segmentos (desvio de 9 para 1 nm no
      padrão). Curvas em S novas devem usar `sbend_edges()`/`draw_sbend()` (`cnst_extended.py`), não `pya.Path`.
- [x] READMEs com a contagem certa: 166 nomes registrados, 156 PCells distintas

## A fazer

- [x] PR #2, do app, juntado à `main` a pedido do usuário, sem teste da versão 0.9.0 em tablet real
- [x] 0.9.1 testada no tablet pelo usuário em 30/12/2026: "funcionou" (sem detalhes por função)
- [x] PR #1 juntado à `main` em 29/12/2026 (commit `c2ab6cb`). Conferido depois, pela IA, no programa KLayout 0.28.16 com a
      `main` instalada pelo `install.sh`: `Rectangular_Array` de `Ring_Disk` mostra 25 anéis, e os dentes dos dois acopladores
      de grade saem a cada 0,600 µm. **O usuário não fez essas conferências**. Ele não fabricou nada com a
      versão antiga (0,629 µm) e não sabe se 0,600 µm serve: definir o período no projeto do acoplador, antes de fabricar
- [x] Licença aprovada pelo usuário: GPL-3 ou posterior no repositório todo (`LICENSE`, `grain.xml`, READMEs; antes o
      `grain.xml` dizia "Public Domain"). Domínio público do original segundo a busca na web; a página do NIST não abriu daqui
- [x] `Hexagonal_Array`: opção **Regular lattice** (`regular`), pedida pelo usuário: linhas a `dx*cos(30°)`, com as seis vizinhas
      a `dx`. Desligada por padrão: as linhas continuam a `2*dx*cos(30°)`, e os layouts já salvos não mudam (conferido com um GDS
      gravado antes da opção). App 0.13.1, na branch `feature/rede-hexagonal`
- [x] 0.13.1: APK montado; editor sem falhas e biblioteca com 201 de 201 no Linux e no motor Android (x86_64 e ARM simulado).
      Não aberta no emulador nem em tablet real
- [x] `Hexagonal_Array` comparada com o GDS do NIST (`scriptingArraysAndInstancing`): **o dobro da distância é erro da conversão**. No
      NIST as linhas ficam a `dx*cos(30°)`; com **Regular lattice** ligada, as 40 cópias do exemplo coincidem (0 nm). No NIST, o
      `numberOfRows` conta pares de linhas (5 dá 10 linhas); aqui `ny` conta linhas
- [x] `Hexagonal_Array`: Regular lattice ligada por padrão (0.15.2, branch `fix/comparacao-nist`, aprovado pelo usuário). Arquivos gravados da
      0.13.1 à 0.15.1 não mudam. Repetida dentro de outro arranjo, continua com as linhas distantes, a não ser com `regular=true`
- [ ] **Limite da mudança**: arquivos gravados até a 0.13.0 não guardam a opção e **mudam ao abrir** na 0.15.2 (confirmado). Abrir e salvar
      antes numa versão da 0.13.1 à 0.15.1 resolve (testado em GDS e OASIS). O KLayout não distingue "campo ausente" de "PCell nova"
- [x] MATA x MATALW comparadas (31/12/2026, sem mudar desenhos): na MATA, as alavancas de cima usam `L2`, `W2a` e `W2b`; na
      MATALW, as de cima repetem as de baixo, e esses três campos não têm efeito. Iguais no padrão porque lá os valores coincidem
- [x] Nomes da MATA e da MATALW: **não estão trocados**. No NIST a MATALW recebe só `L Wa Wb`; a MATA recebe `L1 W1a W1b L2 W2a W2b`
- [x] As sete do grupo e a MARA comparadas com o GDS do NIST (`scriptingMEMSarraysFLAT`, 11 exemplos), em 01/01/2027, pela cópia pública
      `nmz787/CNST_Nanolithography_Toolbox` (versão 2016.10.01), com leitura autorizada pelo usuário. Pontos de metal e alavancas iguais.
      Comparados só os parâmetros dos exemplos; o programa Java não foi executado
- [x] MATA e MATALW: no NIST, a ponta das barras laterais longe das alavancas é reta; aqui é inclinada. Fica assim (decisão do usuário)
- [x] MAR2 e MAT2 (0.15.2): a camada Back ganhou o `botOffset` no comprimento, como no código do NIST (lido com `javap`). Batem com os
      exemplos do NIST. Muda também os layouts salvos, com ciência do usuário
- [x] 0.15.2: 206 de 206 no Linux, no KLayout 0.28.16 e no motor Android (x86_64 e ARM simulado); editor e menu sem falhas; APK montado. Nos valores padrão mudam só
      `Hexagonal_Array`, `MAR2`, `MAR2s`, `MAT2` e `MAT2s`. Não testada em tablet real
- [x] PR #27 (`fix/comparacao-nist`, 0.15.2) para a `develop`, junção pedida pelo usuário. Codex sem achados no #25 e no #26
- [x] `develop` (app 0.15.5) levada para a `main` pelo PR #29, a pedido do usuário. Commit do merge:
      `929419cfd5440ba4d89785370d76e84ec5b60ba0`. Sem relato de teste da 0.15.5 em tablet real
- [ ] Tag `v0.15.5` nesse commit: sai do computador do usuário (esta sessão recebe erro 403 ao enviar tags)
- [ ] Release `v0.15.5` no GitHub com o APK arm64, pedida pelo usuário junto com a tag. Só depois que a tag existir: criar a release antes
      criaria a tag por outro caminho. Não se sabe ainda se a sessão pode criar releases
- [ ] Próxima versão (branch `fix/codigo-barras-letras`, ainda só com este registro): o código de barras Code 39 troca sem aviso `ß`, `ı`,
      `ſ` e as ligaduras (`ﬁ` etc., 10 caracteres ao todo) por letras comuns, por causa do `upper()` em `draw_barcode_39`. Recusar antes de
      converter. Apontado pelo Codex no PR #29; o usuário decidiu deixar para depois da 0.15.5
- [x] As demais PCells comparadas com os exemplos do NIST (01/01/2027, branch `docs/comparacao-nist-geral`), só levantando as diferenças:
      `docs/comparacao-nist.md`, com a importância, a correção proposta e as que não foram comparadas. **Nenhuma PCell mudou**
- [x] Correções aprovadas pelo usuário ("Aplicar as correções"), branch `fix/correcoes-nist`, app 0.15.3. **Mudam o desenho, também em
      layouts salvos:** `Reticle_Barcode_Frame` (ASML), `cantileverUCC`, `alignFFFB1`, `alignFFFB2`, `align3Level`, `alignVern` e `Bolometer`.
      Não mudam: `foldedSpring2I` e `2J` (nome exibido "Electrode Radius"), `cantileverUCP` (campo novo `length2_up`, 0 = como antes) e
      `Apodized_Grating` (limite de 100 mil linhas). `ArchV2` e `Fractals` só documentadas
- [x] Código de barras lido por um leitor independente (ZXing) e igual ao do exemplo do NIST. Texto inválido ou com mais de 12 caracteres
      não é desenhado, e o motivo aparece na camada de erro. Rótulo da moldura ASML: só com "Draw the label" ligado. Sem o logotipo NIST/CNST.
      Não testado no leitor de uma ASML
- [x] 0.15.3: biblioteca 207 de 207 no Linux, no KLayout 0.28.16 e no Android x86_64 e ARM simulado; editor e menu sem falhas. Com arquivos GDS e OASIS gravados na
      0.15.2, só as sete acima mudam. APK enviado. Não testada em tablet real
- [x] `alignVernLb1` e `alignVernLb2`: mesma cruz pela metade, corrigida a pedido do usuário ("Corrigir as duas"), app 0.15.4. Mudam também em
      layouts salvos. Com as sete acima, são nove PCells que mudam em relação à 0.15.2
- [x] 0.15.4: biblioteca 207 de 207 no Linux, no KLayout 0.28.16 e no Android x86_64 e ARM simulado; editor sem falhas; APK enviado. Não testada em tablet real
- [x] 0.15.5: o Codex apontou no PR #28 que um espaço no começo ou no fim do código de barras era cortado sem aviso; agora o texto é
      recusado com o motivo, como os outros inválidos. Mesmos testes da 0.15.4, sem falhas; APK enviado
- [x] `fix/correcoes-nist` (PR #28, 0.15.5, inclui a `docs/comparacao-nist-geral`) para a `develop` por pull request, junção pedida pelo usuário.
      Ele não relatou o teste no tablet
- [x] **Corrigido** em `draw_coupled_array`, a pedido do usuário, com a MARA como referência (app 0.13.2, branch
      `feature/alavancas-trapezio`): em MATA, MATALW, MAR2, MAT2, MAR3, MAT3 e MARC, as alavancas saíam a W/2 da posição, fora
      dos pontos de metal; em MATA e MATALW, os eletrodos laterais ligavam as alavancas de cima às de baixo. **O desenho da
      camada Front dessas sete muda**, inclusive em layouts salvos, quando recalculados. As outras PCells não mudaram.
      Conferido: com larguras constantes, a MATA é a MARA espelhada na vertical, sem nenhuma diferença
- [x] 0.13.2: APK montado; editor sem falhas e biblioteca com 202 de 202 no Linux, no KLayout 0.28.16 e no motor Android (x86_64
      e ARM simulado). O APK não foi aberto no emulador nem em tablet real
- [x] Conferida no KLayout do usuário (por ele e por outra sessão do Claude): MATA e MATALW com pontos centrados, alavancas
      separadas e barras do lado de fora. Espaço barra-alavanca: 5,000 µm na horizontal em toda a altura (4,996 µm na
      perpendicular, com pontas de 7 para 3 µm). Medir pelas caixas das peças dá 4,8 µm, que não é o espaço real
- [x] `main` 0.13.2 (`5a17c39`) instalada no computador do usuário por outra sessão do Claude: 202 de 202 (relato colado). A
      medida de 4,8 µm da barra lateral foi refeita lá e deu 5,000 µm; nada a corrigir
- [x] Revisão das 166 PCells, sem mudar desenhos (branch `feature/revisao-pcells`): lista em `docs/revisao-pcells.md`
- [x] **Corrigidas** as 11 PCells do grupo A, a pedido do usuário (app 0.13.3, branch `feature/corrige-11-pcells`). O desenho
      delas muda também em layouts salvos; as outras 155 não mudam no padrão. Como ficou cada uma: `docs/revisao-pcells.md`
- [x] `foldedSpring2H` e `foldedSpring2J`: perna direita sempre ligada à âncora (0.13.3)
- [x] Valores padrão das 10 PCells do grupo B trocados (0.13.3). Layouts salvos não mudam com essa troca
- [x] As 11 conferidas no computador do usuário por outra sessão do Claude, no commit `c96965d` (relato colado). Ela achou furos
      de 1 nm no centro da `Spiral_Delay_Line` com os valores padrão: corrigidos nas duas espirais, com teste. A `cantileverCustom`
      agora vai de Start a End seja qual for o sinal de Variance
- [x] 0.13.3 no commit `645b2d2`: 203 de 203 na biblioteca e nenhuma falha no editor (Linux, Android x86_64 e ARM simulado) e no
      menu (KLayout 0.28.16). Outra sessão do Claude conferiu no computador do usuário (relato colado): só as 21 PCells previstas
      mudam no padrão. O APK não foi aberto no emulador nem em tablet real
- [x] Pull request de `feature/corrige-11-pcells` para a `develop`, a pedido do usuário (inclui a revisão das 166)
- [x] 0.13.3 na `develop` (PR #16, `abedeca`) e na `main` (PR #17, `7ae2288`), a pedido do usuário. Revisão automática do Codex no
      #16: nenhum apontamento. O PR #15, aberto pela conta do usuário direto para a `main`, foi fechado sem juntar, a pedido dele
- [ ] Testar o APK 0.13.3 em tablet real
- [x] **Campos sem efeito** (branch `feature/campos-sem-efeito`, app 0.13.4), com a lista aprovada pelo usuário:
      `docs/campos-sem-efeito.md`. Nenhum parâmetro removido ou renomeado; dois novos, desligados no padrão (`draw_labels` e
      `draw_label`). Na `MergedPCell`: `never_used` (sempre escondido), `hidden_for` (conforme o estilo; `callback` no KLayout e regra
      no JSON do app) e `other_choice` (texto salvo fora da lista). As 166 não mudam no padrão
- [x] Conferido na janela de propriedades do KLayout 0.28.16: 14 casos gravados com o código anterior, em GDS e OASIS, editados e com o
      desenho certo. No app, editar uma instância agora mantém os parâmetros que não aparecem na tela (antes voltariam ao padrão)
- [x] 0.13.4 no commit `75ce5d2`: 204 de 204 na biblioteca e nenhuma falha no editor (Linux, Android x86_64 e ARM simulado) e no menu
      (KLayout 0.28.16). PR #18 junto na `develop` (`c6013c0`); o Codex revisou `35a6e07` e não apontou nada
- [x] 0.13.4 no emulador (Android 8, x86_64): campos da `Spirals` mudam com o estilo, na inserção e nas propriedades; um valor
      escondido (Coefficient a = 3) se mantém depois de trocar o estilo, aplicar e voltar; caixa dos rótulos da `Vernier_With_Labels`
- [x] Conferência no computador do usuário (KLayout 0.28.16, `develop` em `2f7454d`), relatada por outra sessão: 204 de 204, menu, as
      166 PCells e os dois layouts com a `ArchV2` iguais
- [x] Levar a `develop` (0.13.5) para a `main` por pull request, a pedido do usuário e sem o teste em um tablet real
- [ ] Testar a 0.13.5 em um tablet real
- [x] Rótulos com acento (branch `fix/acentos-rotulos`, app 0.13.6), a pedido do usuário: `plain_text` (`cnst_extended.py`) tira o acento
      ("Ação" vira "Acao", "µ" vira "u"), e o que não tem equivalente vira "?". Vale também para a ferramenta "Texto em polígonos" do
      app. Um rótulo vazio dava erro no desenho desde a 0.13.4; agora só não é desenhado. As 166 não mudam no padrão
- [x] 0.13.6 mostrada ao usuário, com o APK: 204 de 204 e editor sem falhas no Linux, no Android x86_64 e no ARM simulado; menu e
      biblioteca no KLayout 0.28.16. Junta na `develop` por pull request, a pedido dele. A `main` continua na 0.13.5
- [x] PR #22 (acentos) junto na `develop` (`fdbd085`)
- [x] S Pen, partes 1 e 2, a pedido do usuário, que usa um Galaxy Tab S9 (branch `feature/s-pen`, app 0.14.0):
      - `Gestures.kt`: a caneta usa a ferramenta, um dedo move o desenho e a palma é ignorada; sem nada do Android, com testes em
        `GesturesTest.kt`. Liga sozinho na primeira caneta encontrada; botão Caneta para mudar
      - `editor.py`: `pointer` (busca de 6 em vez de 16 pontos, e encaixe em cantos e bordas), `hover` e `hover_end` (cursor, linha,
        coordenadas). Com PCell é desenhada só uma moldura: o cursor do KLayout já criaria a célula no layout
- [x] Tag `v0.13.5` no GitHub, no commit `5b3f00e` da `main`, conferida. Esta sessão não pode enviar tags (erro 403): as próximas
      também são criadas pelo usuário
- [x] S Pen no emulador, com caneta simulada (toque e aproximação): cursor, caixa, encaixe, seleção, moldura da PCell, dedo que move e
      botão Caneta. Defeito achado e corrigido: a palma movia o desenho com a caneta parada perto da tela. Biblioteca 204 de 204 e
      editor sem falhas também no ARM simulado (antes dessa correção, que é só do app em Kotlin). APK 0.14.0 enviado ao usuário
- [x] S Pen no Tab S9: o usuário instalou a 0.14.0 e relatou que "aparentemente está tudo funcionando bem com a caneta"
- [x] Botão Caneta renomeado para "Dedo move", com ícone de dedo, a pedido do usuário (app 0.14.1): ele não sentia diferença porque o
      botão só muda o que um dedo faz (ligado: move; desligado: usa a ferramenta). O funcionamento não mudou. No emulador, o mesmo arrasto de um
      dedo moveu o desenho com o botão ligado e fez uma caixa com ele desligado. APK 0.14.1 enviado ao usuário
- [x] PR #23 (S Pen e "Dedo move", app 0.14.1) junto na `develop` (`2a4816b`), a pedido do usuário
- [x] Revisão do Codex nos PRs #22 e #23 lida: não apontou nada
- [x] PR #24 (botão lateral da S Pen, app 0.15.0) junto na `develop` (`537a3da`)
- [x] Revisão do Codex no PR #24 lida: não apontou nada
- [x] `develop` (app 0.15.0: acentos, S Pen e botão lateral) levada para a `main` pelo PR #25 (`3b1502e`), a pedido do usuário
- [x] "°" e "Ω" nos rótulos (branch `fix/grau-e-ohm`, app 0.15.1), a pedido do usuário: saíam como "?" no desenho; agora `plain_text`
      escreve "deg" e "ohm" ("45deg", "50 ohm", "25 degC")
- [x] 0.15.1 testada: biblioteca 204 de 204 no Linux, no KLayout 0.28.16, no Android x86_64 e no ARM simulado; editor e menu sem falhas;
      166 PCells iguais nos valores padrão. Junta na `develop` por pull request, a pedido do usuário. A `main` fica na 0.15.0
- [ ] "45º", com o ordinal do teclado brasileiro, sai como "45o": não foi mudado, porque "1º" usa o mesmo sinal
- [x] Tag `v0.15.0` no GitHub, no commit `3b1502e` da `main`, criada pelo usuário e conferida
- [x] PR #26 (`fix/grau-e-ohm`, app 0.15.1) junto na `develop` (`3dfdcbe`)
- [x] S Pen, parte 3, botão lateral, a pedido do usuário (branch `feature/s-pen-botao`, app 0.15.0). Com ele apertado: um toque
      seleciona e abre as propriedades, ou termina o polígono ou caminho (`button_tap`); arrastar seleciona uma área com qualquer
      ferramenta (`area_start`). Os dois passam para Selecionar. A Samsung usa ações próprias com o botão (211 a 214, como no
      `SPenSupport.java` do Chromium): `MainActivity.kt` as converte
- [x] Parte 3 testada: biblioteca 204 de 204 e editor sem falhas no Linux, no Android x86_64 e no ARM simulado; no emulador, com caneta
      simulada, propriedades, área e fim do polígono. Os códigos 211 a 214 só têm teste da conversão: o emulador não os aceita.
      Não usar `PointerButtons` do Compose para este botão: a numeração é outra e ele se confunde com a ponta. APK 0.15.0 enviado
- [x] S Pen, parte 3, no Tab S9: o usuário testou a 0.15.0 e disse que "aparentemente está tudo ok". A `feature/s-pen-botao` entra na
      `develop` por pull request, a pedido dele. A `main` continua na 0.13.5
- [x] Célula solta (branch `fix/celula-solta`, app 0.13.5): ao editar ou apagar uma PCell, a versão antiga ficava na lista de células do
      app. Era só visual: não ia para o GDS nem para o OASIS. Agora `_without_leftovers` (`editor.py`) a tira na mesma transação, com o
      `cleanup` do KLayout, e o Desfazer a traz de volta. Teste: `test_unused_pcell_variants`
- [x] 0.13.5 no commit `4b8043a`: editor sem falhas e biblioteca 204 de 204 no Linux, no Android x86_64 e no ARM simulado. Não vista na
      tela, em emulador nem tablet
- [x] Correção mostrada ao usuário, que pediu para juntar a `fix/celula-solta` na `develop` por pull request
- [x] PR #19 junto na `develop` (`2f7454d`); o Codex revisou `60e094d` e não apontou nada
- [x] 0.13.5 no emulador (Android 8, x86_64), instalada por cima da 0.13.4 com o desenho não salvo mantido: trocar o Style de uma
      `Spirals` deixa só a versão nova na lista; Desfazer e Refazer; `Vernier_With_Labels` com os rótulos inserida. Falta um tablet real
- [x] Separation da `spiralDelayLineArch`, da `spiralDelayLineArchV2` e das `Inv`: a descrição diz o vão real, conferido por medida.
      Geometria igual em GDS e OASIS gravados antes. **Não mudar a geometria da ArchV2: o usuário tem dois layouts com ela**
- [ ] `flexure4A` existe no código, mas não está registrada na biblioteca (a `Anchored_Flexures` faz o mesmo desenho com V4A)
- [ ] Espirais em guia de onda: o raio no centro é de 0,48 µm no padrão. Decidir se vale uma opção de pular voltas, como na V2
- [x] Comparar essas sete com o original: feito em 01/01/2027 com o GDS do NIST (ver MATA e MATALW acima)
- [x] `register_library.lym` recarrega também `cnst_extended` e `cnst_extended_pcells`, na ordem de uso (antes, só o
      `register_library`). Conferido no KLayout 0.28.16, antes e depois da correção
- [ ] Comparar a geometria com o original em Java
- [ ] Opcional: tag `v0.0.1` no commit `08af84e`, a versão anterior às correções do PR #1. Sem a tag, ela continua
      acessível com `git checkout 08af84e`. A sessão do Claude não consegue enviar tags (erro 403)
- [x] Branch `develop` criada a partir da `main` em 29/12/2026. Fluxo: `feature/*` → `develop` → `main`
- [x] `feature/melhorias-0.9.1` juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/exportar-stl` (app 0.10.0) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/gerber` (app 0.11.0) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/varios-layouts` (app 0.12.0) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/comparar-abas` (app 0.13.0) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/menu-klayout` (menu no KLayout do computador) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/abrir-gerber` (Abrir Gerber no menu do KLayout) juntada à `develop` por pull request, a pedido do usuário
- [x] `develop` (app 0.13.0 e menu do KLayout) levada para a `main` por pull request, depois dos testes do usuário
- [x] `develop` (app 0.9.1) levada para a `main` por pull request, a pedido do usuário, depois do teste no tablet
- [x] `feature/rede-hexagonal` (app 0.13.1) juntada à `develop` por pull request, a pedido do usuário
- [x] `feature/alavancas-trapezio` (app 0.13.2) juntada à `develop` por pull request, a pedido do usuário
- [x] `develop` (0.13.2: rede regular e correção das sete PCells) levada para a `main` por pull request, a pedido do usuário
- [x] `main` (`4aff870`) testada no computador do usuário por outra sessão do Claude, em clone novo, com o relato colado pelo
      usuário: `install.sh` sem erros, `test_menu.py` com 0 falhas e 200 de 200 PCells. Mensagens "no PDK info found for tech"
      no log vêm do plugin SiEPIC-Tools
- [x] Tags existentes: ver `git ls-remote --tags origin`. Nenhuma release no GitHub até 01/01/2027
