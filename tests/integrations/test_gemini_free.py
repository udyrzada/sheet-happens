import json
from dataclasses import replace

import pytest

from sheet_happens.config import Config
from sheet_happens.core.errors import UserError
from sheet_happens.integrations.privacy import PrivateRequest
from tests.helpers import listing, model, response


@pytest.fixture
def free_model(tmp_path):
    key = tmp_path / "gemini-chave.txt"
    key.write_text("CHAVE_FICTICIA", encoding="utf-8")
    llm = model(tmp_path)
    llm.config = replace(llm.config, gemini_enabled=True,
                         gemini_test_mode=True, gemini_model="modelo-ficticio", gemini_api_key_file=key)
    return llm


@pytest.mark.parametrize("name", ['"Bruno Exemplo"', "Bruno Exemplo"])
def test_original_request_reaches_gemini_without_filter_or_examples(free_model, monkeypatch, name):
    text = (f"Mude o inquilino do apartamento 201 para {name} e mude o valor do aluguel dele "
            "para 2000 e o vencimento para o dia 1. Mude o mês da cobrança para janeiro de 2027")
    sent = []

    def forbidden(*args, **kwargs):
        raise AssertionError("O modo livre não deve chamar o filtro local")

    monkeypatch.setattr(PrivateRequest, "prepare", forbidden)

    class Reply:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            output = response(
                trocar_inquilino=[{"apartamento": "201", "nome": "Bruno Exemplo"}],
                atualizar_dado_apartamento=[
                    {"apartamento": "201", "campo": "valor_aluguel", "valor": "2000"},
                    {"apartamento": "201", "campo": "vencimento", "valor": "DIA 1"}],
                virar_mes={"mes": 1, "ano": 2027})
            return {"candidates": [{"content": {"parts": [{"text": output}]}}]}

    def post(url, **kwargs):
        sent.append(kwargs["json"])
        assert kwargs["headers"] == {"x-goog-api-key": "CHAVE_FICTICIA"}
        return Reply()

    monkeypatch.setattr(free_model.session, "post", post)
    result = free_model.interpret(text, listing())
    assert len(result.acoes) == 4 and result.acoes[0].ferramenta == "virar_mes"
    assert len(sent) == 1
    payload = sent[0]
    assert len(payload["contents"]) == 1 and payload["contents"][0]["role"] == "user"
    request = json.loads(payload["contents"][0]["parts"][0]["text"])
    assert request["pedido_do_usuario"] == text
    assert request["contexto"] == {"mes_H1": 12, "ano_H1": 2026,
                                  "imoveis": [{"apartamento": "102", "contador": "2"}]}
    outgoing = json.dumps(payload, ensure_ascii=False)
    assert "__PRIV_" not in outgoing and "NÃO ENVIAR" not in outgoing and "CHAVE_FICTICIA" not in outgoing
    assert "ESQUEMA OBRIGATÓRIO" not in outgoing  # O contrato está apenas em responseJsonSchema.
    assert "responseJsonSchema" in payload["generationConfig"]


def test_free_mode_accepts_semantic_reference_and_unquoted_observation(free_model, monkeypatch):
    # A resolução da referência pode ser feita pelo modelo, sem exigir cópia literal.
    output = response(atualizar_dado_apartamento=[
        {"apartamento": "102", "campo": "observacao", "valor": "Combinar visita na semana que vem"}])
    monkeypatch.setattr(free_model, "_gemini", lambda prompt: output)
    result = free_model.interpret("Anote no segundo: combinar visita na semana que vem", listing())
    assert result.acoes[0].argumentos.apartamento == "102"


def test_free_mode_retry_does_not_reinstate_literal_reference_rules(free_model, monkeypatch):
    sent = []

    def generate(prompt):
        sent.append(json.loads(prompt))
        return "{}" if len(sent) == 1 else response(registrar_pagamento=[{"apartamento": "102", "data": "10"}])

    monkeypatch.setattr(free_model, "_gemini", generate)
    result = free_model.interpret("O segundo pagou dia dez", listing())
    assert result.acoes[0].argumentos.apartamento == "102"
    assert len(sent) == 2
    assert "literal" not in sent[1]["orientacao_de_correcao"]


def test_free_mode_still_validates_action_schema(free_model, monkeypatch):
    monkeypatch.setattr(free_model, "_gemini", lambda prompt: '{"ferramenta":"confirmar_pedido","token":"invalido"}')
    with pytest.raises(UserError, match="interpretar"):
        free_model.interpret("Faça a alteração", listing())


@pytest.mark.parametrize("flag", [True, False, "false"])
def test_free_mode_config_requires_a_boolean_and_preserves_default(tmp_path, flag):
    path = tmp_path / "config.json"
    raw = {"spreadsheet_id": "id", "service_account_file": "conta-servico.json"}
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert not Config.load(path).gemini_test_mode
    raw["gemini_test_mode"] = flag
    path.write_text(json.dumps(raw), encoding="utf-8")
    if isinstance(flag, bool):
        assert Config.load(path).gemini_test_mode is flag
    else:
        with pytest.raises(UserError, match="configuração"):
            Config.load(path)
