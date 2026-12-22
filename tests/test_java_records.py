"""Regression guard: Java records must stay visible to the measure.

lizard 1.23.0 returns NO functions for a record that declares a method returning the
record's own type (`public Person with(...)`, `static Range of(...)`): the file scores as
"no functions, no cost", so any change to it scored impact 0 and could never fail a gate.
Records are how modern Java writes DTOs and value types, so this hid a large share of a
backend (in one study ~500 cyclomatic complexity per Spring app).

As with the annotation guard, these assert the behaviour, not a version: whatever lizard
is installed, every method of a record must be seen, at its real line, and a method added
to one must cost something.
"""
from gitutil import commit, score, stage, write

from impact_gate.core.lizard_plugin import java_records_as_classes

RECORD = """package fixture;

import java.util.List;

public record Person(long id,
        List<String> tags) {

    public Person with(String tag) {
        return new Person(id, tags);
    }

    public boolean tagged() {
        return !tags.isEmpty();
    }
}
"""

RECORD_PLUS_METHOD = RECORD.replace(
    """    public boolean tagged() {""",
    """    public static Person of(long id) {
        if (id < 0) {
            throw new IllegalArgumentException();
        }
        return new Person(id, List.of());
    }

    public boolean tagged() {""", 1)

PATH = "src/main/java/fixture/Person.java"


def _units(src):
    from impact_gate.core.units import get_plugin
    return get_plugin(".java").parse(src.encode(), PATH)


def test_parser_sees_every_method_of_a_record_at_its_line():
    units = {u.name: u.start_line for u in _units(RECORD)}
    assert units == {"Person::with": 8, "Person::tagged": 12}, (
        f"the Java parser sees {units or 'NOTHING'} in a record. Every change to such a "
        "file would score 0 (lizard 1.23.0 does this).")


def test_record_shapes():
    nested = ("class Outer {\n    record Pair<A, B>(A a, B b) {\n"
              "        Pair<B, A> swap() { return new Pair<>(b, a); }\n    }\n}\n")
    annotated = ("record Range(@Min(0) int from, int to) {\n"
                 "    static Range of(int a, int b) { return new Range(Math.min(a, b), Math.max(a, b)); }\n}\n")
    assert {u.name.split("::")[-1] for u in _units(nested)} == {"swap"}
    assert {u.name.split("::")[-1]: u.start_line for u in _units(annotated)} == {"of": 2}


def test_rewrite_keeps_lines_and_leaves_other_code_alone():
    assert java_records_as_classes(RECORD).count("\n") == RECORD.count("\n")
    plain = "class C {\n    int record(int x) { return x; }\n}\n"     # `record` as a name, no header
    assert java_records_as_classes(plain) == plain


def test_method_added_to_a_record_costs_something(repo):
    write(repo, PATH, RECORD)
    commit(repo, "record")
    stage(repo, PATH, RECORD_PLUS_METHOD)

    s = score(repo, mode="staged")
    assert s.files_changed == 1
    assert s.impact > 0, "a method accreted onto a record must not be free"
    assert any(u.name == "Person::of" for u in s.units)
