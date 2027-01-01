# KLayout Lithography Toolbox

[English Version](README.md)

Este repositório contém a biblioteca de PCells **NIST Lithography & Nanophotonics** e **NIST MEMS & NEMS** baseada no *CNST Nanolithography Toolbox*, portada e otimizada para Python usando a API nativa do KLayout (`pya`).

## Funcionalidades
*   **166 PCells registradas** (156 distintas e 10 nomes alternativos), incluindo Arrays Retangulares/Hexagonais/Polares, Verniers, Fractais, Grades de Acoplamento, Guias de Onda, Mola Circular, Atuador Térmico, Bolômetro, Flexuras Ancoradas, etc.
*   Totalmente compatível com o KLayout (carregamento automático na inicialização).
*   Portável e fácil de distribuir.

## Instalação

### Linux / macOS (Automatizado)
Você pode instalar facilmente usando o script de instalação incluído:

1.  Abra o terminal no diretório do projeto clonado.
2.  Execute o script:
    ```bash
    chmod +x install.sh
    ./install.sh
    ```
3.  Abra ou reinicie o KLayout. As bibliotecas `NIST_LithoToolbox` e `NIST_MEMS_NEMS` estarão disponíveis para uso na paleta de PCells.

### Windows / Outros (Manual)
1.  Abra o diretório do usuário do KLayout (geralmente `C:\Users\<SeuUsuario>\KLayout` ou `%APPDATA%\KLayout`).
2.  Crie uma pasta chamada `salt` se ela não existir.
3.  Crie uma pasta chamada `klayout-lithography-toolbox` dentro de `salt`.
4.  Copie o arquivo `grain.xml` e as pastas `pymacros` e `python` para dentro dela.
5.  Abra ou reinicie o KLayout.

## Usando os arrays
`Rectangular_Array`, `Hexagonal_Array` e `Polar_Array` repetem uma PCell ou célula **de uma biblioteca**:
*   **PCell or Cell to Array:** o nome dela, por exemplo `Ring_Disk`. Se vazio, desenha uma forma simples.
*   **Library of the Cell to Array:** por exemplo `NIST_LithoToolbox` (padrão), `NIST_MEMS_NEMS` ou `Basic`.
*   **Cell Parameters:** opcional, por exemplo `r_outer=3.5; r_inner=2`. Use ponto como separador decimal, `true`/`false` para opções e `5/0` para camadas. Os nomes são os do código da PCell; um nome desconhecido mostra um erro com a lista dos válidos.

`Hexagonal_Array` tem a opção **Regular lattice**, ligada por padrão, como no original do NIST: cada cópia fica a Pitch X das seis vizinhas. Desligada, as linhas ficam com o dobro da distância, que era o padrão até a versão 0.15.1. Layouts salvos com a opção desligada mantêm o desenho. Layouts salvos antes de a opção existir (versões até a 0.13.0) não a guardam e mudariam ao abrir: antes, abra e salve esses arquivos uma vez com uma versão da 0.13.1 à 0.15.1. Quando a `Hexagonal_Array` é repetida por outro arranjo, as linhas continuam com o dobro da distância, a não ser que os parâmetros da célula tenham `regular=true`.

Os parâmetros não informados mantêm o valor padrão, e a camada é a do array. Se a célula não for encontrada ou um parâmetro for inválido, aparece um erro. Para repetir uma célula do seu próprio layout, use o array nativo de instâncias do KLayout: uma PCell de biblioteca não a enxerga.

## O menu Litho Toolbox
O KLayout ganha o menu **Litho Toolbox**, com o que o app para Android tem e o KLayout não, ou não tão bem:
*   **Código de barras, QR ou Data Matrix** e **Série numerada de códigos:** escolha antes uma camada na lista. Cada código é uma célula, e o desfazer o remove. Abra o KLayout com `klayout -e`, porque o modo de visualização não edita.
*   **Abrir Gerber:** um ou mais arquivos, ou um ZIP, com uma camada para cada arquivo. Use-o no lugar de File > Open: ao menos até a versão 0.30.14, o KLayout desenha arcos com só 32 lados por volta e ignora furos redondos em ilhas retangulares e poligonais.
*   **Salvar como Gerber (.zip):** a célula mostrada, com um arquivo para cada camada. Os rótulos não são incluídos.

QR e Data Matrix precisam de dois pacotes pequenos (`segno` e `ppf.datamatrix`), que o `install.sh` baixa. Na instalação manual, o KLayout oferece o download na primeira vez. O Code 128 e o Gerber não precisam deles.

## Testando os PCells localmente
Você pode validar que todas as PCells estão compilando e gerando geometria sem erros executando o script de teste incluído (em modo batch):
```bash
klayout -b -r python/test_all_pcells.py
```
O menu é testado dentro do programa, depois do `install.sh`:
```bash
klayout -e -rm python/test_menu.py
```

## Estrutura do Repositório
*   `grain.xml`: Metadados do pacote KLayout.
*   `install.sh`: Script de instalação rápida para sistemas baseados em Unix.
*   `pymacros/`: Macros autorun que carregam as bibliotecas (`register_library.lym`) e o menu (`litho_menu.lym`) ao iniciar o KLayout.
*   `python/`: Implementação das PCells e helpers de desenho (`cnst_extended.py`, `cnst_extended_pcells.py`, `register_library.py`).
*   `python/litho_menu.py`, `litho_barcodes.py`, `litho_gerber.py`: o menu e suas ferramentas. O app para Android usa os dois últimos.
*   `python/test_all_pcells.py`, `python/test_menu.py`: Scripts de validação.

## Fonte Original e Créditos
Este projeto é uma portabilidade direta em Python das estruturas geométricas e algoritmos contidos no **CNST Nanolithography Toolbox**, desenvolvido e mantido pelo *National Institute of Standards and Technology (NIST)*.
*   **Fonte Original:** [NIST CNST Nanolithography Toolbox](https://www.nist.gov/cnst/co-shared-nanofabrication-project/cnst-nanolithography-toolbox)
*   **Documentação e Código de Referência:** O comportamento e parâmetros das PCells foram baseados na versão Java original do toolbox.

## Licença
Este repositório é software livre sob a [GNU General Public License](LICENSE), versão 3 ou posterior. O app para Android inclui o KLayout, que usa essa licença.

O NIST coloca o toolbox original em domínio público nos Estados Unidos (17 U.S.C. § 105), sem garantia, e pede que o uso seja citado. Isso não muda: a licença acima vale para esta portabilidade, e não para o original. Este projeto não tem vínculo com o NIST nem é endossado por ele.

## Modelo de Inteligência Artificial Utilizado
Toda a codificação da portabilidade, refatoração de código, correções de geometria, remoção de duplicatas, testes automatizados e estruturação deste repositório foram criados e executados por:
*   **Assistente de IA:** Antigravity (um assistente de IA agente de codificação projetado pela equipe do Google DeepMind).
*   **Modelo de LLM Base:** Gemini 1.5 Pro (Google DeepMind).
