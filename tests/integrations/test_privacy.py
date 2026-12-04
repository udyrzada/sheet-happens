import json
import re
from dataclasses import replace

import pytest

from sheet_happens.core.errors import UserError
from sheet_happens.integrations.gemini import LanguageModel, gemini_schema, model_schema
from sheet_happens.integrations.privacy import TOKEN_PATTERN, PrivateRequest
from tests.helpers import listing, model, response


def prepare(text):
    return PrivateRequest.prepare(json.dumps({
        "contexto": {"mes_H1": 11, "ano_H1": 2026, "imoveis": [
            {"apartamento": "101", "inquilino": "NOME QUE NAO PODE SAIR"}]},
        "pedido_do_usuario": text,
    }, ensure_ascii=False))


def test_name_amounts_dates_and_apartment_stay_local():
    private = prepare('Troque o inquilino do apartamento 101 para Helena PessoaPrivada, '
                      'com aluguel 88137 e caução 99123, início 19/12/2026')
    outgoing = json.dumps(private.payload, ensure_ascii=False)
    for value in ("Helena", "PessoaPrivada", "88137", "99123", "19/12/2026", "101", "NOME QUE NAO PODE SAIR"):
        assert value not in outgoing
    assert private.payload["contexto"] == {"mes_H1": 11, "ano_H1": 2026}


def test_quoted_observation_with_identifiers_is_one_literal():
    value = 'Pessoa Fictícia, telefone (11) 99999-8888; CPF fictício 000.000.000-00, teste@example.invalid'
    private = prepare(f'Observação do 101: "{value}"')
    outgoing = json.dumps(private.payload, ensure_ascii=False)
    assert "Pessoa" not in outgoing and "telefone" not in outgoing and "example.invalid" not in outgoing
    token = next(t for t, v in private.values.items() if v == value)
    apartment = next(t for t, v in private.values.items() if v == "101")
    output = response(atualizar_dado_apartamento=[{"apartamento": apartment, "campo": "observacao", "valor": token}])
    restored = json.loads(private.restore(output))
    assert restored["atualizar_dado_apartamento"][0]["valor"] == value


@pytest.mark.parametrize("text", ["Troque o inquilino do 101 para Maio", "O 101 agora é Maio",
                                 "O 101 agora e Maio", "O 101 é Maio"])
def test_name_that_is_also_a_month_is_protected(text):
    private = prepare(text)
    assert "maio" not in private.payload["pedido_do_usuario"].lower()
    assert "Maio" in private.values.values()


def test_unquoted_unknown_text_is_blocked_without_exposing_it():
    with pytest.raises(UserError) as error:
        prepare("Observação do 101: Helena PessoaPrivada mora na Rua Fictícia")
    assert "aspas" in str(error.value)
    assert "PessoaPrivada" not in str(error.value)


@pytest.mark.parametrize("text", ["Observação do 101: Maio", "Atualize o nome do 101: Maio Junho"])
def test_free_text_homonyms_also_require_protection(text):
    with pytest.raises(UserError, match="aspas"):
        prepare(text)


def test_same_value_reuses_binding_and_missing_values_are_rejected():
    private = prepare('O 101 pagou dia 10 e a lavanderia do 101 é sim 2x')
    assert list(private.values.values()).count("101") == 1
    apartment = next(t for t, v in private.values.items() if v == "101")
    date = next(t for t, v in private.values.items() if v == "10")
    with pytest.raises(ValueError, match="omitiu"):
        private.restore(response(registrar_pagamento=[{"apartamento": apartment, "data": date}]))


def test_marker_from_another_request_is_rejected():
    one, two = prepare("O 101 pagou dia 10"), prepare("O 101 pagou dia 10")
    assert one.nonce != two.nonce
    with pytest.raises(ValueError, match="inválido"):
        one.restore(response(registrar_pagamento=[{"apartamento": next(iter(two.values)), "data": "10"}]))


def test_literal_restoration_cannot_inject_json_fields():
    private = PrivateRequest()
    literal = '\"}], "ferramenta": "imprimir", "nome": "Texto Fictício'
    token = private.bind(literal, literal=True)
    restored = json.loads(private.restore(json.dumps({"pergunta": token})))
    assert restored == {"pergunta": literal}
    assert "ferramenta" not in restored


def test_literal_cannot_be_appended_to_model_text():
    private = prepare('Troque o inquilino do 101 para "Helena PessoaPrivada"')
    name = next(t for t in private.literals)
    apartment = next(t for t, v in private.values.items() if v == "101")
    with pytest.raises(ValueError, match="inválido"):
        private.restore(response(trocar_inquilino=[{"apartamento": apartment, "nome": "Pessoa " + name}]))


def test_global_month_year_are_kept_but_payment_date_is_protected():
    private = prepare("Vire para janeiro de 2027 e registre o pagamento do 101 em 10/01/2027")
    text = private.payload["pedido_do_usuario"]
    assert "janeiro de 2027" in text
    assert "10/01/2027" not in text


def test_quoted_unicode_and_escaped_quotes_are_preserved():
    private = prepare('Observação do 101: "Texto fictício com \\\"aspas\\\" e 王\nsegunda linha"')
    assert any('"aspas"' in v and "王" in v and "\n" in v for v in private.values.values())
    assert "王" not in json.dumps(private.payload, ensure_ascii=False)


def test_gemini_request_uses_protected_values_and_restores_response(tmp_path, monkeypatch):
    key = tmp_path / "gemini-chave.txt"
    key.write_text("CHAVE_FICTICIA", encoding="utf-8")
    llm = model(tmp_path)
    llm.config = replace(llm.config, gemini_enabled=True,
                         gemini_model="modelo-ficticio", gemini_api_key_file=key)
    sent = []

    class Reply:
        status_code, ok = 200, True

        def __init__(self, output):
            self.output = output

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": self.output}]}}]}

        def raise_for_status(self):
            pass

    def post(url, **kwargs):
        payload = kwargs["json"]
        sent.append(payload)
        user = json.loads(payload["contents"][-1]["parts"][0]["text"])
        tokens = re.findall(TOKEN_PATTERN, user["pedido_do_usuario"])
        return Reply(response(trocar_inquilino=[{"apartamento": tokens[0], "nome": tokens[1]}]))

    monkeypatch.setattr(llm.session, "post", post)
    result = llm.interpret('Troque o inquilino do 101 para "Helena PessoaPrivada"', listing())
    assert result.acoes[0].argumentos.nome == "Helena PessoaPrivada"
    assert result.acoes[0].argumentos.apartamento == "101"
    assert "Helena" not in json.dumps(sent, ensure_ascii=False)
    assert "NÃO ENVIAR" not in json.dumps(sent, ensure_ascii=False)


def test_gemini_blocks_unprotected_text_before_http(tmp_path, monkeypatch):
    key = tmp_path / "gemini-chave.txt"
    key.write_text("CHAVE_FICTICIA", encoding="utf-8")
    llm = LanguageModel(replace(model(tmp_path).config, gemini_enabled=True,
                                gemini_model="modelo-ficticio", gemini_api_key_file=key,
                                allow_gemini_personal_data=True))
    monkeypatch.setattr(llm.session, "post", lambda *a, **k: pytest.fail("Não deveria enviar pedido"))
    with pytest.raises(UserError, match="aspas"):
        llm.interpret("Observação do 101: PessoaPrivada na Rua Fictícia", listing())


def test_remote_schema_is_small_and_local_constraints_remain():
    remote = gemini_schema()
    assert "pattern" not in json.dumps(remote) and "maxItems" not in json.dumps(remote)
    assert "pattern" in json.dumps(model_schema())
    assert set(remote["required"]) == set(remote["properties"])


@pytest.mark.parametrize("statuses,expected_error", [
    ([503, 503, 200], None), ([503, 503, 503], "temporariamente"), ([429], "limite gratuito"),
])
def test_gemini_recovers_from_temporary_failure_but_does_not_retry_quota(tmp_path, monkeypatch, statuses, expected_error):
    key = tmp_path / "gemini-chave.txt"
    key.write_text("CHAVE_FICTICIA", encoding="utf-8")
    llm = LanguageModel(replace(model(tmp_path).config, gemini_enabled=True,
                                gemini_model="modelo-ficticio", gemini_api_key_file=key))
    calls, pauses = [], []

    class Reply:
        def __init__(self, code):
            self.status_code = code

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": response(consultar=True)}]}}]}

        def raise_for_status(self):
            assert self.status_code == 200

    def post(*args, **kwargs):
        calls.append(kwargs["json"])
        return Reply(statuses[len(calls) - 1])

    monkeypatch.setattr(llm.session, "post", post)
    monkeypatch.setattr("sheet_happens.integrations.gemini.time.sleep", pauses.append)
    if expected_error:
        with pytest.raises(UserError, match=expected_error):
            llm.interpret("Quem pagou?", listing())
    else:
        assert llm.interpret("Quem pagou?", listing()).consultar
    assert len(calls) == len(statuses)
    assert pauses == ([1, 2] if len(statuses) == 3 else [])
