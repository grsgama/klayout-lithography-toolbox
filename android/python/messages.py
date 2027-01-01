"""Portuguese for the messages of the editor and of the PCells. {}: a part that changes.

The code raises them in English; the app calls translate before it shows them. test_editor.py
fails if a message is missing here. tools.py has both languages in the code itself.
"""
import re

import tools

PORTUGUESE = {
    # editor.py
    "{}: invalid value '{}'": "{}: valor inválido '{}'",
    "Unknown format: {}": "Formato desconhecido: {}",
    "Choose a layer first": "Escolha uma camada primeiro",
    "The current layer is hidden": "A camada atual está oculta",
    "Nothing is selected": "Nada está selecionado",
    "Nothing was copied": "Nada foi copiado",
    "Cell '{}' is not in this layout": "A célula '{}' não está neste layout",
    "Cell '{}' cannot be placed inside itself": "A célula '{}' não pode ficar dentro dela mesma",
    "Select polygons, boxes or paths": "Selecione polígonos, caixas ou caminhos",
    "Select two or more polygons, boxes or paths": "Selecione dois ou mais polígonos, caixas ou caminhos",
    "Select shapes": "Selecione formas",
    "Select instances": "Selecione instâncias",
    "At least {} points are needed": "São necessários pelo menos {} pontos",
    "Select only one object": "Selecione só um objeto",
    "Width and height must be positive": "Largura e altura devem ser positivas",
    "Width must be positive": "A largura deve ser positiva",
    "Columns and rows must be 1 or more": "Colunas e linhas devem ser 1 ou mais",
    "The cell needs a name": "A célula precisa de um nome",
    "Cell '{}' already exists": "A célula '{}' já existe",
    "Cells of a library cannot be renamed": "Células de uma biblioteca não podem mudar de nome",
    "The cell being shown cannot be deleted": "A célula mostrada não pode ser apagada",
    "Layer {} already exists": "A camada {} já existe",
    "The value must be positive": "O valor deve ser positivo",
    # drc.py
    "Unknown check '{}'": "Verificação desconhecida '{}'",
    "The two layers must be different": "As duas camadas devem ser diferentes",
    "Value: must be a positive number, not '{}'": "Valor: deve ser um número positivo, e não '{}'",
    "Value: too small": "Valor: pequeno demais",
    "write {}.0 for µm": "escreva {}.0 para µm",
    "unknown name '{}'": "nome desconhecido '{}'",
    "not supported by the app": "o app não aceita",
    "wrong arguments": "argumentos errados",
    "{}: the value is smaller than the database unit, {} µm": "{}: o valor é menor que a unidade do layout, {} µm",
    "There is already a rule named '{}'": "Já existe uma regra chamada '{}'",
    "There are no rules": "Não há regras",
    "Run the check first": "Faça a verificação primeiro",
    # documents.py
    "This layout is not open any more": "Este layout não está mais aberto",
    "No more than {} layouts can be open: close one first": "Só é possível abrir {} layouts ao mesmo tempo: feche um antes",
    # litho_gerber.py
    "The ZIP is too large": "O ZIP é grande demais",
    "The ZIP cannot be read": "Não foi possível ler o ZIP",
    "There are no Gerber files in the ZIP": "Não há arquivos Gerber no ZIP",
    "The drill file has no unit or number format: {}": "O arquivo de furação não informa a unidade ou o formato dos números: {}",
    "The Gerber file has no number format": "O arquivo Gerber não informa o formato dos números",
    "The Gerber file is cut": "O arquivo Gerber está incompleto",
    "This is not a Gerber file: {}": "Este não é um arquivo Gerber: {}",
    "The layout is too large for Gerber": "O layout é grande demais para Gerber",
    "There is nothing to save": "Não há nada a salvar",
    # view3d.py
    "Invalid height": "Altura inválida",
    "The thickness must be positive": "A espessura deve ser positiva",
    "There is nothing to show": "Não há nada a mostrar",
    "Too much detail for the 3D view. Zoom in, then show only the visible area":
        "Detalhes demais para a visão 3D. Aproxime o desenho e mostre só a área visível",
    "Too much detail for the 3D view: zoom in further": "Detalhes demais para a visão 3D: aproxime mais",
    "The line is too short": "A linha é curta demais",
    # app_bridge.py and the PCells
    "PCell '{}' not found in library '{}'": "A PCell '{}' não existe na biblioteca '{}'",
    "Design Wavelength, Cladding Index and Grating Period must be greater than 0":
        "Comprimento de onda, índice do revestimento e período da grade devem ser maiores que 0",
    "Incompatible Design Wavelength ({} um), Effective Index ({}), Cladding Index ({}) and Grating Period ({} um): "
    "(n_eff - wavelength/period) / n_clad = {}, but it must be from -1 to 1.{}":
        "Comprimento de onda ({} µm), índice efetivo ({}), índice do revestimento ({}) e período da grade ({} µm) "
        "incompatíveis: (n_eff - onda/período) / n_clad = {}, mas deve ficar entre -1 e 1.{}",
    " For this wavelength and these indices, use a period of {}.": " Para esta onda e estes índices, use um período de {}.",
    "at least {} um and at most {} um": "no mínimo {} µm e no máximo {} µm",
    "at least {} um": "no mínimo {} µm",
    "at most {} um": "no máximo {} µm",
    "Invalid value '{}' for parameter '{}': {}": "Valor inválido '{}' para o parâmetro '{}': {}",
    "expected a number, e.g. 2.5": "deve ser um número, como 2.5",
    "expected an integer": "deve ser um número inteiro",
    "expected true or false": "deve ser true ou false",
    "expected a layer, e.g. 5/0": "deve ser uma camada, como 5/0",
    "expected one of {}": "deve ser um destes: {}",
    "Invalid parameter '{}': use name=value; name=value": "Parâmetro inválido '{}': use nome=valor; nome=valor",
    "Unknown parameter '{}'. Available: {}": "Parâmetro desconhecido '{}'. Existem: {}",
    "Parameter '{}' given more than once": "Parâmetro '{}' informado mais de uma vez",
    "Parameter '{}' cannot be set as text": "O parâmetro '{}' não pode ser informado como texto",
    "Cell parameters were given, but no cell to array": "Há parâmetros da célula, mas falta a célula a repetir",
    "Library '{}' not found": "A biblioteca '{}' não existe",
    "Cell '{}' not found in library '{}'": "A célula '{}' não existe na biblioteca '{}'",
    "Barcode '{}' not drawn: {}": "Código de barras '{}' não desenhado: {}",
    "the text is empty": "o texto está vazio",
    "the text starts or ends with a space": "o texto começa ou termina com um espaço",
    "more than 12 characters": "mais de 12 caracteres",
    "a Code 39 barcode cannot write {}": "um código de barras Code 39 não aceita {}",
    "the grating would have more than {} lines: p1 is in micrometers": "a rede teria mais de {} linhas: p1 é em micrômetros",
    "'{}' is not a PCell and has no parameters": "'{}' não é uma PCell e não tem parâmetros",
}
# Names of values, inside of the messages above
WORDS = {
    "Layer": "Camada", "Size": "Tamanho", "Radius": "Raio", "Points": "Pontos", "Columns": "Colunas", "Rows": "Linhas",
    "Rotation": "Rotação", "Thickness": "Espessura", "Grid": "Grade", "Width": "Largura", "Height": "Altura",
    "Scale": "Escala", "Heights": "Alturas",
}


def _pattern(english):
    return re.compile("(.*?)".join(re.escape(part) for part in english.split("{}")), re.DOTALL)


_PATTERNS = [(_pattern(english), portuguese) for english, portuguese in PORTUGUESE.items()]


def portuguese(text):
    if text in WORDS:
        return WORDS[text]
    line = re.fullmatch(r"Line (\d+): (.*)", text, re.DOTALL)
    if line:
        # Another message, then the line itself: both may have ": "
        parts = line[2].split(": ")
        options = [": ".join(parts[:i]) for i in range(1, len(parts) + 1)]
        message = next((o for o in options if portuguese(o) != o and o not in WORDS), "")
        return f"Linha {line[1]}: {portuguese(message)}{line[2][len(message):]}"
    for pattern, translation in _PATTERNS:
        found = pattern.fullmatch(text)
        if found:
            parts = iter(found.groups())
            return re.sub(r"\{\}", lambda _: portuguese(next(parts)), translation)
    return text


def translate(text):
    return portuguese(text) if tools.language == "pt" else text
