"""Proteção local dos pedidos enviados ao Gemini.

Só vocabulário fixo de comandos, competência e marcadores saem do computador.
Nomes/textos entre aspas e valores ficam em um mapa temporário em memória.
Palavras fora do vocabulário precisam estar entre aspas; não há envio bruto como fallback.
"""
from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass, field

from sheet_happens.core.domain import MONTHS, ORDINALS, plain
from sheet_happens.core.errors import UserError

TOKEN_PATTERN = r"__PRIV_[0-9A-F]{8}_\d+__"
TOKEN_RE = re.compile(TOKEN_PATTERN)
WORDS = """
a o as os um uma uns umas de do da dos das em no na nos nas para por pelo pela pelos pelas com sem
e ou que se ao aos esta este esses estas esse essa isto isso agora atual atualize atualizar atualiza
mude mudar muda troque trocar troca altere alterar altera substitua substituir passa passe passar
ser seja e sao era ficar fica fique colocar coloque colocar coloque escreva escrever
inquilino inquilina inquilinos inquilinas nome nomes morador moradores locatario locataria
apartamento apartamentos apto aptos apt apt imovel imoveis
valor valores aluguel alugueis caucao calcao deposito contrato inicio iniciar data datas dia dias
vencimento vence vencer vencimentos lavanderia sim nao x vezes
pagamento pagamentos pagou pago paga paguei pagar pagaram registre registrar registra recebido recebi
recebeu recebemos quitar quite quitado apague apagar apaga limpe limpar limpa remova remover remove
todos todas todo toda nenhum nenhuma somente so apenas tire tirar
mes meses ano anos competencia cabecalho coluna proximo proxima novo nova seguinte
vire virar vira virada mude mudar mude mudar informar informe informa
observacao observacoes obs aviso avisos saida entrada anote anotar nota
listar liste lista mostre mostrar ver veja visualizar visualizar consultar consulte consulta
quem qual quais quando ainda pendente pendentes pago pagos nao ja quero gostaria preciso
pdf imprimir imprima impressao previa documento folha planilha r rs
primeiro primeira segundo segunda terceiro terceira quarto quarta quinto quinta sexto sexta
setimo setima oitavo oitava nono nona decimo decima
"""
VOCABULARY = {word: word for word in WORDS.split()}
VOCABULARY.update({plain(month): month.lower() for month in MONTHS[1:]})
VOCABULARY.update({plain(word): word for word in ORDINALS})

# O nome termina na próxima cláusula de alteração, não em conectivos do próprio nome.
NAME_START = re.compile(
    r"(?i)\b(?:(?:inquilin[oa]|locatari[oa]|locatári[oa]|morador|nome)\b[^,;\n]{0,100}?\b(?:para|por)\s+"
    r"|(?:agora\s+)?(?:é|e)\s+(?:da|do)\s+|(?:passa|passe)\s+a\s+ser\s+"
    r"|\d{1,4}\s+(?:agora\s+(?:é|e)|é)\s+(?:(?:da|do|a|o)\s+)?)"
)
NAME_END = re.compile(
    r"[,;\n]|\.\s*(?:$|(?:atualize|mude|troque|apague|vire|registre)\b)"
    r"|\s+(?:e|com)\s+(?:(?:o|a|os|as)\s+)?(?:valor|aluguel|caução|caucao|calção|calcao|"
    r"vencimento|lavanderia|data|inicio|início|contrato|apartamento|apto|\d{2,4}|atualize|mude|troque|vire)\b",
    re.IGNORECASE,
)
LEXEMES = re.compile(
    TOKEN_PATTERN + r"|\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}|"
    r"\d+(?:\.\d{3})*(?:,\d+)?|[^\W\d_]+|\s+|.", re.UNICODE
)
MONTH_WORDS = "|".join(re.escape(plain(month)) for month in MONTHS[1:])


@dataclass
class PrivateRequest:
    nonce: str = field(default_factory=lambda: secrets.token_hex(4).upper())
    values: dict[str, str] = field(default_factory=dict)
    literals: set[str] = field(default_factory=set)
    payload: dict = field(default_factory=dict)

    def bind(self, value: str, *, literal: bool = False) -> str:
        for token, existing in self.values.items():
            if existing == value and (token in self.literals) == literal:
                return token
        token = f"__PRIV_{self.nonce}_{len(self.values)}__"
        self.values[token] = value
        if literal:
            self.literals.add(token)
        return token

    @classmethod
    def prepare(cls, prompt: str) -> PrivateRequest:
        original = json.loads(prompt)
        context = original["contexto"]
        instance = cls()
        month, year = context["mes_H1"], context["ano_H1"]
        if not isinstance(month, int) or not 1 <= month <= 12 or not isinstance(year, int) or not 2000 <= year <= 2199:
            raise UserError("Não consegui conferir o mês e o ano para interpretar o pedido.")
        text = original["pedido_do_usuario"]
        if TOKEN_RE.search(text):
            raise UserError("Remova os marcadores técnicos do pedido e escreva o texto normalmente.")
        # Aspas mantêm quaisquer nomes, telefones, documentos e observações em memória local.
        quoted = re.compile(r'"((?:\\.|[^"\\])*)"|“([^”]*)”|(?<!\w)\x27((?:\\.|[^\x27\\])*)\x27(?!\w)', re.DOTALL)

        def protect_quote(match):
            value = next(v for v in match.groups() if v is not None)
            value = re.sub(r"\\([\\\"'])", r"\1", value)
            return instance.bind(value, literal=True)

        text = quoted.sub(protect_quote, text)
        # Os formatos usuais de troca de inquilino também aceitam nome sem aspas.
        cursor = 0
        while match := NAME_START.search(text, cursor):
            end = NAME_END.search(text, match.end())
            stop = end.start() if end else len(text)
            value = text[match.end():stop].strip().rstrip(".").strip()
            if not value:
                cursor = match.end()
                continue
            if TOKEN_RE.fullmatch(value):
                cursor = stop
                continue
            token = instance.bind(value, literal=True)
            text = text[:match.end()] + token + text[stop:]
            cursor = match.end() + len(token)

        # Campos de texto livre precisam de um literal protegido até quando o valor
        # parece uma palavra do vocabulário (por exemplo, uma pessoa chamada Maio).
        mutation = re.search(r"\b(?:mudar|mude|trocar|troque|alterar|altere|atualizar|atualize|novo|nova)\b", plain(text))
        fields = r"observação|observacao|observações|observacoes|obs|aviso|avisos"
        if mutation:
            fields += r"|nome|inquilino|inquilina|morador|locatario|locatário"
        for match in re.finditer(r"\b(?:" + fields + r")\b", text, re.IGNORECASE):
            chunk = re.split(r"[,;\n]|\s+e\s+(?:o\s+|a\s+)?(?:aluguel|valor|lavanderia|aviso|observação|"
                             r"observacao|troque|mude|atualize|vire)\b", text[match.end():], maxsplit=1,
                             flags=re.IGNORECASE)[0]
            if not any(token in instance.literals for token in TOKEN_RE.findall(chunk)):
                raise UserError('Informe nomes e textos livres entre aspas. '
                                'Exemplo: troque o inquilino do 101 para "Ana Exemplo"; '
                                'observação do 101: "texto da observação".')

        pieces = []
        for match in LEXEMES.finditer(text):
            value = match.group()
            if TOKEN_RE.fullmatch(value):
                pieces.append(value)
            elif value.isspace():
                pieces.append(" ")
            elif value[0].isdigit():
                prefix = plain(text[max(0, match.start() - 40):match.start()])
                is_year = (re.fullmatch(r"20\d{2}|21\d{2}", value) and
                           re.search(rf"\b(?:ano|{MONTH_WORDS})\s+(?:de\s+)?$", prefix + " "))
                is_month = value.isdigit() and 1 <= int(value) <= 12 and re.search(r"\bmes\s+(?:de\s+)?$", prefix + " ")
                pieces.append(value if is_year or is_month else instance.bind(value))
            elif value.isalpha():
                word = plain(value)
                if word == "bella":
                    pieces.append(instance.bind(value))
                elif word in VOCABULARY:
                    pieces.append(VOCABULARY[word])
                else:
                    raise UserError('Para proteger os dados no Gemini, coloque nomes e textos livres entre aspas. '
                                    'Exemplo: troque o inquilino do 101 para "Ana Exemplo"; '
                                    'observação do 101: "texto da observação".')
            elif value in ",.;:/?!()-$+ºª":
                pieces.append(value)
            else:
                raise UserError("Não consegui proteger esse texto antes do envio. Coloque os textos livres entre aspas.")
        instance.payload = {"contexto": {"mes_H1": month, "ano_H1": year},
                            "pedido_do_usuario": "".join(pieces)}
        if "orientacao_de_correcao" in original:
            instance.payload["orientacao_de_correcao"] = (
                "Retorne todos os campos e copie exatamente cada marcador privado, sem inventar valores. "
                "Não omita marcadores presentes no pedido. Se precisar esclarecer, use pergunta.")
        return instance

    def restore(self, output: str) -> str:
        data = json.loads(output)
        used = set()

        def visit(value):
            if isinstance(value, dict):
                return {key: visit(item) for key, item in value.items()}
            if isinstance(value, list):
                return [visit(item) for item in value]
            if not isinstance(value, str):
                return value
            tokens = TOKEN_RE.findall(value)
            for token in tokens:
                if token not in self.values or (token in self.literals and value != token):
                    raise ValueError("Marcador privado inválido")
                used.add(token)
            restored = TOKEN_RE.sub(lambda m: self.values[m.group()], value)
            if "__PRIV_" in restored:
                raise ValueError("Marcador privado incompleto")
            return restored

        restored = visit(data)
        modifications = any(data.get(key) for key in ("trocar_inquilino", "atualizar_dado_apartamento", "virar_mes",
                                                     "registrar_pagamento", "limpar_pagamento"))
        if modifications and not data.get("pergunta") and set(self.values) - used:
            raise ValueError("O modelo omitiu um valor protegido")
        return json.dumps(restored, ensure_ascii=False)
