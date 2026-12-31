# Campos sem efeito

**Situação: aprovada pelo usuário em 31/12/2026 e aplicada na 0.13.4** (grupos A, B e C). A descrição de Separation da
`spiralDelayLineArch`, da `spiralDelayLineArchV2` e das versões `Inv` diz que o vão real é (Separation - Width)/2.

## Regras

- Nenhum parâmetro é removido nem renomeado, e nenhum desenho muda nos valores padrão.
- Um campo escondido continua gravado no arquivo com o valor que tinha.
- Como foi medido: cada campo foi alterado em até 25 combinações sorteadas dos outros, para cada estilo. Está na lista quando o
  desenho não mudou em nenhuma.

## A. Esconder sempre: 53 PCells

A PCell nunca usa o campo.

| PCell | Campos a esconder |
|---|---|
| `Apodized_Grating` | Increment (`increment`) |
| `cantileverCE` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverCEPaddle` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`) |
| `cantileverHCF` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverHCH` | Length (`length`), Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverHPaddle` | Length 2 (`length2`), Length 3 (`length3`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverHR` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverHTrap` | Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverHTri` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverL`, `cantileverP`, `cantileverSine` | End Length (`endL`) |
| `cantileverLSE`, `cantileverNLSE` | Variance / Step (`variance`) |
| `cantileverPB2` | Top Width (`widthTop`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverPB3` | Top Width (`widthTop`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSCF` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSCH` | Length (`length`), Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSPaddle` | Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSR` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSTrap` | Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverSTri` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 2 (`length2`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverUC` | Top Width (`widthTop`), Top Length (`lengthTop`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverUCC`, `cantileverUCP` | Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverUCF` | Top Width (`widthTop`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `cantileverUR` | Top Width (`widthTop`), Length 3 (`length3`), Hollow Width/Inset (`hollowW`), Triangle/Tip Height (`triangleHeight`), Curvature Radius (`radius`), Gap (`gap`), Fillet Radius X1 (`rX1`), Fillet Radius Y1 (`rY1`), Fillet Radius X2 (`rX2`), Fillet Radius Y2 (`rY2`), Paddle Width (`paddleW`), Paddle Length (`paddleL`) |
| `foldedSpring1A`, `foldedSpring1B`, `foldedSpring2A`, `foldedSpring2B`, `foldedSpring2C`, `foldedSpring2D` | Number of Sides (circular styles) (`num_sides`), Diameter (`diameter`) |
| `foldedSpring2E`, `foldedSpring2F`, `foldedSpring2G`, `foldedSpring2H` | Diameter (`diameter`) |
| `foldedSpring2I`, `foldedSpring2J` | Base Height (`baseHeight`), Base Width (`baseWidth`) |
| `MAR2`, `MAR2s` | Width 1b (`W1b`), Width 2b (`W2b`) |
| `MAR3`, `MAR3s`, `MARC`, `MARCs` | Width 1b (`W1b`), Width 2b (`W2b`), Side Length (`lengthSide`) |
| `MARA`, `MARAs` | Width 1b (`W1b`), Width 2b (`W2b`), Lower Space (`lowerSpace`) |
| `MAT3`, `MAT3s` | Side Length (`lengthSide`) |
| `MATA`, `MATAs` | Lower Space (`lowerSpace`) |
| `MATALW`, `MATALWs` | Length 2 (`L2`), Width 2a (`W2a`), Width 2b (`W2b`), Lower Space (`lowerSpace`) |

## B. Esconder conforme a escolha: 26 PCells

O campo some só enquanto a escolha não o usa, e volta quando ela muda.

### Marcas de alinhamento, por Style

`align3Level`, `alignFFFB1`, `alignFFFB2`, `Alignment_Mark`, `alignVern`, `alignVernLb1`, `alignVernLb2`

| Escolha | Campos a esconder |
|---|---|
| Cross | `layer2`, `layer3`, `box_size`, `box_w`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| Box | `layer2`, `layer3`, `cross_w`, `cross_l`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| Both | `layer2`, `layer3`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| alignFFFB1 | `layer3`, `cross_w`, `cross_l`, `box_size`, `box_w`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| alignFFFB2 | `layer3`, `cross_w`, `cross_l`, `box_size`, `box_w`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| align3Level | `cross_w`, `cross_l`, `box_size`, `box_w`, `vern_reso`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| alignVern | `layer3`, `cross_w`, `cross_l`, `box_size`, `box_w` |
| alignVernLb1 | `layer3`, `cross_w`, `cross_l`, `box_size`, `box_w`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |
| alignVernLb2 | `layer3`, `cross_w`, `cross_l`, `box_size`, `box_w`, `inv_l`, `inv_w`, `l1_inv`, `l2_inv` |

### Flexuras, por Type

`Anchored_Flexures`, `flexure2A`, `flexure2B`, `flexure2C`, `flexure2D`, `flexure2E`, `flexure4B`, `flexure4C`, `flexure4D`, `flexure4E`

| Escolha | Campos a esconder |
|---|---|
| V2A | `width2`, `width3`, `width4`, `width5`, `length3`, `length4`, `length5`, `length6`, `gap`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V2B | `width2`, `width3`, `width4`, `width5`, `length3`, `length4`, `length5`, `length6`, `gap`, `base_extent`, `amplitude`, `periods` |
| V2C | `width2`, `width3`, `width4`, `width5`, `length4`, `length5`, `length6`, `gap`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width` |
| V2D | `width5`, `width_mass`, `length_mass`, `gap`, `base_height`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V2E | `length5`, `length6`, `width_mass`, `length_mass`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V4A | `width2`, `width3`, `width4`, `width5`, `length3`, `length4`, `length5`, `length6`, `gap`, `base_width`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V4B | `width2`, `width3`, `width4`, `width5`, `length3`, `length4`, `length5`, `length6`, `length_mass`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V4C | `width2`, `width3`, `width4`, `width5`, `length5`, `length6`, `length_mass`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V4D | `width4`, `width5`, `length3`, `length4`, `length5`, `length6`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |
| V4E | `width5`, `length6`, `width_mass`, `length_mass`, `gap`, `base_extent`, `connector_height`, `connector_width`, `square_height`, `square_width`, `amplitude`, `periods` |

### Padrões de resolução, por Style

`Resolution_Test_Pattern`, `resoPattern`, `resoPatternLSA`, `resoPatternPi`

| Escolha | Campos a esconder |
|---|---|
| RS | `rad`, `start_w`, `end_w`, `delta_w`, `space`, `n` |
| LS | `rad`, `start_w`, `end_w`, `delta_w`, `space`, `n` |
| RSA | `width`, `rad`, `n` |
| LSA | `width`, `rad`, `n` |
| Star | `height`, `num_lines`, `start_w`, `end_w`, `delta_w`, `space`, `n` |
| PiStar | `width`, `height`, `num_lines`, `start_w`, `end_w`, `delta_w`, `space` |

### Marcas personalizadas, por Type

`alignMarksCustom`, `Alignment Marks - Custom`

| Escolha | Campos a esconder |
|---|---|
| 1 | `PL`, `PW`, `LX`, `d`, `BL`, `BW` |
| 2 | `LX`, `d`, `BL`, `BW` |
| 3 | `d`, `BL`, `BW` |
| 4 | `PL`, `PW`, `LX` |

### Espirais, por Style

`Spirals`

| Escolha | Campos a esconder |
|---|---|
| Archimedean | `a`, `b` |
| Fermat | `separation`, `b` |
| Logarithmic | `separation` |

### Tons de cinza, por Style

`Grayscale`

| Escolha | Campos a esconder |
|---|---|
| Linear N-GON | nenhum |
| Linear RECT | `num_sides` |
| Ramp Up/Down | `num_sides` |
| Ramp | `num_sides` |

### Moldura de retículo, por Tool

`Reticle_Barcode_Frame`

| Escolha | Campos a esconder |
|---|---|
| ASML | `label_text` |
| Contact 5-Inch | `barcode_text`, `label_text`, `bar_w`, `bar_h` |
| Contact 7-Inch | `barcode_text`, `label_text`, `bar_w`, `bar_h` |

## C. Fazer funcionar

| PCell | Campo | Antes | Agora |
|---|---|---|---|
| `Vernier_With_Labels` | Label 1 e Label 2 | O texto não aparecia: saía um bloquinho no lugar | Nova caixa "Draw the labels", **desligada no padrão**. Ligada, desenha os textos no lugar dos bloquinhos |
| `Reticle_Barcode_Frame` | Label Text | Com as ferramentas Contact, saía uma caixa de 20 x 2 mm no lugar do texto | Nova caixa "Draw the label", **desligada no padrão**. Ligada, desenha o texto nessa área. Com ASML, o campo some, e o texto sai também do nome exibido: não sabemos onde o original o põe |
| `Grayscale`, `Spirals`, `Fractals`, `Reticle_Barcode_Frame`, `Photonic_Crystal` | Style, Output Mode, Tool, Lattice | Era preciso digitar o nome exato | Lista para escolher, com os mesmos valores |

## D. Deixar como está

- `n_clad` na `Grating_Coupler` e na `Grating_Coupler_With_Waveguide`: não muda o desenho, porque o período pedido já o fixa, mas
  serve para recusar combinações impossíveis.
- `delta_radius` na `GuckelRingArray`: vale quando Radius End é maior que Radius Start.
- Campos da célula nos três arrays: valem quando há um nome em "PCell or Cell to Array".
- Campos ligados a uma caixa, como os da inversão: continuam visíveis com a caixa desligada.

## Textos fora da lista

Nas PCells do grupo C, um layout salvo pode ter um texto que não está na lista. O desenho dele não muda, nem ao editar outro campo:

| Campo | Texto fora da lista | A lista mostra |
|---|---|---|
| Lattice da `Photonic_Crystal` | desenhava hexagonal, até com "square" | Hexagonal |
| Output Mode da `Grayscale` | valia como Datatypes | Datatypes |
| Style da `Grayscale`, da `Spirals` e da `Fractals`; Tool da `Reticle_Barcode_Frame` | não desenhava nada | None (draws nothing) |

A opção "None" foi acrescentada para isso: sem ela, o KLayout trocaria o texto pela primeira opção ao editar qualquer campo.

## Casos discutíveis, escondidos com a aprovação do usuário

1. `MATALW` e `MATALWs`: L2, W2a e W2b não têm efeito, porque as alavancas de cima repetem as de baixo. **Para L2, W2a e W2b
   independentes, use a `MATA` ou a `MATAs`.** Continua a dúvida dos nomes: os estilos internos (`TrapVLW` na MATA e `TrapCONST` na
   MATALW) sugerem que podem estar trocados em relação ao original em Java.
2. `Apodized_Grating`: Increment não entra em nenhuma conta, e não sabemos o papel dele no original.
3. `cantileverSCH` e `cantileverHCH`: Length não tem efeito, porque a alavanca é só um arco de um quarto de volta, definido por
   Curvature Radius.
