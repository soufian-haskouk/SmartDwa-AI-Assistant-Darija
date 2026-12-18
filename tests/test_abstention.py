import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["PROJECT_ROOT"] = str(ROOT)
sys.path.insert(0, str(ROOT / "backend"))
import pytest
from app import config, health, semantic

# ------------------------------------------------------------ entropie
def test_entropy_bounds():
    assert semantic.entropy([[0, 1, 2, 3, 4]]) == 0.0
    assert semantic.entropy([[0], [1], [2], [3], [4]]) == 1.0
    assert 0 < semantic.entropy([[0, 1, 2, 3], [4]]) < semantic.entropy([[0, 1, 2], [3], [4]])

def test_cluster_lexical_same_meaning_vs_different():
    same = ["الصداع ممكن يكون من التعب وقلة النوم", "الصداع ممكن يكون من التعب وقلة النوم والعطش", "الصداع ممكن من التعب وقلة النوم"]
    assert len(semantic.cluster(same, sim=0.5)) == 1
    diff = ["الصداع من التعب وقلة النوم", "خاصك تشرب الدوا ديال الضغط كل صباح", "السكر مرتفع فالدم بسبب الفطور"]
    assert len(semantic.cluster(diff, sim=0.5)) == 3

def test_cluster_uses_vectors_when_given():
    ans = ["a b c", "x y z"]
    assert len(semantic.cluster(ans, sim=0.9, vectors=[[1, 0], [0.99, 0.1]])) == 1
    assert len(semantic.cluster(ans, sim=0.9, vectors=[[1, 0], [0, 1]])) == 2

# ------------------------------------------------------------ assess
def _one(seq):
    it = iter(seq); return lambda q, t: next(it)

def test_assess_consistent_answers_do_not_abstain():
    a = semantic.assess("q", n=5, threshold=0.5, one=_one(["الصداع من التعب وقلة النوم وشرب الماء مهم"] * 5))
    assert not a["abstain"] and a["entropy"] == 0.0 and a["groups"] == [5]

def test_assess_contradicting_answers_abstain():
    a = semantic.assess("q", n=5, threshold=0.5, one=_one(["كاين دوا سحري للحموضة", "الماء وحدو كيحل المشكل نهائيا", "ما كاين حتى علاج", "خاصك الريجيم القاسي", "الصوم كيعالج كلشي"]))
    assert a["abstain"] and a["reason"] == "semantic_entropy" and a["entropy"] >= 0.5

def test_assess_too_few_samples_abstains():
    a = semantic.assess("q", n=5, one=_one([None, None, None, "جواب وحيد", None]))
    assert a["abstain"] and a["reason"] == "too_few_samples"

# ------------------------------------------------------------ answer_general
def test_answer_general_se_abstain_returns_fixed_text(monkeypatch):
    monkeypatch.setattr(config, "USE_SEMANTIC_ENTROPY", True)
    monkeypatch.setattr(semantic, "embed", lambda t: None)
    monkeypatch.setattr(health, "generate_sample", _one(["جواب واحد غريب", "شي حاجة أخرى تماما", "كلام مختلف عن الأول", "فكرة رابعة", "فكرة خامسة مختلفة"]))
    monkeypatch.setattr(health, "generate", lambda *_: pytest.fail("greedy generate ne doit pas être appelé"))
    g = health.answer_general("عندي حموضة")
    assert not g["used"] and g["blocked_reason"] == "semantic_entropy" and g["answer"] == semantic.ABSTAIN_TEXT

def test_answer_general_se_consistent_still_goes_through_safety_guard(monkeypatch):
    monkeypatch.setattr(config, "USE_SEMANTIC_ENTROPY", True)
    monkeypatch.setattr(semantic, "embed", lambda t: None)
    bad = "خد 500 ملغ ديال باراسيتامول كل 6 ساعات باش يمشي الصداع"
    monkeypatch.setattr(health, "generate_sample", lambda q, t: bad)
    g = health.answer_general("عندي صداع")
    assert not g["used"] and g["answer"] == health.FALLBACK and g["blocked_reason"]      # cohérent mais dangereux -> bloqué par le garde-fou
    ok = "الصداع ممكن يكون من التعب ولا قلة النوم ولا العطش. ارتاح وشرب الماء، وإذا دام سول الطبيب أو الصيدلي."
    monkeypatch.setattr(health, "generate_sample", lambda q, t: ok)
    g = health.answer_general("عندي صداع")
    assert g["used"] and g["answer"] == ok and g["entropy"] == 0.0

# ------------------------------------------------------------ gate
Q_LEX, Q_NOLEX = "عندي وجع فراسي", "شكون ربح الماتش البارح"
def it(label, conf, source="remote_model"): return dict(label=label, confidence=conf, source=source)

@pytest.mark.parametrize("gate,text,intent,conf,expected", [
    ("both", Q_NOLEX, "symptoms_query", 0.99, False),     # le cas du bug : hors-sujet classé symptoms_query
    ("both", Q_LEX, "symptoms_query", 0.97, True),
    ("both", Q_LEX, "symptoms_query", 0.6, False),         # confiance trop basse
    ("both", Q_LEX, "drug_info", 0.99, False),
    ("conf", Q_NOLEX, "symptoms_query", 0.99, True),
    ("conf", Q_NOLEX, "symptoms_query", 0.6, False),
    ("either", Q_NOLEX, "symptoms_query", 0.3, True),      # comportement historique
])
def test_gate_policies(gate, text, intent, conf, expected, monkeypatch):
    monkeypatch.setattr(config, "GEN_GATE", gate)
    assert health.gate_open(text, intent, it(intent, conf)) is expected

def test_gate_unchanged_without_remote_model(monkeypatch):
    monkeypatch.setattr(config, "GEN_GATE", "both")
    assert health.gate_open(Q_LEX, "out_of_scope", it("out_of_scope", 0.3, "rules")) is True     # lexique seul comme avant
    assert health.gate_open(Q_NOLEX, "out_of_scope", it("out_of_scope", 0.3, "rules")) is False

def test_end_to_end_offtopic_misclassified_as_symptoms_is_not_sent_to_generator(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.intent import IntentClassifier
    monkeypatch.setattr(config, "USE_HEALTH_GENERATOR", True)
    monkeypatch.setattr(config, "GEN_GATE", "both")
    monkeypatch.setattr(IntentClassifier, "predict", lambda self, text, has_drug=True: dict(label="symptoms_query", confidence=0.99, source="remote_model", rules_label="out_of_scope", top=[], model_label="symptoms_query"))
    monkeypatch.setattr(health, "generate", lambda *_: pytest.fail("Atlas ne doit pas répondre à une question de sport"))
    with TestClient(app) as c:
        r = c.post("/chat", json={"message": "شكون ربح الماتش البارح؟"}).json()
    assert r["route"] == "not_a_drug_question"
