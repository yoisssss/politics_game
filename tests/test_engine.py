"""Тесты игрового движка (без графического интерфейса)."""

from __future__ import annotations

import json

import pytest

from app.countries import COUNTRIES, TOTAL_MONTHS
from app.decrees import COMMON_DECREES, COUNTRY_DECREES, DECREES, DECREES_BY_ID, get_country_decrees
from app.documents import DOCUMENT_TEMPLATES
from app.engine import GameError, GameState, SAVE_VERSION, peek_save
from app.warfare import (
    ARMY_BASE, PEACE_BAD_LINE, PEACE_GOOD_LINE, RECRUIT_MONTHS,
    WAR_DECLARE_PC, WAR_GROWTH_DRAG, WAR_SPEND_PCT,
)


def play_advisor(country_id: str, seed: int = 42) -> GameState:
    state = GameState(country_id, seed=seed)
    while not state.game_over:
        for doc in list(state.inbox):
            state.choose_document(doc["uid"], state.doc_advice(doc)["index"])
        while True:
            best = state.best_decree()
            if not best:
                break
            state.issue_decree(best["id"])
        state.end_month()
    return state


@pytest.mark.parametrize("country", COUNTRIES, ids=[c["id"] for c in COUNTRIES])
def test_new_game_initializes(country):
    state = GameState(country["id"], seed=1)
    assert state.turn == 1
    assert len(state.inbox) == 3
    assert len({d["uid"] for d in state.inbox}) == 3
    assert state.debt_ratio == pytest.approx(country["debt"])
    assert 0 <= state.approval <= 100 and 0 <= state.stability <= 100
    assert all(0 <= v <= 100 for v in state.indices.values())
    assert state.advisor_brief("docs")
    assert state.advisor_brief("economy")
    assert state.advisor_brief("decrees")
    assert state.advisor_brief("mood")
    assert state.advisor_brief("auto")
    for doc in state.inbox:
        adv = state.doc_advice(doc)
        assert 0 <= adv["index"] < len(doc["options"])
        assert doc["advice"] == adv


def test_all_templates_and_decrees_are_valid():
    ids = [t["id"] for t in DOCUMENT_TEMPLATES]
    assert len(ids) == len(set(ids))
    assert len(DECREES) == len({d["id"] for d in DECREES})
    for country in COUNTRIES:
        state = GameState(country["id"], seed=7)
        for tpl in DOCUMENT_TEMPLATES:
            if tpl.get("cond") is None or tpl["cond"](state):
                doc = state._instantiate_doc(tpl)
                assert doc["options"]
                for opt in doc["options"]:
                    assert opt["effects"]
                    state._score_effects(opt["effects"], opt.get("modifier"))
    for decree in DECREES:
        assert decree["effects"]
        assert decree["category"]
        assert decree["cost"] > 0


def test_choose_document_applies_effects_and_removes_from_inbox():
    state = GameState("russia", seed=3)
    doc = state.inbox[0]
    old_approval = state.approval
    old_pc = state.pc
    option_index = 0
    option = doc["options"][option_index]
    entry = state.choose_document(doc["uid"], option_index)
    assert all(d["uid"] != doc["uid"] for d in state.inbox)
    assert entry["title"] == doc["title"]
    assert entry["choice"] == option["label"]
    # применяем ожидаемый эффект к независимой копии
    expected = GameState("russia", seed=3)
    expected.apply_effects(option["effects"])
    assert state.approval == pytest.approx(expected.approval)
    assert state.pc == pytest.approx(expected.pc)
    if option.get("modifier"):
        assert any(m["label"] == option["modifier"]["label"] for m in state.modifiers)
    with pytest.raises(GameError):
        state.choose_document(doc["uid"], 0)


def test_treasury_shortage_turns_into_debt():
    state = GameState("argentina", seed=5)
    old_debt = state.debt_stock
    state.apply_effects({"treasury_pct": -50.0})  # больше, чем казна и ВВП
    assert state.treasury == 0.0
    assert state.debt_stock > old_debt + state.gdp * 0.4


def test_issue_decree_costs_pc_and_cannot_repeat():
    state = GameState("usa", seed=11)
    state.pc = 50.0
    decree = DECREES_BY_ID["deregulation"]
    before = state.pc
    state.issue_decree(decree["id"])
    assert state.pc == pytest.approx(before - decree["cost"])
    assert decree["id"] in state.decrees_done
    with pytest.raises(GameError):
        state.issue_decree(decree["id"])
    # без ПК указ не издать
    state.pc = 0.0
    with pytest.raises(GameError):
        state.issue_decree("judicial_reform")


def test_decree_requirement_blocks_until_condition_met():
    state = GameState("russia", seed=13)
    state.indices["ecology"] = 95.0
    status, reason = state.decree_status(DECREES_BY_ID["green_transition"])
    assert status == "locked"
    assert "85" in reason
    state.indices["ecology"] = 60.0
    state.pc = 100.0
    assert state.decree_status(DECREES_BY_ID["green_transition"])[0] == "available"


def test_fiscal_policy_costs_pc_and_has_cooldown():
    state = GameState("germany", seed=17)
    state.pc = 20.0
    old_tax, old_spend = state.tax_rate, state.spending_rate
    old_approval = state.approval
    state.apply_fiscal_policy(old_tax + 1.0, old_spend - 1.0)
    assert state.pc == pytest.approx(17.0)
    assert state.tax_rate == pytest.approx(old_tax + 1.0)
    assert state.spending_rate == pytest.approx(old_spend - 1.0)
    assert state.approval < old_approval  # повышение налогов и сокращение расходов непопулярно
    with pytest.raises(GameError, match="через"):
        state.apply_fiscal_policy(old_tax + 2.0, old_spend)
    # после окончания месяца и ещё одного месяца кд спадает
    for _ in range(2):
        for doc in list(state.inbox):
            state.choose_document(doc["uid"], 0)
        state.end_month()
    state.pc = 20.0
    state.apply_fiscal_policy(state.tax_rate + 0.5, state.spending_rate)
    assert state.pc == pytest.approx(17.0)


def test_fiscal_preview_matches_applied_effects():
    state = GameState("france", seed=19)
    state.pc = 30.0
    preview = state.budget_preview(45.0, 40.0)
    assert preview["revenue"] > 0 and preview["expenses"] > 0 and preview["interest"] > 0
    assert preview["balance"] == pytest.approx(preview["revenue"] - preview["expenses"] - preview["interest"])
    assert state.fiscal_preview_effects(45.0, 40.0)["pc"] == -3
    assert state.fiscal_preview_effects(state.tax_rate, state.spending_rate) == {}


def test_end_month_advances_turn_and_generates_inbox():
    state = GameState("canada", seed=23)
    old_turn = state.turn
    old_gdp = state.gdp
    report = state.end_month()
    assert state.turn == old_turn + 1
    assert report["turn"] == old_turn
    assert report["month_label"] == "Январь 2025"
    assert len(report["highlights"]) >= 2
    assert report["advisor"]
    assert len(state.inbox) == 3
    assert len(state.history) == 2
    assert state.gdp != old_gdp
    assert state.pc > 0


def test_modifiers_tick_and_expire():
    state = GameState("poland", seed=29)
    state._add_modifier({"label": "Тест", "months": 2, "per_month": {"approval": 0.5}}, mid="test")
    first_turn = state.turn
    for doc in list(state.inbox):
        state.choose_document(doc["uid"], 0)
    state.end_month()
    assert state.modifiers[0]["months"] == 1
    assert state.decisions_log
    for doc in list(state.inbox):
        state.choose_document(doc["uid"], 0)
    report = state.end_month()
    if not state.game_over:
        assert all(m["id"] != "test" for m in state.modifiers)
        if report["turn"] > first_turn:
            assert any("Тест" in h for h in report["highlights"])


def test_full_term_ends_game_and_outcome():
    state = play_advisor("kazakhstan", seed=42)
    assert state.game_over
    assert state.game_over_reason == "term_completed"
    assert state.outcome is not None
    assert state.outcome["score"] > 0
    assert state.outcome["title"]
    assert state.outcome["metrics"]["months_played"] == TOTAL_MONTHS
    assert len(state.history) == TOTAL_MONTHS + 1
    with pytest.raises(GameError):
        state.end_month()


def test_early_collapse_ends_game():
    state = GameState("france", seed=31)
    state.stability = 0.0
    state.inbox = []
    report = state.end_month()
    assert state.game_over
    assert report["game_over"]
    assert state.game_over_reason == "collapse"
    assert state.outcome["title"] == "Правительство пало"
    assert state.outcome["score"] <= 25.0


def test_approval_resignation_streak():
    state = GameState("france", seed=37)
    state.approval = 5.0
    state.inbox = []
    reasons = []
    for _ in range(4):
        if state.game_over:
            break
        state.approval = 5.0
        state.inbox = []
        report = state.end_month()
        reasons.append((state.game_over, state.game_over_reason))
    assert state.game_over
    assert state.game_over_reason == "resignation"
    assert state.outcome["title"] == "Отставка под давлением улицы"


def test_save_load_roundtrip(tmp_path):
    state = GameState("brazil", seed=41)
    # немного разнообразим состояние
    for doc in list(state.inbox)[:1]:
        state.choose_document(doc["uid"], state.doc_advice(doc)["index"])
    state.issue_decree("deregulation")
    state._add_modifier({"label": "Тест", "months": 3, "per_month": {"approval": 0.2}}, mid="save_test")
    state.end_month()
    state.choose_document(state.inbox[0]["uid"], 1)

    path = tmp_path / "save.json"
    state.save(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["version"] == SAVE_VERSION == 2
    loaded = GameState.load(path)
    assert loaded.to_dict() == state.to_dict()
    assert loaded.country_id == state.country_id
    assert loaded.turn == state.turn
    assert loaded.inbox == state.inbox
    assert loaded.decisions_log == state.decisions_log
    # одинаковый следующий случайный выбор после загрузки
    s1 = GameState("brazil", seed=999)
    s2 = GameState("brazil", seed=999)
    p1, p2 = tmp_path / "a.json", tmp_path / "b.json"
    s1.save(p1)
    s2.save(p2)
    assert GameState.load(p1).to_dict() == GameState.load(p2).to_dict()

    info = peek_save(path)
    assert info["country_id"] == "brazil"
    assert info["turn"] == 2
    assert info["country_name"] == "Бразилия"
    assert peek_save(tmp_path / "missing.json") is None


def test_load_bad_file_raises_game_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(GameError):
        GameState.load(bad)
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"version": 999, "state": {}}), encoding="utf-8")
    with pytest.raises(GameError):
        GameState.load(wrong)


def test_save_v1_is_migrated_with_army_defaults(tmp_path):
    state = GameState("poland", seed=43)
    payload = state.to_dict()
    payload["version"] = 1
    for field in ("army_reserve", "recruits", "wars", "wars_finished"):
        payload["state"].pop(field)
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    loaded = GameState.load(legacy)
    assert loaded.country_id == "poland"
    assert loaded.army_reserve == ARMY_BASE["poland"]
    assert loaded.recruits == [] and loaded.wars == [] and loaded.wars_finished == []
    assert peek_save(legacy)["country_id"] == "poland"
    # сохранение после миграции уже новой версии
    upgraded = tmp_path / "upgraded.json"
    loaded.save(upgraded)
    assert json.loads(upgraded.read_text(encoding="utf-8"))["version"] == SAVE_VERSION


def test_country_decree_catalogs_differ_and_are_valid():
    catalogs = {}
    for country in COUNTRIES:
        cid = country["id"]
        catalog = get_country_decrees(cid)
        ids = [d["id"] for d in catalog]
        assert len(ids) == len(set(ids))
        assert len(catalog) == len(COMMON_DECREES) + len(COUNTRY_DECREES[cid])
        assert len(catalog) >= 40
        assert {d["id"] for d in COMMON_DECREES} <= set(ids)
        for decree in catalog:
            assert decree["country"] in (None, cid)
            assert decree["effects"] and decree["category"] and decree["cost"] > 0
        catalogs[cid] = frozenset(ids)
    assert len({catalog for catalog in catalogs.values()}) == len(COUNTRIES)
    # национальный указ своей страны доступен, чужой — нет
    state = GameState("russia", seed=47)
    own = next(d for d in COUNTRY_DECREES["russia"]
               if d["id"] in {x["id"] for x in state.decrees_catalog()})
    assert "ru_arctic_route" in catalogs["russia"]
    assert "ru_arctic_route" not in catalogs["china"]
    state.pc = 100.0
    state.issue_decree("ru_arctic_route")
    assert "ru_arctic_route" in state.decrees_done
    other = GameState("china", seed=47)
    other.pc = 100.0
    with pytest.raises(GameError):
        other.issue_decree(own["id"])
    with pytest.raises(GameError):
        other.issue_decree("us_chips")


def test_political_capital_has_no_upper_limit():
    state = GameState("germany", seed=53)
    state.pc = 250.0
    state.apply_effects({"pc": 40.0})
    assert state.pc == pytest.approx(290.0)
    state.apply_effects({"pc": 15.0})
    assert state.pc == pytest.approx(305.0)
    state.inbox = []
    state.end_month()
    assert state.pc > 305.0
    # бюджетный манёвр тоже не режет ПК до сотни
    state.pc = 180.0
    state.apply_fiscal_policy(state.tax_rate + 1.0, state.spending_rate)
    assert state.pc == pytest.approx(177.0)
    # указ издан при ПК заметно выше 100
    state.pc = 400.0
    state.issue_decree("deregulation")
    assert state.pc == pytest.approx(400.0 - DECREES_BY_ID["deregulation"]["cost"])


def test_declare_war_costs_pc_and_creates_three_sectors():
    state = GameState("russia", seed=59)
    state.pc = 50.0
    approval_before = state.approval
    entry = state.declare_war("kazakhstan")
    assert state.pc == pytest.approx(50.0 - WAR_DECLARE_PC)
    assert "Война объявлена" in entry["result"]
    war = state.war_with("kazakhstan")
    assert war is not None
    assert len(war["sectors"]) == 3
    assert [s["control"] for s in war["sectors"]] == [50.0, 50.0, 50.0]
    assert [s["player"] for s in war["sectors"]] == [0, 0, 0]
    assert sum(s["enemy"] for s in war["sectors"]) >= 3
    assert war["support"] > 0
    assert state.approval < approval_before
    with pytest.raises(GameError):
        state.declare_war("kazakhstan")
    with pytest.raises(GameError):
        state.declare_war("russia")
    assert state.advisor_brief("war")


def test_war_transfers_orders_and_battle():
    state = GameState("russia", seed=61)
    state.pc = 50.0
    state.declare_war("kazakhstan")
    war = state.war_with("kazakhstan")
    wid = war["id"]
    reserve = state.army_reserve
    state.transfer_division(wid, -1, 1)
    state.transfer_division(wid, -1, 1)
    state.transfer_division(wid, 1, 0)
    assert state.army_reserve == reserve - 2
    assert war["sectors"][1]["player"] == 1
    assert war["sectors"][0]["player"] == 1
    with pytest.raises(GameError):
        state.transfer_division(wid, 2, -1)  # на правом фланге пусто
    with pytest.raises(GameError):
        state.set_sector_order(wid, 99, "attack")
    state.set_sector_order(wid, 0, "attack")
    assert war["sectors"][0]["order"] == "attack"
    with pytest.raises(GameError):
        state.set_sector_order(wid, 0, "charge")
    before_months = war["months"]
    state.inbox = []
    report = state.end_month()
    assert war["months"] == before_months + 1
    assert any("Фронт с Казахстан" in h for h in report["highlights"])
    assert state.army_total() >= 0


def test_recruit_division_arrives_next_month():
    state = GameState("france", seed=67)
    state.pc = 50.0
    reserve = state.army_reserve
    old_treasury_debt = state.debt_stock
    cost = state.division_cost()
    info = state.recruit_division()
    assert state.recruits and len(state.recruits) == 1
    assert state.pc == pytest.approx(50.0 - 2)
    assert info["cost"] == pytest.approx(cost)
    state.pc = 0.0
    with pytest.raises(GameError):
        state.recruit_division()
    state.inbox = []
    assert RECRUIT_MONTHS == 1
    state.end_month()
    assert state.recruits == []
    assert state.army_reserve == reserve + 1
    assert state.debt_stock >= old_treasury_debt  # дивизия оплачена из казны/займов


def test_war_economy_effects():
    state = GameState("usa", seed=71)
    base_budget = state.budget_preview()
    base_growth = state.forecast_growth_real()
    old_stability = state.stability
    state.pc = 50.0
    state.declare_war("canada")
    war_budget = state.budget_preview()
    assert war_budget["war_spend"] == pytest.approx(state.gdp * WAR_SPEND_PCT / 100.0 / 12.0)
    assert war_budget["expenses"] - base_budget["expenses"] == pytest.approx(war_budget["war_spend"])
    expected_growth = base_growth - WAR_GROWTH_DRAG + 0.020 * (state.stability - old_stability)
    assert state.forecast_growth_real() == pytest.approx(expected_growth)


def test_peace_deal_outcomes():
    state = GameState("brazil", seed=73)
    state.pc = 100.0
    state.declare_war("argentina")
    war = state.war_with("argentina")
    wid = war["id"]
    # выгодный мир
    for sec in war["sectors"]:
        sec["control"] = PEACE_GOOD_LINE + 10
    assert state.war_peace_result(war) == "peace_good"
    approval_before = state.approval
    entry = state.offer_peace(wid)
    assert entry["war_result"] == "peace_good"
    assert state.war_with("argentina") is None
    assert state.wars_finished[-1]["result"] == "peace_good"
    assert state.approval > approval_before
    with pytest.raises(GameError):
        state.offer_peace(wid)
    # невыгодный мир
    state.declare_war("argentina")
    war2 = state.war_with("argentina")
    for sec in war2["sectors"]:
        sec["control"] = PEACE_BAD_LINE - 10
    assert state.war_peace_result(war2) == "peace_bad"
    entry2 = state.offer_peace(war2["id"])
    assert entry2["war_result"] == "peace_bad"
    # нейтральный мир
    state.declare_war("argentina")
    war3 = state.war_with("argentina")
    for sec in war3["sectors"]:
        sec["control"] = 50.0
    assert state.war_peace_result(war3) == "peace_status"
    state.offer_peace(war3["id"])
    assert state.wars_finished[-1]["result"] == "peace_status"


def test_war_victory_and_defeat_in_battle():
    state = GameState("china", seed=79)
    state.pc = 100.0
    state.declare_war("kazakhstan")
    war = state.war_with("kazakhstan")
    wid = war["id"]
    # готовим явную победу: враг почти разбит, контроль высокий
    for sec in war["sectors"]:
        sec["control"] = 89.0
        sec["player"] = 20
        sec["enemy"] = 1
        sec["order"] = "attack"
    state.inbox = []
    state.end_month()
    assert state.war_by_id(wid) is None
    assert state.wars_finished[-1]["result"] == "victory"
    assert state.wars_finished[-1]["enemy_id"] == "kazakhstan"
    assert "Победа" in state.wars_finished[-1]["result_label"]
    # теперь явное поражение
    state.pc = 100.0
    state.declare_war("japan")
    war2 = state.war_with("japan")
    for sec in war2["sectors"]:
        sec["control"] = 10.0
        sec["player"] = 1
        sec["enemy"] = 30
        sec["order"] = "defend"
    state.inbox = []
    state.end_month()
    assert state.war_with("japan") is None
    assert state.wars_finished[-1]["result"] == "defeat"
    assert "Поражение" in state.wars_finished[-1]["result_label"]


def test_war_survives_save_roundtrip(tmp_path):
    state = GameState("turkey", seed=83)
    state.pc = 100.0
    state.declare_war("poland")
    war = state.war_with("poland")
    state.transfer_division(war["id"], -1, 0)
    state.set_sector_order(war["id"], 0, "attack")
    state.recruit_division()
    path = tmp_path / "war_save.json"
    state.save(path)
    loaded = GameState.load(path)
    assert loaded.to_dict() == state.to_dict()
    lw = loaded.war_with("poland")
    assert lw["sectors"][0]["player"] == 1
    assert lw["sectors"][0]["order"] == "attack"
    assert len(loaded.recruits) == 1
    # продолжение партии не падает
    loaded.inbox = []
    loaded.end_month()


def test_no_decision_run_does_not_crash():
    # Если игрок просто завершает месяцы, партия должна корректно закончиться.
    for country in COUNTRIES:
        state = GameState(country["id"], seed=5)
        guard = 0
        while not state.game_over and guard < 60:
            state.inbox = []
            state.end_month()
            guard += 1
        assert state.game_over
        assert state.outcome
        assert guard <= TOTAL_MONTHS
