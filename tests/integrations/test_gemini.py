import json
from dataclasses import replace

import pytest

from sheet_happens.config import Config
from sheet_happens.core.actions import Interpretation, ModelPlan
from sheet_happens.core.errors import UserError
from sheet_happens.integrations.gemini import model_schema
from tests.helpers import listing, model, response


def test_existing_tenants_not_sent_and_multiple_actions_validated(tmp_path, monkeypatch):
    llm, prompts = model(tmp_path), []

    def generate(prompt):
        prompts.append(prompt)
        return response(registrar_pagamento=[{"apartamento": "102", "data": "10"}],
                        trocar_inquilino=[{"apartamento": "203", "nome": "Ana Exemplo"}])

    monkeypatch.setattr(llm, "_gemini", generate)
    result = llm.interpret("o 102 pagou dia 10 e o 203 agora é da Ana Exemplo", listing())
    assert len(result.acoes) == 2
    assert "NÃO ENVIAR" not in prompts[0]
    assert '"ano_H1": 2026' in prompts[0]


@pytest.mark.parametrize("output", ["texto inválido", '{"acoes":[{"ferramenta":"imprimir","argumentos":{}}]}',
                                   '{"acoes":[],"token":"nao-permitido"}'])
def test_hallucinated_tools_and_invalid_json_never_execute(tmp_path, monkeypatch, output):
    llm = model(tmp_path)
    monkeypatch.setattr(llm, "_gemini", lambda prompt: output)
    with pytest.raises(UserError, match="segurança"):
        llm.interpret("faça algo", listing())


def test_gemini_requires_explicit_enabled_setting(tmp_path):
    llm = model(tmp_path)
    with pytest.raises(UserError, match="desativad"):
        llm.interpret("102 pagou", listing())


def test_no_arbitrary_cell_or_print_args_in_schema():
    schema = json.dumps([Interpretation.model_json_schema(), model_schema()])
    assert "caminho_pdf" not in schema and "confirmar_pedido" not in schema


def test_transport_requires_every_tool_group():
    schema = model_schema()
    assert set(schema["required"]) == set(schema["properties"])
    with pytest.raises(ValueError):
        ModelPlan.model_validate_json('{"consultar":false,"visualizar_pdf":false}')


def test_incomplete_response_retried_once_then_recovered(tmp_path, monkeypatch):
    llm, prompts = model(tmp_path), []

    def generate(prompt):
        prompts.append(json.loads(prompt))
        if len(prompts) == 1:
            return '{"consultar":false,"visualizar_pdf":false}'
        return response(registrar_pagamento=[{"apartamento": "102", "data": "10"}])

    monkeypatch.setattr(llm, "_gemini", generate)
    result = llm.interpret("O 102 pagou dia 10", listing())
    assert len(prompts) == 2 and "orientacao_de_correcao" in prompts[1]
    assert result.acoes[0].argumentos.data == "10"


@pytest.mark.parametrize("output", [response(), response(registrar_pagamento=[{"apartamento": "203", "data": "agora"}])])
def test_empty_or_invalid_plan_does_not_become_success(tmp_path, monkeypatch, output):
    llm, calls = model(tmp_path), []

    def generate(prompt):
        calls.append(prompt)
        return output

    monkeypatch.setattr(llm, "_gemini", generate)
    with pytest.raises(UserError, match="segurança"):
        llm.interpret("Um pedido de alteração", listing())
    assert len(calls) == 2


def test_complex_request_preserves_every_field_and_month_first(tmp_path, monkeypatch):
    llm = model(tmp_path)
    payload = response(
        trocar_inquilino=[{"apartamento": "101", "nome": "Ana Exemplo"}],
        atualizar_dado_apartamento=[
            {"apartamento": "101", "campo": "valor_aluguel", "valor": "R$ 1500,00 / Caução R$ 750,00"},
            {"apartamento": "101", "campo": "vencimento", "valor": "DIA 15"},
            {"apartamento": "101", "campo": "lavanderia", "valor": "SIM 2X"}],
        virar_mes={"mes": 12, "ano": 2026},
        limpar_pagamento=[{"apartamento": "101"}, {"apartamento": "102"}],
    )
    monkeypatch.setattr(llm, "_gemini", lambda prompt: payload)
    result = llm.interpret("Troque o inquilino do 101 para Ana Exemplo; mude os dados, vire o mês e limpe os pagamentos", listing())
    assert len(result.acoes) == 5
    assert result.acoes[0].ferramenta == "virar_mes"
    assert result.acoes[1].argumentos.nome == "Ana Exemplo"
    rent = next(a for a in result.acoes if a.ferramenta == "atualizar_dado_apartamento"
                and a.argumentos.campo == "valor_aluguel")
    assert "1500" in rent.argumentos.valor and "750" in rent.argumentos.valor
    assert not any(a.ferramenta == "limpar_pagamento" for a in result.acoes)


def test_question_prevents_partial_modifications(tmp_path, monkeypatch):
    llm = model(tmp_path)
    monkeypatch.setattr(llm, "_gemini", lambda prompt: response(
        trocar_inquilino=[{"apartamento": "101", "nome": "Ana Exemplo"}], pergunta="Qual é o novo valor?"))
    result = llm.interpret("Troque o inquilino e o aluguel", listing())
    assert result.pergunta and not result.acoes


def test_conflicting_payment_requires_clarification(tmp_path, monkeypatch):
    llm = model(tmp_path)
    monkeypatch.setattr(llm, "_gemini", lambda prompt: response(
        registrar_pagamento=[{"apartamento": "101", "data": "10"}], limpar_pagamento=[{"apartamento": "101"}]))
    with pytest.raises(UserError, match="registrar ou apagar"):
        llm.interpret("Registre e apague o pagamento do 101", listing())


@pytest.mark.parametrize("payload,text", [
    (response(registrar_pagamento=[{"apartamento": "BELLA", "data": "10"}]), "O terceiro pagou dia 10"),
    (response(trocar_inquilino=[{"apartamento": "101", "nome": "Bruno Exemplo"}]),
     "Troque o inquilino do 101 para Ana Exemplo"),
])
def test_model_cannot_choose_unmentioned_tenant_or_apartment(tmp_path, monkeypatch, payload, text):
    llm = model(tmp_path)
    monkeypatch.setattr(llm, "_gemini", lambda prompt: payload)
    with pytest.raises(UserError, match="segurança"):
        llm.interpret(text, listing())


def test_gemini_uses_required_schema_and_fictitious_examples(tmp_path, monkeypatch):
    llm, sent = model(tmp_path), []
    key = tmp_path / "gemini-chave.txt"
    key.write_text("CHAVE_FICTICIA", encoding="utf-8")
    llm.config = replace(llm.config, gemini_enabled=True, gemini_model="modelo-ficticio", gemini_api_key_file=key)

    class Reply:
        status_code, ok = 200, True

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": response(consultar=True)}]}}]}

        def raise_for_status(self):
            pass

    def post(url, **kwargs):
        assert url == "https://generativelanguage.googleapis.com/v1beta/models/modelo-ficticio:generateContent"
        assert kwargs["headers"] == {"x-goog-api-key": "CHAVE_FICTICIA"}
        sent.append(kwargs["json"])
        return Reply()

    monkeypatch.setattr(llm.session, "post", post)
    result = llm.interpret("Quem pagou?", listing())
    assert result.consultar
    payload = sent[0]
    schema = payload["generationConfig"]["responseJsonSchema"]
    assert set(schema["required"]) == set(schema["properties"])
    assert "ESQUEMA OBRIGATÓRIO" in payload["systemInstruction"]["parts"][0]["text"]
    assert any(m["role"] == "model" for m in payload["contents"])
    assert "NÃO ENVIAR" not in json.dumps(payload, ensure_ascii=False)


def test_config_resolves_credentials_relative_to_private_config(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"spreadsheet_id":"id", "service_account_file":"conta-servico.json"}', encoding="utf-8")
    config = Config.load(path)
    assert config.service_account_file == tmp_path / "conta-servico.json"
    assert config.gemini_enabled is False


@pytest.mark.parametrize("provider,valid", [("gemini", True), ("outro", False)])
def test_existing_config_marker_only_accepts_gemini(tmp_path, provider, valid):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"spreadsheet_id": "id", "service_account_file": "conta-servico.json",
                                "provider": provider}), encoding="utf-8")
    if valid:
        assert Config.load(path).service_account_file == tmp_path / "conta-servico.json"
    else:
        with pytest.raises(UserError, match="configuração"):
            Config.load(path)
