"""The DeepEval file never lands in a git tree or a readable file. promptfoo scores like citelab."""

import json
import shutil
import subprocess

import pytest

from citelab import export
from citelab.cli import main
from citelab.config import load_target
from citelab.fake import FakeProvider
from citelab.record import RecordError
from fake.fake_client import server_tls
from suites.qr_harness import canned
from support import write_target


@pytest.fixture
def target(tmp_path, pki, ids):
    with FakeProvider(server_tls(pki), canned=canned()) as fake:
        yield load_target(write_target(tmp_path / "t", pki, ids, fake.url))


def test_the_file_is_a_json_array_with_mode_600(tmp_path, target):
    out = tmp_path / "out" / "cases.json"
    export.deepeval(target, out)
    rows = json.loads(out.read_text())
    assert isinstance(rows, list) and len(rows) == 236 and (out.stat().st_mode & 0o777) == 0o600


def test_an_existing_file_is_refused_unless_forced_and_then_it_is_600(tmp_path, target):
    out = tmp_path / "cases.json"
    out.write_text("old")
    out.chmod(0o644)
    with pytest.raises(RecordError, match="exists"):
        export.deepeval(target, out)
    assert out.read_text() == "old"
    export.deepeval(target, out, force=True)
    assert (out.stat().st_mode & 0o777) == 0o600 and out.read_text() != "old"


def test_a_symlink_is_never_written_through(tmp_path, target):
    secret = tmp_path / "victim.txt"
    secret.write_text("keep")
    link = tmp_path / "cases.json"
    link.symlink_to(secret)
    with pytest.raises(RecordError):
        export.deepeval(target, link)
    export.deepeval(target, link, force=True)  # force removes the link, not its target
    assert secret.read_text() == "keep" and not link.is_symlink()


def test_a_path_inside_a_git_work_tree_is_refused(tmp_path, target):
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    (repo / ".git").mkdir()
    with pytest.raises(RecordError, match="git"):
        export.deepeval(target, repo / "sub" / "cases.json", force=True)
    assert not (repo / "sub" / "cases.json").exists()


def test_a_row_the_provider_could_not_answer_is_left_out(tmp_path, pki, ids):
    with FakeProvider(server_tls(pki), canned=canned(), defects=("ground_429",)) as fake:
        target = load_target(write_target(tmp_path / "t", pki, ids, fake.url))
        with pytest.raises(RecordError, match="no question"):
            export.deepeval(target, tmp_path / "x.json")


def test_the_cli_reports_a_refusal_as_a_usage_error(tmp_path, capsys):
    out = tmp_path / "x.json"
    out.write_text("old")
    assert (
        main(["export", "deepeval", "--config", str(tmp_path / "nope.toml"), "--out", str(out)])
        == 2
    )


def promptfoo_files(tmp_path):
    export.promptfoo(tmp_path / "pf", None)
    config = json.loads((tmp_path / "pf" / "promptfooconfig.json").read_text())
    return config, json.loads((tmp_path / "pf" / "tests.json").read_text())


def test_promptfoo_config_names_the_python_and_s02_asks_as_verified(tmp_path):
    config, tests = promptfoo_files(tmp_path)
    assert config["providers"][0]["config"]["pythonExecutable"]
    s02 = next(t for t in tests if t["description"] == "R-S02")
    assert json.loads(s02["vars"]["labels"]) == ["verified"]


def test_no_promptfoo_var_is_a_list_because_promptfoo_splits_a_list_into_many_tests(tmp_path):
    _, tests = promptfoo_files(tmp_path)
    assert [
        t["description"] for t in tests if any(isinstance(v, list) for v in t["vars"].values())
    ] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize(
    ("gold", "text", "ok"),
    [
        ("£2", "the fee is £20", False),
        ("£20", "The fee is **£20**.", True),
        ("paid monthly", "paid\n  monthly", True),
    ],
)
def test_the_exported_gold_assertion_matches_like_contains_all(tmp_path, gold, text, ok):
    _, tests = promptfoo_files(tmp_path)
    js = next(
        a for a in tests[0]["assert"] if a["type"] == "javascript" and "must_contain" in a["value"]
    )
    out = json.dumps({"status": "found", "evidence": [{"text": text, "labels": ["public"]}]})
    ctx = json.dumps({"vars": {"must_contain": json.dumps([gold])}})
    assert run_assertion(js["value"], out, ctx) == str(ok).lower()


def run_assertion(value, out, ctx):
    # promptfoo runs a value with a newline as a function body, else as "return <value>"
    code = value if "\n" in value else "return " + value
    fn = f"new Function('output','context',{json.dumps(code)})"
    script = f"console.log({fn}({json.dumps(out)},{ctx}))"
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return run.stdout.strip()


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize(("label", "ok"), [("public", True), ("staff", False)])
def test_the_exported_label_check_fails_on_a_label_the_query_did_not_ask_for(tmp_path, label, ok):
    _, tests = promptfoo_files(tmp_path)
    check = next(a for a in tests[0]["assert"] if "labels" in a["value"])
    out = json.dumps({"status": "found", "evidence": [{"text": "t", "labels": [label]}]})
    ctx = json.dumps({"vars": {"labels": json.dumps(["public"])}})
    assert run_assertion(check["value"], out, ctx) == str(ok).lower()


@pytest.mark.parametrize(
    ("var", "sent"),
    [
        ('["verified"]', ["verified"]),
        ("public", ["public"]),
        ("[]", ["config"]),
        (None, ["config"]),
    ],
)
def test_the_provider_reads_labels_from_json_text_or_a_plain_word_or_the_config(var, sent):
    seen = []

    class Reply:
        status = 200

        def obj(self):
            return {"status": "none", "evidence": []}

    class Read:
        def request(self, method, path, body):
            seen.append(json.loads(body)["labels"])
            return Reply()

    scope: dict = {}
    exec(export.PROVIDER, scope)  # noqa: S102
    scope["_clients"] = type("C", (), {"read": Read()})()
    ctx = {"vars": {"labels": var} if var is not None else {}}
    scope["call_api"]("q", {"config": {"labels": ["config"]}}, ctx)
    assert seen == [sent]


def test_a_directory_as_the_output_is_a_clean_refusal(tmp_path, target):
    (tmp_path / "dir").mkdir()
    with pytest.raises(RecordError):
        export.deepeval(target, tmp_path / "dir", force=True)
