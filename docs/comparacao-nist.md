# Comparação das PCells com os exemplos do NIST

Feita em 01/01/2027, a pedido do usuário, **sem mudar nenhuma PCell**. Biblioteca na versão 0.15.2. Original: versão 2016.10.01,
pela cópia pública `nmz787/CNST_Nanolithography_Toolbox` (só leitura): scripts `Examples/CNSTscripting/*.cnst` e os GDS gerados por eles.

Como: cada PCell foi desenhada com os parâmetros de um exemplo e comparada com o GDS, camada por camada. Dúvidas foram tiradas no
manual e no código compilado (lido com `javap`, nunca executado).
Limites: um ou poucos exemplos por PCell, com os parâmetros dele; rótulos de texto não foram comparados.

**Situação (0.15.3, branch `fix/correcoes-nist`, aprovada pelo usuário):** corrigidas as de importância alta e média, menos a `ArchV2` e a
`Fractals`, que ficam só documentadas aqui. As sete que mudam o desenho, também em layouts salvos: `Reticle_Barcode_Frame` (ASML),
`cantileverUCC`, `alignFFFB1`, `alignFFFB2`, `align3Level`, `alignVern` (e estes estilos na `Alignment_Mark`) e `Bolometer`. Todas elas
passaram a coincidir com os exemplos (até 10 nm), menos o rótulo e o logotipo da moldura. As tabelas abaixo descrevem a versão 0.15.2.

**Corrigidas depois, na 0.15.4, também com aprovação do usuário:** `alignVernLb1` e `alignVernLb2`, com o mesmo erro da cruz pela metade. A
cruz e os verniers ficaram idênticos ao NIST; o número da camada continua um pouco acima (no NIST ele é centrado em y = 140 µm). A
primeira versão deste documento dizia, por engano, que nelas só os rótulos eram diferentes.

## Diferenças

### Alta

| PCell | Diferença | Correção proposta | Muda o que já existe? |
|---|---|---|---|
| `Reticle_Barcode_Frame` (ASML) | O código de barras não é Code 39: os 18 caracteres da tabela `code39_map` estão errados (4 ou 5 elementos largos, em vez de 3; "0" e "7" iguais). As barras não são decodificadas como nada. As do NIST dão `*BARCODE4*`. Caractere fora de 0-9, A-F, "-" e "*" vira "0" sem aviso | Tabela completa (44 caracteres) e recusa, com aviso, do que não existe | Sim, as barras |
| `Reticle_Barcode_Frame` (ASML) | Faltam as duas marcas inferiores, as diagonais das marcas de cima e o rótulo. Barras do NIST: 5 mm de comprimento, 200 e 450 µm de largura, x de 66,5 a 71,5 mm, y de 15,5 a 42,8 mm. Nossas: 3 mm, 100 e 300 µm, x de 66 a 69 mm, a partir de y = 29,15 mm e no sentido contrário de leitura | Completar a moldura e usar as medidas do NIST | Sim |
| `cantileverUCC` | `length2` é usado como posição, e não como comprimento. Com L2 > 0, a viga do centro deveria ir de L1-L2 a L1; no exemplo, NIST de 0,4 a 14,4 µm e a nossa de 14,4 a 18,4 µm. L2 < 0 também sai errado | `LBOT = length - length2` se L2 > 0; senão, `length` | Sim |

### Média

| PCell | Diferença | Correção proposta | Muda o que já existe? |
|---|---|---|---|
| `alignFFFB1` | Braços da cruz da camada 1 mais curtos: 60 µm no total, e não 120 | Alongar os braços | Sim |
| `align3Level`, `alignVern`, `alignVernLb1`, `alignVernLb2` | Cruz com a metade do comprimento do NIST | Alongar os braços | Sim |
| `alignFFFB2` | Camada 1 com 100 µm, e não 120. Na camada 2, o quadro é fechado junto à cruz; no NIST há um vão | Igualar ao NIST | Sim |
| `Bolometer` (L e U) | Quadro da camada D com os cantos retos; no NIST, arredondados | Arredondar | Sim |
| `cantileverUCP` | O NIST tem dois comprimentos (abaixo e acima); aqui um só serve aos dois | Campo novo, opcional | Não |
| `foldedSpring2I`, `2J` | O campo "Diameter" é usado como **raio** do eletrodo | Só trocar o nome exibido | Não |
| `spiralDelayLineArchV2` e `V2Inv` | Com voltas puladas, a ligação no centro é uma reta; no NIST é um S. O passo também é outro: NIST `S`, aqui `S + W` | **Não mexer** (layouts do usuário). Só documentar: para o passo do NIST, usar Separation = S - W | Não |
| `Fractals`, Sierpinski Carpet | O NIST desenha os quadrados que aqui são os furos, com o campo valendo 1/3 da largura total | Não mexer; estilo novo, se fizer falta | Não |
| `Apodized_Grating` | `p1` minúsculo (o exemplo do NIST usa metros, 4,3e-7) faz calcular centenas de milhões de linhas e trava | Limitar o número de linhas | Não |

### Baixa

| PCell | Diferença | Proposta |
|---|---|---|
| `Grayscale` | "Ramp Up/Down" é a rampa simples e "Ramp" é a dupla (sobe e desce). Desenho certo, nomes trocados | Trocar só os nomes exibidos |
| `L_Shape` | No NIST, L2 é a altura total; aqui é a altura acima do outro braço | Explicar na descrição |
| `Rounded_Rectangle` | No NIST, o campo é o diâmetro do canto; aqui é o raio | Nada |
| `resoPatternLSA` e estilo RSA | Distância entre os grupos diferente; cada grupo com as larguras pedidas. Na LSA falta um L pequeno no canto | Nada |
| `bentBeamArray` | O NIST põe o ponto em todas as vigas menos a última; aqui a primeira também fica sem | Opcional |
| `arrowJunction` | Ponta 0,3 µm mais curta | Nada |
| `spiralDelayLineArch`, `Fermat` e `Inv` | Sem as pontas arredondadas do NIST | Nada |
| `Apodized_Grating` | 4 linhas a mais em 692 (1,8 µm em 300) | Nada |

### De propósito (deixar como está)

`foldedSpring2D`, `2H` e `2J` (mola sempre ligada à segunda âncora); `linearDriveV1` (distância igual ao Gap pedido; no NIST ela sai
`gap + length2/2`); `cantileverHTrap` (parede medida na perpendicular); pontas das barras laterais da `MATA` e da `MATALW`.

Erro do próprio NIST: a espiral retangular ignora o número de voltas e desenha sempre 10. A `Rectangular_Spiral` faz o que é pedido.

## Iguais ao NIST nos exemplos (diferença de até 20 nm)

- **Formas:** torusW, star, cross, rectSUshape, circleWave, torusWaveIn, torusWaveOut, Torus_Arc; Vicsek Saltire, Vicsek Cross e
  Sierpinski Triangle (estes três, só por área e tamanho)
- **MEMS:** bentBeam, straightSpring, straightSpringE, circularSpringE, Circular_Spring, biMorph, foldedSpring1A, 1B, 2A, 2B, 2C, 2E,
  2F, 2G, combRadialV1, combRadialV2, combDriveV1, gearT, Suspended_Fluid_Cell, Diamond_Ring, GuckelRingArray
- **Alavancas:** cantileverL, P, Sine, LSE, NLSE, SR, STri, STrap, SPaddle, SCH, SCF, HR, HTri, HPaddle, HCH, HCF, PB2, PB3, UR, UCF, UC,
  CE, CEPaddle; MARA, MARC, MAR2, MAR3, MAT2, MAT3
- **Vigas e flexuras:** dcBeamT2, dcBeamC, dcBeam_Rectangular, dcBeam_Torsional, dcBeam_Coupled_Array, flexure2A a 2E, 4B a 4E,
  Anchored_Flexures (V4A)
- **Eletrodos e testes:** Interdigitated_Electrodes (1 a 5), resoPattern, resoPatternPi, estilos RS e LS, tJunction, hJunction, rectTaper,
  meanderSin, meanderSqr, meanderRamp, meanderTri
- **Fotônica:** directionalCoupler1 a 4, raceTrack, Grating_Coupler_With_Waveguide (normal e inversa), Exponential_Taper, S_Bend_Funnel,
  Bend_180_Degree_Inverse (com e sem fenda), Photonic_Crystal hexagonal (`ny` conta linhas; no NIST, pares de linhas)
- **Outras:** spiralArch, spiralFermat, spiralLog, alignMarksCustom (1 a 4), Grayscale (elipses, retângulos e rampas), Hexagonal_Array;
  Vernier (menos os rótulos)

## Não comparadas

- **Sem exemplo equivalente encontrado:** linearDriveL1, circleThree, Comb_Drive, Cantilever, Folded_Spring, Bent_Beam_Actuator, Vernier_Caliper, Ring_Disk,
  Bezier_Taper, Radial_Comb_Drive e Radial_Comb_Drive_Hub, Inverse_Spiral_Delay_Line e Spiral_Delay_Line
- **Projeto ou parâmetros diferentes do NIST:** Gear, Grating, cantileverCustom (no NIST é uma lista de larguras), Y_Splitter (no NIST cada braço tem o seu
  tamanho), labelMaker, Grating_Coupler sozinha, moldura "Contact" (o NIST tem rótulo e logotipos; aqui, só o rótulo)
- **Não feitas:** Rectangular_Array, Polar_Array
