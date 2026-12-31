# Revisão das 166 PCells

Feita na versão 0.13.2 (`main` `5a17c39`), sem mudar desenhos. **Os grupos A e B foram corrigidos na 0.13.3**; os grupos C e D
continuam como estavam. Sem o Java original do NIST, "defeito" aqui
significa que o desenho contraria o próprio parâmetro ou não funciona como o dispositivo do nome.

Como foi feita: cada parâmetro das 166 PCells foi variado para ver se o desenho muda; peças soltas, âncoras, vãos e espessuras
foram medidos; e todas foram olhadas em imagem com os valores padrão (as oito versões de nome terminado em "s" usam o mesmo
código das originais). Não é uma prova de que as demais estejam certas: elas só não mostraram problema nessas verificações.

![Exemplos](revisao-pcells.png)

## A. Defeitos no código (11 PCells)

| PCell | Defeito | Medida |
|---|---|---|
| `Comb_Drive` | Os dois pentes são uma peça só. O vão entre dedos sai (Gap - Width)/2, e a espinha do rotor atravessa os dedos do estator | padrão: vão 0 em vez de 2 µm; continua 1 peça com qualquer Gap testado |
| `Spiral_Delay_Line` | A reta que liga as espirais sai do centro e cruza todas as espiras (curto) | 10 cruzamentos fechados no padrão; não depende de Length |
| `Inverse_Spiral_Delay_Line` | O mesmo traçado, na versão inversa | capa cortada em 11 peças |
| `linearDriveL1`, `linearDriveV1` | A distância entre rotor e estatores é Gap + Length 2 / 2 | padrão: 12 µm em vez de 2 µm |
| `foldedSpring2D` | A perna direita termina a Width/2 da âncora e fica solta | 0,75 µm no padrão, com Length 1 = Length 2 |
| `cantileverHPaddle` | O furo corta a base da pá, que fica solta | 2 peças quando Width - 2 x Hollow >= Top Width |
| `cantileverHTrap` | O topo sai mais largo que Top Width, pela espessura da parede | 4 µm em vez de 3 µm no padrão |
| `flexure2B` | Falta uma das quatro vigas do losango: a parte de baixo não chega à massa | assimétrica; vale para `Anchored_Flexures` tipo V2B |
| `dcBeamT2` | O braço direito começa dentro da moldura e prende a viga de torção; o esquerdo para na moldura | invade a janela em todo o Gap (5 µm no padrão) |
| `cantileverCustom` | Só desenha a base: Start Length, End Length e Variance não têm efeito | nenhuma alavanca |

### Como foram corrigidas (0.13.3)

![Depois da correção](revisao-pcells-corrigidas.png)

O desenho delas muda, inclusive em layouts salvos, quando recalculados. As outras 155 não mudam com os valores padrão;
`Anchored_Flexures` muda só no tipo V2B.

- `Comb_Drive`: vão igual a Gap, sobreposição igual a Overlap, dois pentes separados. A peça fica maior.
- `Spiral_Delay_Line` e `Inverse_Spiral_Delay_Line`: uma espiral dupla com ligação no centro, como a `spiralDelayLineArch`, no
  lugar das duas espirais. O vão é igual a Separation, ao contrário da `spiralDelayLineArch` (grupo C).
  A primeira versão da correção deixava furos de 1 nm no centro com os valores padrão, achados na conferência no computador do
  usuário; foram removidos. **Curva fechada no centro:** o raio ali é cerca de (Width + Separation)/2π, 0,48 µm no
  padrão. Em guia de onda, isso deve causar muita perda; com Width maior que Separation, o centro vira um
  bloco. A `spiralDelayLineArchV2` pula as primeiras voltas e evita esse centro.
- `linearDriveL1` e `linearDriveV1`: distância igual a Gap.
- `foldedSpring2D`: a âncora direita fica no fim da perna, também com Length 1 diferente de Length 2.
- `cantileverHPaddle` e `cantileverHTrap`: parede contínua com a espessura de Hollow Width; topo igual a Top Width.
- `flexure2B`: losango completo. `dcBeamT2`: os dois braços param na moldura, e a peça fica simétrica.
- `cantileverCustom`: de Start Length, somando Variance, até o limite de End Length, para cima ou para baixo (o sinal de
  Variance não importa). **É uma interpretação**: o original talvez
  receba uma lista de comprimentos.

- `foldedSpring2H` e `foldedSpring2J` (achado durante a correção): a perna direita ficava solta com Length 2 menor que Length 1.
  Agora a âncora fica no fim da perna. Com os dois comprimentos iguais, como no padrão, nada muda.

## B. Não funcionavam com os valores padrão (10 PCells, trocados na 0.13.3)

| PCell | O que acontecia | Novo padrão |
|---|---|---|
| `flexure2D` | A estrutura central ficava solta das âncoras (Length 2 maior que metade de Length 1) | Length 2: 40 → 15 |
| `cantileverPB3` | Só saía um bloco, sem aviso | Top Length: 20 → 40 |
| `cantileverUCC`, `cantileverUCP` | A segunda âncora cobria a primeira perna | Top Length: 20 → 60 |
| `cantileverSCF`, `cantileverHCF` | A alavanca encostava na própria base | Curvature Radius: 10 → 15 |
| `straightSpringE`, `circularSpringE` | Os 4 eletrodos saíam sem âncora | Electrode Width: 2 → 6 |
| `spiralDelayLineFermat`, `spiralDelayLineFermatInv` | As espiras se fundiam | Coefficient a: 2 → 10 |

Só muda ao inserir uma PCell nova: os layouts salvos guardam os próprios valores (conferido em GDS e OASIS). Os valores novos
são escolhas para o desenho sair inteiro, não recomendações de projeto. Valores fora da faixa ainda dão os mesmos problemas.

![Novos padrões; nas foldedSpring2H e 2J, Length 2 = 45](revisao-pcells-padroes.png)

## C. Dúvidas que só o Java resolve

- `spiralDelayLineArch`, `spiralDelayLineArchV2` e as versões `Inv`: o vão real é (Separation - Width)/2, isto é, 0,5 µm com
  Separation = 2. Pode ser a definição original: a `Suspended_Fluid_Cell` conta com ela.
- `linearDriveL1` e `linearDriveV1` desenham exatamente a mesma coisa.
- Já conhecidas: distância entre linhas do `Hexagonal_Array`; nomes `MATA` e `MATALW`; posição das alavancas da família MAR/MAT.

## D. Parâmetros que aparecem na tela e não têm efeito

Muitas PCells da mesma família compartilham a mesma tela (`cantilever*`, `flexure*`, `foldedSpring*`, `align*`, `resoPattern*`,
MAR/MAT), e cada uma usa só parte dos campos. Não é erro de desenho, mas confunde. Fora das famílias, sem efeito em nenhum caso:
`increment` na `Apodized_Grating`. Outros só valem com uma opção ligada (por exemplo, os furos da `Cantilever`).
