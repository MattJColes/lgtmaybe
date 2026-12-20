"""Exercise the private selector on real source files, without a model."""

import io
import json
from pathlib import Path

from lgtmaybe.core.models import PRContext, Provider, ReviewConfig
from lgtmaybe.engine.audit import CandidateAudit, current_audit
from lgtmaybe.engine.compress import count_tokens
from lgtmaybe.engine.lenses import _Lens
from lgtmaybe.engine.proactive import support_lenses
from lgtmaybe.engine.related_tests import build_reference_corpus


def _support(root: Path, patch: str, source: str) -> str:
    path = "service.py"
    (root / path).write_text(source, encoding="utf-8")
    diff = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n{patch}"
    ctx = PRContext(
        diff=diff,
        file_contents={path: source},
        changed_files=[path],
        base_sha="a",
        head_sha="b",
        repo="local/test",
        pr_number=0,
    )
    stream = io.StringIO()
    token = current_audit.set(CandidateAudit(stream, shadow="proactive-context"))
    try:
        lens = _Lens(id="proactive-context", user_block="task")
        (result,) = support_lenses(
            [lens],
            [(path, diff)],
            ctx,
            ReviewConfig(provider=Provider.ollama, model="offline"),
            build_reference_corpus(lambda: root),
        )
    finally:
        current_audit.reset(token)
    block = result.user_block.removesuffix("\n\ntask")
    assert count_tokens(block) == json.loads(stream.getvalue())["record"]["tokens"] <= 4000
    return block


def test_unchanged_use_deep_inside_modified_function(tmp_path: Path) -> None:
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def send():\n+    recipient = preferred()\n",
        "def send():\n    recipient = preferred()\n"
        + "    pass\n" * 70
        + "    deliver(recipient)\n",
    )
    assert "deliver(recipient)" in block


def test_unchanged_neighbor_leads_to_second_definition(tmp_path: Path) -> None:
    patch = "@@ -1 +1,2 @@\n+reserve_order()\n submit_order()\n"
    source = "reserve_order()\nsubmit_order()\n" + "\n" * 50
    source += "def reserve_order():\n    return 413\n" + "\n" * 50
    source += "def submit_order():\n    return 946\n"
    block = _support(tmp_path, patch, source)
    assert "return 413" in block and "return 946" in block


def test_call_site_beats_earlier_mention(tmp_path: Path) -> None:
    (tmp_path / "consumer.py").write_text(
        "def run():\n    # finalize_order is called below\n"
        + "    pass\n" * 90
        + "    return finalize_order(checkout)\n",
        encoding="utf-8",
    )
    block = _support(tmp_path, "@@ -0,0 +1 @@\n+finalize_order(cart)\n", "finalize_order(cart)\n")
    assert "return finalize_order(checkout)" in block


def test_nearby_windows_keep_both_operations_without_repeating_lines(tmp_path: Path) -> None:
    (tmp_path / "consumer.py").write_text(
        "pass\n" * 15 + "finalize_order(first)\n" + "pass\n" * 19 + "finalize_order(second)\n",
        encoding="utf-8",
    )
    block = _support(tmp_path, "@@ -0,0 +1 @@\n+finalize_order(cart)\n", "finalize_order(cart)\n")
    assert "finalize_order(second)" in block
    assert block.count("pass\n") == 29


def test_nearby_call_finds_external_helpers_within_shared_budget(tmp_path: Path) -> None:
    for name in ("alpha", "bravo", "charlie"):
        (tmp_path / f"{name}.py").write_text(
            f"def submit_order():\n    return '{name}" + " token" * 1700 + "'\n",
            encoding="utf-8",
        )
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n+reserve_order()\n submit_order()\n",
        "reserve_order()\nsubmit_order()\n",
    )
    assert "alpha.py" in block and "bravo.py" in block
    assert "charlie.py" not in block


def test_spare_capacity_keeps_first_four_and_adds_distant_consumer(tmp_path: Path) -> None:
    (tmp_path / "worker.py").write_text(
        ("dispatch(item)\n" + "pass\n" * 40) * 4 + "dispatch(final_item)\n", encoding="utf-8"
    )
    block = _support(tmp_path, "@@ -0,0 +1 @@\n+dispatch(cart)\n", "dispatch(cart)\n")
    assert block.count("dispatch(item)") == 4
    assert "dispatch(final_item)" in block


def test_reclaims_context_already_in_expanded_diff(tmp_path: Path) -> None:
    source = "def submit_order():\n    detail = 431\n    validate(cart)\n    publish(cart)\n"
    (tmp_path / "worker.py").write_text("def validate(cart):\n    return 692\n", encoding="utf-8")
    block = _support(tmp_path, "@@ -3 +3 @@\n-    validate(old)\n+    validate(cart)\n", source)
    assert "detail = 431" not in block
    assert "return 692" in block


def test_traces_assignment_to_distant_consumer(tmp_path: Path) -> None:
    source = "def order():\n    source_id = choose()\n    receipt = lookup(source_id)\n"
    source += "    pass\n" * 50 + "    publish(receipt)\n"
    block = _support(tmp_path, "@@ -1 +1,2 @@\n def order():\n+    source_id = choose()\n", source)
    assert "publish(receipt)" in block


def test_traces_changed_field_to_initializer_in_caller(tmp_path: Path) -> None:
    (tmp_path / "caller.py").write_text(
        "def start():\n    record.entries = allocate()\n"
        + "    pass\n" * 50
        + "    process(record)\n",
        encoding="utf-8",
    )
    source = "def process(record):\n    record.entries = resize(record.entries)\n"
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def process(record):\n+    record.entries = resize(record.entries)\n",
        source,
    )
    assert "record.entries = allocate()" in block


def test_traces_call_argument_to_local_callback(tmp_path: Path) -> None:
    (tmp_path / "caller.py").write_text(
        "def on_event(value):\n    persist(value)\n" + "    pass\n" * 50 + "register(on_event)\n",
        encoding="utf-8",
    )
    source = "def register(callback):\n    dispatch(callback)\n"
    block = _support(
        tmp_path, "@@ -1 +1,2 @@\n def register(callback):\n+    dispatch(callback)\n", source
    )
    assert "persist(value)" in block


def test_linked_initializers_are_capped_and_do_not_repeat_call_context(tmp_path: Path) -> None:
    caller = "process(record)\nrecord.entries = allocate(0)\n"
    for index in range(1, 5):
        caller += "pass\n" * 40 + f"record.entries = allocate({index})\n"
    (tmp_path / "caller.py").write_text(caller, encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def process(record):\n+    record.entries = resize(record.entries)\n",
        "def process(record):\n    record.entries = resize(record.entries)\n",
    )
    assert block.count("allocate(0)") == 1
    assert "allocate(3)" in block
    assert "allocate(4)" not in block


def test_oversized_linked_initializer_preserves_original_caller(tmp_path: Path) -> None:
    caller = "process(record)\n" + "pass\n" * 40 + "record.entries = '" + " token" * 4100 + "'\n"
    (tmp_path / "caller.py").write_text(caller, encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def process(record):\n+    record.entries = resize(record.entries)\n",
        "def process(record):\n    record.entries = resize(record.entries)\n",
    )
    assert "process(record)" in block
    assert " token" not in block


def test_direct_caller_beats_many_incidental_matches_at_file_limit(tmp_path: Path) -> None:
    for index in range(12):
        (tmp_path / f"other{index}.py").write_text(
            "format_value(check_input())\n", encoding="utf-8"
        )
    (tmp_path / "worker.py").write_text("submit_order(invoice)\n", encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def submit_order(item):\n+    format_value(check_input())\n",
        "def submit_order(item):\n    format_value(check_input())\n",
    )
    assert "submit_order(invoice)" in block


def test_rare_changed_function_outranks_common_changed_function(tmp_path: Path) -> None:
    for index in range(3):
        (tmp_path / f"client{index}.py").write_text("process(data)\n", encoding="utf-8")
    (tmp_path / "worker.py").write_text("ship_invoice(data)\n", encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1,2 +1,4 @@\n def process(item):\n+    pass\n def ship_invoice(item):\n+    pass\n",
        "def process(item):\n    pass\ndef ship_invoice(item):\n    pass\n",
    )
    assert block.index("worker.py") < block.index("client0.py")


def test_rare_added_helper_beats_common_changed_name_at_cutoff(tmp_path: Path) -> None:
    for index in range(12):
        (tmp_path / f"consumer{index}.py").write_text("process(data)\n", encoding="utf-8")
    (tmp_path / "worker.py").write_text("def drain_queue():\n    return 817\n", encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def process(data):\n+    drain_queue()\n",
        "def process(data):\n    drain_queue()\n",
    )
    assert "return 817" in block


def test_unchanged_neighbor_does_not_receive_added_helper_weight(tmp_path: Path) -> None:
    for index in range(3):
        (tmp_path / f"client{index}.py").write_text("send_order()\n", encoding="utf-8")
    (tmp_path / "archive.py").write_text("archive_order()\n", encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n+send_order()\n archive_order()\n",
        "send_order()\narchive_order()\n",
    )
    assert block.index("client0.py") < block.index("archive.py")


def test_preserves_existing_excerpt_and_recovers_distant_call_under_pressure(
    tmp_path: Path,
) -> None:
    caller = (
        "def dispatch_order():\n    return 'original"
        + " token" * 3690
        + "'\n"
        + "pass\n" * 40
        + "# "
        + " filler" * 500
        + "\n"
        + "pass\n" * 6
        + "receipt = dispatch_order()\n"
        + "send(receipt)\n"
        + "archive(receipt)\n"
    )
    (tmp_path / "caller.py").write_text(caller, encoding="utf-8")
    block = _support(
        tmp_path,
        "@@ -1 +1,2 @@\n def dispatch_order():\n+    return 123\n",
        "def dispatch_order():\n    return 123\n",
    )
    assert "return 'original" in block
    assert "receipt = dispatch_order()\nsend(receipt)\narchive(receipt)" in block
    assert " filler" not in block
