# Organograma do projeto

> Leia este arquivo antes de começar qualquer tarefa e atualize-o ao terminar.
> Última atualização: 2026-12-26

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

## A fazer

- [ ] Trocar `int(x/dbu)` (trunca) por uma função única com `floor(x/dbu + 0.5 + 1e-6)`. Medido, aguarda
      decisão do usuário. Muda 89 das 166 PCells nos valores padrão. Não usar `round()` puro: erra a
      largura de formas centradas e parte a `foldedSpring2E` com fendas de até 2 nm em algumas dimensões.
- [ ] Conferir fendas de até 2 nm em `directionalCoupler4` (já nos valores padrão) e `Polar_Array`;
      aparecem com qualquer arredondamento
- [ ] Contagens como `int(L/período)` também truncam: `int(0.3/0.1)` dá 2 (ex.: `register_library.py:34`)
- [ ] READMEs citam 147 PCells; são 166 nomes registrados, incluindo aliases
- [ ] Conferir se MATA/MATALW devem ser iguais com os valores padrão (hoje são)
- [ ] `register_library.lym` recarrega só `register_library`, não os módulos `cnst_extended*`
- [ ] Comparar a geometria com o original em Java
- [ ] Fluxo git: criar `develop`, tag/release (nenhuma existe) e usar Conventional Commits
