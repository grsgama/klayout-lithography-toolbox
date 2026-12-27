# Organograma do projeto

> Leia este arquivo antes de começar qualquer tarefa e atualize-o ao terminar.
> Última atualização: 2026-12-27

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

python/test_all_pcells.py   instancia todas as PCells com os valores padrão
install.sh                  copia o pacote para ~/.klayout/salt (Linux/macOS)
grain.xml                   metadados do pacote (versão 0.0.1)
```

Para adicionar uma PCell: função de desenho em `cnst_extended.py` → classe em
`cnst_extended_pcells.py` → `register_pcell(...)` em `register_library.py`.

## Como testar

Com o KLayout: `klayout -b -r python/test_all_pcells.py`

Sem o KLayout: `pip install klayout` e `python python/test_all_pcells.py`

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
- [x] `Polar_Array` não repete cópias coincidentes (0° e 360°, voltas múltiplas, raio zero)
- [x] Arrays aceitam `cell_params` (`nome=valor; nome=valor`), validado por `parse_pcell_params()`
- [x] Fenda do `Polar_Array`: não é defeito, são duas formas distintas que ficaram a 1 nm naquela dimensão

## A fazer

- [ ] `Hexagonal_Array`: linhas a `2*dx*cos(30°)`, o dobro de uma rede hexagonal regular; conferir com o Java
- [ ] `directionalCoupler4`: defeito confirmado, aguarda decisão do usuário. A curva em S é um `pya.Path` cuja
      ponta segue a 1ª corda da Bézier (1,3° nos valores padrão), não a tangente horizontal. Isso deixa uma ponte
      de 2-4 nm que interrompe a trincheira entre os guias em x = ±L1/2 e inclina as pontas externas (~12 nm).
      Correção testada em cópia: em `draw_directional_coupler_sbend`, montar o polígono com as normais
      analíticas da Bézier; a ponte some e a trincheira fica com 3 peças em vez de 5.
- [ ] `Grating_Coupler_With_Waveguide` também faz `pya.Path` sobre uma Bézier (`cnst_extended_pcells.py:1229`);
      conferir se tem o mesmo defeito
- [ ] `Grating_Coupler` e `Grating_Coupler_With_Waveguide`: `math domain error` quando
      `n_eff - lambda0/grating_period` sai de [-1, 1]; validar os parâmetros e dar mensagem clara
- [ ] READMEs citam 147 PCells; são 166 nomes registrados, incluindo aliases
- [ ] Conferir se MATA/MATALW devem ser iguais com os valores padrão (hoje são)
- [ ] `register_library.lym` recarrega só `register_library`, não os módulos `cnst_extended*`
- [ ] Comparar a geometria com o original em Java
- [ ] Fluxo git: criar `develop`, tag/release (nenhuma existe) e usar Conventional Commits
