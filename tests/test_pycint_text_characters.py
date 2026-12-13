"""A character of what ROOT's methods answer as text: ``obj->GetTitle()[0]`` is a ``char``.

It is nought where the text has ended and is compared, printed and joined as C++'s is. What is
expected is what ROOT 6.40.04 prints of the same macro.
"""

from __future__ import annotations

from typing import Any

from xrdroot.pycint.execute import run_source

MACRO = r"""
void characters() {
   TNamed n("abc", "");
   if (!n.GetTitle()[0]) puts("no title");
   if (n.GetName()[0] == 'a') puts("an a");
   std::cout << n.GetName()[1] << n.GetName()[2] << " " << isalpha(n.GetName()[0]) << std::endl;
   for (int i = 0; n.GetName()[i]; ++i) printf("%c.%d ", n.GetName()[i], n.GetName()[i]);
   TString joined;
   joined += n.GetName()[1];
   printf("%s\n", joined.Data());
   TH1F h("h", "", 4, 0, 4);
   h.GetArray()[1] = 3;
   h.GetArray()[1] += 2;
   printf("%d %g\n", h.GetOption()[0], h.GetBinContent(1));
}
"""


def test_a_character_of_a_name_or_a_title_is_a_number_until_the_text_ends(capsys: Any) -> None:
    run_source(MACRO, "characters.C")
    assert capsys.readouterr().out == "no title\nan a\nbc 1\na.97 b.98 c.99 b\n0 5\n"


def test_a_field_of_a_query_that_is_empty_has_a_nought_first(capsys: Any) -> None:
    run_source(
        r"""
void fields() {
   TSQLServer *db = TSQLServer::Connect("sqlite://:memory:", "", "");
   TSQLResult *result = db->Query("SELECT '' UNION ALL SELECT 'x'");
   while (TSQLRow *row = result->Next()) puts(row->GetField(0)[0] ? "text" : "empty");
}
""",
        "fields.C",
    )
    assert capsys.readouterr().out == "empty\ntext\n"
