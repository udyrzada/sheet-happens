import pytest

from sheet_happens.core.domain import parse_date
from sheet_happens.core.errors import AmbiguousApartment, UserError
from sheet_happens.services.service import RentalService
from tests.helpers import action, confirm


def test_preview_never_writes_and_confirmation_enforced(service, gateway):
    plan = service.prepare([action("registrar_pagamento", apartamento="102", data="10")])
    assert gateway.writes == []
    with pytest.raises(UserError, match="Confirmar"):
        service.commit(plan["token"])
    confirm(service, plan)
    assert gateway.snapshot.value("H4") == "PAGO\n10/11/2026"
    with pytest.raises(UserError, match="venceu"):
        service.commit(plan["token"])


@pytest.mark.parametrize("ref", ["999", "inexistente"])
def test_missing(service, gateway, ref):
    with pytest.raises(UserError, match="Não encontrei"):
        service.prepare([action("registrar_pagamento", apartamento=ref, data="10")])
    assert gateway.writes == []


def test_ambiguity_never_assumes_counter(service):
    # A API define numberValue como double, mesmo para contadores inteiros.
    service.gateway.snapshot.cells["A6"] = 3.0
    with pytest.raises(AmbiguousApartment) as exc:
        service.prepare([action("limpar_pagamento", apartamento="apto 3")])
    assert "201" in exc.value.options
    assert "301" in exc.value.options
    plan = service.prepare([action("registrar_pagamento", apartamento="o terceiro", data="12")])
    confirm(service, plan)
    assert service.gateway.snapshot.value("H6") == "PAGO\n12/11/2026"


@pytest.mark.parametrize("day", ["31", "0", "29/02/2025", "31/04/2026", "40"])
def test_invalid_dates(service, gateway, day):
    with pytest.raises(UserError, match="não existe"):
        service.prepare([action("registrar_pagamento", apartamento="101", data=day)])
    assert gateway.writes == []


def test_leap_year():
    assert parse_date("29", 2, 2028).isoformat() == "2028-02-29"


def test_multiple_actions_validate_before_any_write(service, gateway):
    actions = [action("registrar_pagamento", apartamento="102", data="10"),
               action("trocar_inquilino", apartamento="203", nome="Ana\nExemplo", data_inicio="01/12/2026")]
    gateway.snapshot.wraps["D10"] = "CLIP"
    plan = service.prepare(actions)
    assert gateway.writes == []
    confirm(service, plan)
    assert len(gateway.writes) == 1
    assert gateway.snapshot.value("H4") == "PAGO\n10/11/2026"
    assert gateway.snapshot.value("D10") == "ANA EXEMPLO"
    assert gateway.snapshot.value("H10") == ""
    assert isinstance(gateway.snapshot.value("B10"), int)
    assert gateway.snapshot.wraps["D10"] == "WRAP"
    assert set(gateway.writes[0]["values"]) == {"H4", "H10", "D10", "B10"}


def test_bad_second_action_cancels_entire_request(service, gateway):
    with pytest.raises(UserError):
        service.prepare([action("registrar_pagamento", apartamento="102", data="10"),
                         action("registrar_pagamento", apartamento="999", data="10")])
    assert gateway.writes == []


@pytest.mark.parametrize("number,anchor", [("101", "D3"), ("201", "D7")])
def test_merged_observations_write_only_anchor(service, gateway, number, anchor):
    plan = service.prepare([action("atualizar_dado_apartamento", apartamento=number,
                                   campo="observacao", valor="Texto livre preservado")])
    confirm(service, plan)
    assert gateway.writes[0]["values"] == {anchor: "Texto livre preservado"}


def test_bella_has_no_observation_but_payment_is_supported(service, gateway):
    with pytest.raises(UserError, match="não tem linha"):
        service.prepare([action("atualizar_dado_apartamento", apartamento="BELLA",
                                 campo="observacao", valor="Não gravar")])
    confirm(service, service.prepare([action("registrar_pagamento", apartamento="bella", data="5")]))
    assert gateway.snapshot.value("H18") == "PAGO\n05/11/2026"


def test_december_to_january_lists_every_payment_and_requires_explicit_check(service, gateway):
    gateway.snapshot.title = "Dezembro 2026"
    gateway.snapshot.cells.update({"H1": "PAG. MÊS\nDEZEMBRO\nDE 2026", "H18": "PAGO\n01/12/2026"})
    plan = service.prepare([action("virar_mes", mes="janeiro", ano=2027)])
    assert "102: PAGO" in plan["resumo"] and "BELLA: PAGO" in plan["resumo"]
    with pytest.raises(UserError, match="Marque"):
        service.authorize_from_ui(plan["token"])
    confirm(service, plan)
    assert gateway.snapshot.title == "Janeiro 2027"
    assert gateway.snapshot.value("H1") == "PAG. MÊS\nJANEIRO\nDE 2027"
    assert all(gateway.snapshot.value(f"H{a.row}") == "" for a in gateway.snapshot.apartments())


def test_month_rename_collision_no_write(service, gateway):
    gateway.snapshot.other_titles = ["Dezembro 2026"]
    with pytest.raises(UserError, match="Já existe"):
        service.prepare([action("virar_mes", mes="dezembro", ano=2026)])
    assert gateway.writes == []


def test_dynamic_rows(service, gateway):
    # Uma linha inserida antes de todos os apartamentos não muda os endereços no código.
    s = gateway.snapshot
    shifted = {}
    for cell, value in s.cells.items():
        col, row = cell[0], int(cell[1:])
        shifted[f"{col}{row + 1 if row > 1 else row}"] = value
    s.cells = shifted
    s.wraps = {f"D{int(c[1:]) + 1}": v for c, v in s.wraps.items()}
    for merge in s.merges:
        merge["startRowIndex"] += 1
        merge["endRowIndex"] += 1
    confirm(service, service.prepare([action("registrar_pagamento", apartamento="102", data="10")]))
    assert gateway.writes[0]["values"] == {"H5": "PAGO\n10/11/2026"}


def test_undo_restores_values_title_and_wrap_and_survives_restart(service, gateway):
    gateway.snapshot.wraps["D4"] = "CLIP"
    original = gateway.read()
    confirm(service, service.prepare([action("trocar_inquilino", apartamento="102", nome="Bruno Exemplo")]))
    service = RentalService(gateway, service.history)
    undo = service.prepare_undo()
    assert "PESSOA FICTÍCIA 2" in undo["resumo"]
    assert "03/11/2026" in undo["resumo"]
    confirm(service, undo)
    assert gateway.read().fingerprint() == original.fingerprint()
    confirm(service, service.prepare([action("virar_mes", mes=12, ano=2026)]))
    confirm(service, service.prepare_undo())
    assert gateway.read().fingerprint() == original.fingerprint()


def test_concurrent_change_invalidates_preview(service, gateway):
    plan = service.prepare([action("registrar_pagamento", apartamento="102", data="10")])
    gateway.snapshot.cells["I2"] = "Alteração externa"
    with pytest.raises(UserError, match="mudou"):
        confirm(service, plan)
    assert gateway.writes == []


def test_undo_does_not_overwrite_external_edits(service, gateway):
    confirm(service, service.prepare([action("registrar_pagamento", apartamento="102", data="10")]))
    gateway.snapshot.cells["H4"] = "PAGO\n11/11/2026"
    with pytest.raises(UserError, match="Alguém alterou"):
        service.prepare_undo()


def test_partial_write_recovery(service, gateway, monkeypatch):
    original = gateway.read()
    original_write = gateway.write

    def broken(sheet_id, title, values, new_title, wraps):
        gateway.snapshot.cells.update(values)
        raise OSError("simulação de queda após values.update")

    monkeypatch.setattr(gateway, "write", broken)
    with pytest.raises(UserError, match="interrompida"):
        confirm(service, service.prepare([action("virar_mes", mes=12, ano=2026)]))
    with pytest.raises(UserError, match="interrompida"):
        service.prepare([action("registrar_pagamento", apartamento="102", data="10")])
    monkeypatch.setattr(gateway, "write", original_write)
    confirm(service, service.prepare_undo())
    assert gateway.read().fingerprint() == original.fingerprint()


def test_forbidden_field_and_formula_are_rejected(service, gateway):
    with pytest.raises(UserError):
        service.prepare([action("atualizar_dado_apartamento", apartamento="102", campo="C", valor="103")])
    gateway.snapshot.formulas.add("H4")
    with pytest.raises(UserError, match="fórmula"):
        service.prepare([action("limpar_pagamento", apartamento="102")])


def test_unrelated_text_is_untouched(service, gateway):
    gateway.snapshot.cells["E2"] = "Calção $ 750,00 / texto originnal"
    original = gateway.read()
    confirm(service, service.prepare([action("registrar_pagamento", apartamento="102", data="10")]))
    for cell, value in original.cells.items():
        if cell != "H4":
            assert gateway.snapshot.value(cell) == value
