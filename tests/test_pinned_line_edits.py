"""Offline deterministic source-boundary contract; no provider calls."""
import unittest
from ai_product_factory.pinned_line_edits import PinnedLineSource, materialize_change, change_schema


class PinnedLineTests(unittest.TestCase):
    def test_repeated_lines_can_be_edited_without_copying_anchor_text(self):
        source=PinnedLineSource("app/server.js","same\nsame\nsame\n")
        b=source.boundary
        self.assertEqual(source.apply([{"start":b(1),"end":b(2),"replacement":"changed\n"}]),
                         "same\nchanged\nsame\n")

    def test_insert_delete_adjacent_replace_and_crlf_preserved(self):
        source=PinnedLineSource("a.js","first\r\nold\r\nremove\r\nlast")
        b=source.boundary
        result=source.apply([
            {"start":b(0),"end":b(0),"replacement":"header\r\n"},
            {"start":b(1),"end":b(2),"replacement":"new\r\n"},
            {"start":b(2),"end":b(3),"replacement":""},
            {"start":b(4),"end":b(4),"replacement":" tail"},
        ])
        self.assertEqual(result,"header\r\nfirst\r\nnew\r\nlast tail")

    def test_large_source_does_not_echo_unchanged_context_in_output(self):
        prior="".join(f"line {i}\n" for i in range(2000))
        source=PinnedLineSource("a.js",prior)
        result=materialize_change("a.js",prior,{"edits":[
            {"start":source.boundary(1750),"end":source.boundary(1751),"replacement":"fixed\n"}]})
        self.assertEqual(result,prior.replace("line 1750\n","fixed\n"))
        self.assertEqual(source.view()["eof"],source.boundary(2000))

    def test_stale_or_cross_file_boundary_rejected(self):
        original=PinnedLineSource("a.js","same\nold\n")
        stale=original.apply([{"start":original.boundary(1),"end":original.boundary(2),"replacement":"new\n"}])
        edit={"start":original.boundary(0),"end":original.boundary(1),"replacement":"wrong\n"}
        for path,prior in (("a.js",stale),("b.js",original.text)):
            with self.subTest(path=path),self.assertRaisesRegex(ValueError,"boundary"):
                materialize_change(path,prior,{"edits":[edit]})

    def test_overlap_duplicate_insert_reversed_noop_and_empty_are_rejected(self):
        source=PinnedLineSource("a.js","first\nsecond\n")
        b=source.boundary
        for edits in (
            [{"start":b(0),"end":b(2),"replacement":"new"},
             {"start":b(1),"end":b(2),"replacement":"overlap"}],
            [{"start":b(1),"end":b(1),"replacement":"a"},
             {"start":b(1),"end":b(1),"replacement":"b"}],
            [{"start":b(2),"end":b(1),"replacement":"reverse"}],
            [{"start":b(0),"end":b(1),"replacement":"first\n"}],
            [{"start":b(0),"end":b(2),"replacement":""}],
            [{"start":True,"end":b(2),"replacement":"wrong"}],
            [],
        ):
            with self.subTest(edits=edits),self.assertRaises(ValueError):
                source.apply(edits)

    def test_existing_new_are_disjoint_and_credentials_are_rejected(self):
        self.assertEqual(change_schema(existing=True)["required"],["edits"])
        self.assertEqual(change_schema(existing=False)["required"],["content"])
        self.assertEqual(materialize_change("new.js",None,{"content":"hello"}),"hello")
        with self.assertRaises(ValueError):
            materialize_change("new.js",None,{"edits":[]})
        with self.assertRaises(ValueError):
            materialize_change("a.js","old",{"content":"new"})
        with self.assertRaises(PermissionError):
            materialize_change("new.js",None,{"content":"Bearer "+"a"*20})
        with self.assertRaises(PermissionError):
            PinnedLineSource("a.js","[CONTEXT_EXCERPT: partial]")


if __name__=="__main__":
    unittest.main()
