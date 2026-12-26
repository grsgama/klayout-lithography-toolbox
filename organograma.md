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

## A fazer

- [ ] Teste: `test_all_pcells.py` não detecta erro em `produce_impl` (o KLayout registra o erro
      sem lançar exceção). Verificar `layout.error_layer()` e geometria vazia.
- [ ] Remover definições sobrescritas: `draw_comb_drive_v1` (`cnst_extended.py:639`, vale a da 1480)
      e `CantileverCEPaddlePCell` (`cnst_extended_pcells.py:2008`, vale a da 3408)
- [ ] `draw_text` (`cnst_extended.py:405`) tem `except: pass`: rótulos podem sumir sem aviso
- [ ] Coordenadas usam `int(x/dbu)`, que trunca; avaliar `round` (erro de até 1 dbu)
- [ ] READMEs citam 147 PCells; são 166 nomes registrados, incluindo aliases
- [ ] Conferir se MATA/MATALW devem ser iguais com os valores padrão (hoje são)
- [ ] `register_library.lym` recarrega só `register_library`, não os módulos `cnst_extended*`
- [ ] Comparar a geometria com o original em Java
- [ ] Fluxo git: criar `develop`, tag/release (nenhuma existe) e usar Conventional Commits
