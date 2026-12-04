from __future__ import annotations

import json
import logging
import re
import time

import requests
from pydantic import ValidationError

from sheet_happens.config import Config
from sheet_happens.core.actions import Interpretation, ModelPlan
from sheet_happens.core.domain import plain
from sheet_happens.core.errors import UserError
from sheet_happens.integrations.privacy import PrivateRequest

SYSTEM_PROMPT = """Você planeja alterações de aluguéis em português. Retorne somente JSON conforme o esquema.
Cada lista agrupa chamadas da ferramenta com aquele nome. Inclua TODAS as mudanças solicitadas.
Listas de ferramentas NÃO solicitadas ficam []. Não preencha listas só por existirem no esquema.
Novo inquilino exige trocar_inquilino, com o nome completo. data_inicio só se explicitamente pedida.
Aluguel e caução pertencem JUNTOS a valor_aluguel: R$ 1500,00 / Caução R$ 750,00. Preserve ambos.
Vencimento: DIA 15. Lavanderia: preserve o texto e a frequência, como SIM 2X. Avisos e observações
mantêm o texto solicitado; não corrija outros textos da planilha.
registrar_pagamento SOMENTE para um imóvel que o usuário diz que pagou ou manda registrar pagamento.
Não registre pagamentos só porque o pedido menciona mês, vencimento, troca de inquilino ou limpeza.
Nunca invente datas. Se só disser dia 10, data="10"; o servidor usa a competência de H1.
Mudar o mês e apagar pagamentos usa apenas virar_mes, que já limpa TODOS. Não gere limpezas redundantes.
Mês sem ano usa ano_H1. Próximo mês usa mes_H1/ano_H1; dezembro para janeiro avança o ano.
Se um mês anterior tornar o ano ambíguo, pergunte o ano. Na confirmação o usuário verá o mês/ano escolhido.
apartamento é string e mantém a referência literal: "102", "3", "terceiro" ou "BELLA"; não resolva ambiguidades.
Se o usuário fizer consulta, consultar=true e pergunta=null. Não copie a consulta para pergunta.
Para ver PDF/imprimir, visualizar_pdf=true; a impressão sempre exige clique do usuário.
pergunta só é preenchida se faltar informação indispensável; nesse caso não proponha alterações parciais.
Não invente informações, ferramentas, endereços de célula, caminhos ou autorizações.
"""

TEST_SYSTEM_PROMPT = """Interprete o pedido de controle de aluguéis em linguagem natural e proponha todas as
alterações usando as ferramentas do esquema JSON. Use o contexto para identificar imóveis e competência.
Aluguel e caução compartilham valor_aluguel; vencimento, lavanderia, aviso e observacao são campos próprios.
virar_mes muda a competência e limpa os pagamentos. Dias de pagamento sem mês usam a competência de trabalho.
Escolha a interpretação mais coerente do pedido. Pergunte apenas quando faltar informação essencial.
Para consultas use consultar; para PDF ou impressão use visualizar_pdf. Retorne somente o JSON do esquema.
"""


def model_schema() -> dict:
    return ModelPlan.model_json_schema()


def gemini_schema() -> dict:
    """Mantém a forma do contrato remoto; limites e datas são validados localmente.

    Limites combinados nas listas e regex de datas excedem o autômato aceito pelo Gemini.
    """
    omitted = {"title", "description", "default", "minimum", "maximum", "pattern", "maxItems", "minItems"}

    def simplify(value):
        if isinstance(value, dict):
            return {key: simplify(item) for key, item in value.items() if key not in omitted}
        if isinstance(value, list):
            return [simplify(item) for item in value]
        return value

    return simplify(model_schema())


def _empty_plan() -> dict:
    return {"trocar_inquilino": [], "atualizar_dado_apartamento": [], "virar_mes": None,
            "registrar_pagamento": [], "limpar_pagamento": [], "pergunta": None,
            "consultar": False, "visualizar_pdf": False}


def model_messages(prompt: str) -> list[dict]:
    """Exemplos fictícios completos, incluindo ferramentas que devem permanecer vazias."""
    example = _empty_plan()
    example.update({
        "trocar_inquilino": [{"apartamento": "202", "nome": "Bruno Exemplo", "data_inicio": None}],
        "atualizar_dado_apartamento": [
            {"apartamento": "202", "campo": "valor_aluguel", "valor": "R$ 1800,00 / Caução R$ 900,00"},
            {"apartamento": "202", "campo": "vencimento", "valor": "DIA 20"},
            {"apartamento": "202", "campo": "lavanderia", "valor": "SIM 2X"}],
        "virar_mes": {"mes": 6, "ano": 2025},
    })
    multiple = _empty_plan()
    multiple.update({"trocar_inquilino": [{"apartamento": "203", "nome": "Ana Exemplo", "data_inicio": None}],
                     "registrar_pagamento": [{"apartamento": "102", "data": "10"}]})
    query = _empty_plan()
    query["consultar"] = True
    ordinal = _empty_plan()
    ordinal["registrar_pagamento"] = [{"apartamento": "terceiro", "data": "12"}]
    examples = [
        ("Troque o inquilino do 202 para Bruno Exemplo, aluguel 1800 e caução 900, vencimento dia 20, "
         "lavanderia sim 2x. Mude para junho e limpe pagamentos.", example),
        ("O 102 pagou dia 10 e o 203 agora é da Ana Exemplo.", multiple),
        ("Quem ainda não pagou este mês?", query),
        ("O terceiro pagou dia 12.", ordinal),
    ]
    messages = [{"role": "system", "content": SYSTEM_PROMPT + "\nESQUEMA OBRIGATÓRIO:\n" +
                 json.dumps(model_schema(), ensure_ascii=False, separators=(",", ":"))}]
    for text, answer in examples:
        user = {"contexto": {"mes_H1": 5, "ano_H1": 2025}, "pedido_do_usuario": text}
        messages.extend([{"role": "user", "content": json.dumps(user, ensure_ascii=False)},
                         {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}])
    return [*messages, {"role": "user", "content": prompt}]


class LanguageModel:
    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()

    def interpret(self, text: str, listing: dict) -> Interpretation:
        if not text.strip() or len(text) > 4000:
            raise UserError("Escreva um pedido com até 4.000 caracteres.")
        free_test = self.config.gemini_test_mode
        # Não envia os nomes já existentes nem o conteúdo da planilha ao modelo.
        context = {"mes_H1": listing["mes"], "ano_H1": listing["ano"],
                   "imoveis": [{"apartamento": a["apartamento"], "contador": a["contador"]}
                               for a in listing["apartamentos"]]}
        request = {"contexto": context, "pedido_do_usuario": text}
        try:
            for attempt in range(2):
                prompt = json.dumps(request, ensure_ascii=False)
                try:
                    output = self._gemini(prompt)
                    result = ModelPlan.model_validate_json(output).interpretation()
                    if not result.acoes and not result.pergunta and not result.consultar and not result.visualizar_pdf:
                        raise ValueError("Plano vazio")
                    if not free_test:
                        request_text = plain(" ".join(text.split()))
                        for action in result.acoes:
                            args = action.argumentos
                            if hasattr(args, "apartamento"):
                                reference = re.sub(r"^(?:o |a )", "", plain(args.apartamento))
                                reference = re.sub(r"^(?:apartamento|apto\.?|apt\.?)\s*", "", reference)
                                if not reference or not re.search(r"(?<!\w)" + re.escape(reference) + r"(?!\w)", request_text):
                                    raise ValueError("Referência de imóvel não citada no pedido")
                            if action.ferramenta == "trocar_inquilino":
                                if plain(" ".join(args.nome.split())) not in request_text:
                                    raise ValueError("Nome não citado no pedido")
                    return result
                except (ValidationError, ValueError, KeyError, IndexError) as exc:
                    # Apenas o tipo da falha: nunca registre resposta, pedido ou valores pessoais.
                    logging.getLogger("sheet_happens").warning(
                        "Resposta do interpretador rejeitada: tentativa=%s tipo=%s", attempt + 1, type(exc).__name__)
                    if attempt:
                        raise UserError("Não consegui interpretar o pedido com segurança. "
                                        "Confira os detalhes e tente novamente.") from exc
                    request["orientacao_de_correcao"] = (
                        "A resposta anterior estava vazia ou inválida. Retorne o JSON completo do esquema, "
                        "com as alterações interpretadas. Use dias numéricos ou datas completas para pagamentos."
                    ) if free_test else (
                        "A resposta anterior estava vazia ou inválida. Retorne todos os campos do esquema; "
                        "inclua cada alteração solicitada. Datas só podem ser dias numéricos ou datas completas. "
                        "Não invente pagamentos, nomes ou imóveis. Copie a referência literal do pedido: "
                        "'o terceiro' vira apartamento='terceiro'; não substitua por BELLA nem por outro imóvel. "
                        "Use pergunta apenas se faltar uma informação indispensável.")
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise UserError("O interpretador demorou ou não respondeu. Aguarde um pouco e tente novamente.") from exc
        except (ValidationError, ValueError, KeyError, IndexError) as exc:
            raise UserError("Não consegui interpretar o pedido com segurança. Escreva de outra forma, com os detalhes.") from exc
        except requests.RequestException as exc:
            raise UserError("Não consegui conversar com o interpretador. Confira a internet ou peça ajuda.") from exc

    def _gemini(self, prompt: str) -> str:
        if not self.config.gemini_enabled:
            raise UserError("A integração com o Gemini está desativada. Peça para concluir a configuração.")
        path = self.config.gemini_api_key_file
        if not path or not path.is_file() or not self.config.gemini_model:
            raise UserError("Falta a chave ou o modelo gratuito do Gemini na configuração.")
        if not all(c.isalnum() or c in "-._" for c in self.config.gemini_model):
            raise UserError("O nome do modelo Gemini é inválido.")
        key = path.read_text(encoding="utf-8-sig").strip()
        remote_schema = gemini_schema()
        protected = None
        if self.config.gemini_test_mode:
            messages = [{"role": "system", "content": TEST_SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        else:
            protected = PrivateRequest.prepare(prompt)
            messages = model_messages(json.dumps(protected.payload, ensure_ascii=False))
            messages[0]["content"] = (SYSTEM_PROMPT + "\nESQUEMA OBRIGATÓRIO:\n" +
                                      json.dumps(remote_schema, ensure_ascii=False, separators=(",", ":")))
            messages[0]["content"] += (
                "\nPRIVACIDADE: valores do usuário são marcadores __PRIV_...__. Copie cada marcador EXATAMENTE "
                "como recebido, inclusive nomes, números de imóvel, dias, datas e quantias. Nunca adivinhe seu conteúdo. "
                "Um nome ou texto protegido deve ser devolvido sozinho no campo correspondente, sem prefixos. "
                "Quantias podem ser combinadas em valor_aluguel, como R$ MARCADOR_1 / Caução R$ MARCADOR_2. "
                "Datas em registrar_pagamento.data podem ser marcadores, mesmo que não sejam dígitos. "
                "Não omita valores protegidos e não copie valores dos exemplos. Use o mês/ano do contexto atual.")
        payload = {
                "systemInstruction": {"parts": [{"text": messages[0]["content"]}]},
                "contents": [{"role": "model" if m["role"] == "assistant" else "user",
                              "parts": [{"text": m["content"]}]} for m in messages[1:]],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                                     "responseJsonSchema": remote_schema, "maxOutputTokens": 4096},
        }
        for attempt in range(3):
            response = self.session.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.config.gemini_model}:generateContent",
                headers={"x-goog-api-key": key}, json=payload, timeout=(10, self.config.request_timeout))
            if response.status_code not in (500, 502, 503, 504):
                break
            if attempt < 2:
                time.sleep(attempt + 1)
        if response.status_code in (500, 502, 503, 504):
            raise UserError("O Gemini está temporariamente indisponível. Aguarde um pouco e tente novamente.")
        if response.status_code == 429:
            raise UserError("O limite gratuito do Gemini foi atingido. Aguarde a renovação da cota; "
                            "não é necessário contratar um plano pago.")
        if response.status_code in (400, 401, 403, 404):
            raise UserError("O Gemini recusou o pedido. Confira a chave, a disponibilidade gratuita e o nome do modelo.")
        response.raise_for_status()
        output = "".join(p.get("text", "") for p in response.json()["candidates"][0]["content"]["parts"])
        return output if protected is None else protected.restore(output)
