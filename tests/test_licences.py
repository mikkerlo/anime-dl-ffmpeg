"""python3 -m unittest discover tests"""
import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("licences", pathlib.Path(__file__).parent.parent / "scripts/licences.py")
licences = importlib.util.module_from_spec(spec)
spec.loader.exec_module(licences)

# The top of libzvbi's src/packet-830.c, a file under GPL version 2 only.
PACKET_830 = """/*
 *  libzvbi - Teletext packet decoder, packet 8/30
 *
 *  Copyright (C) 2003, 2004 Michael H. Schimek
 *
 *  This program is free software; you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License version 2 as
 *  published by the Free Software Foundation.
 */"""

LGPL_ASM = """;******************************************************************************
;* This file is part of FFmpeg.
;*
;* FFmpeg is free software; you can redistribute it and/or
;* modify it under the terms of the GNU Lesser General Public
;* License as published by the Free Software Foundation; either
;* version 2.1 of the License, or (at your option) any later version.
"""

BISON = """/* This program is free software: you can redistribute it and/or modify
   it under the terms of the GNU General Public License as published by
   the Free Software Foundation, either version 3 of the License, or
   (at your option) any later version.  */

/* As a special exception, you may create a larger work that contains
   part or all of the Bison parser skeleton and distribute that work
   under terms of your choice.  */"""

GPL_2_OR_LATER = PACKET_830.replace("version 2 as\n *  published by the Free Software Foundation.",
                                   "as published by\n *  the Free Software Foundation; either version 2 of the License, or\n *  (at your option) any later version.")
assert GPL_2_OR_LATER != PACKET_830


class LicenceOf(unittest.TestCase):
    def bad(self, text):
        return licences.is_bad(licences.licence_of(text) or "")

    def spdx_is_bad(self, expression):
        return self.bad(f"// SPDX-License-Identifier: {expression}\n")

    def test_gpl_with_room_for_version_3_passes(self):
        self.assertEqual(licences.licence_of(GPL_2_OR_LATER), "GPL-2.0-or-later")
        self.assertFalse(self.bad(GPL_2_OR_LATER))
        self.assertFalse(self.bad(GPL_2_OR_LATER.replace("version 2", "version 3")))
        self.assertFalse(self.bad("/* licensed under the GPL v2+ */"))

    def test_gpl_2_only_fails(self):
        self.assertTrue(self.bad(PACKET_830))
        self.assertTrue(self.bad("/* licensed under the GPL v2 */"))
        self.assertTrue(self.bad("/* under the terms of the GNU General Public License. */"))

    def test_lgpl_passes(self):
        self.assertEqual(licences.licence_of(LGPL_ASM), "LGPL-2.1-or-later")
        self.assertFalse(self.bad(LGPL_ASM))
        self.assertTrue(self.bad("/* under the terms of the GNU Lesser General Public License. */"))

    def test_every_licence_in_a_header_has_to_fit(self):
        for good in (LGPL_ASM, GPL_2_OR_LATER):
            self.assertTrue(self.bad(good + "\n" + PACKET_830))
            self.assertTrue(self.bad(PACKET_830 + "\n" + good))
        self.assertFalse(self.bad(GPL_2_OR_LATER + "\n" + LGPL_ASM))

    def test_exceptions(self):
        self.assertFalse(self.bad(BISON))

    def test_spdx(self):
        for name in ("GPL-2.0-only", "GPL-2.0", "AGPL-3.0-only", "CDDL-1.0", "EPL-1.0", "MPL-1.1", "OpenSSL", "LicenseRef-NVIDIA",
                     "LGPL", "GPL-2.0-with-autoconf-exception", "GPL-2.0-only WITH Autoconf-exception-2.0"):
            self.assertTrue(self.spdx_is_bad(name), name)
        for name in ("GPL-2.0-or-later", "GPL-3.0-only", "LGPL-2.1-only", "MIT", "Apache-2.0 WITH LLVM-exception",
                     "GPL-3.0-or-later WITH GCC-exception-3.1"):
            self.assertFalse(self.spdx_is_bad(name), name)

    def test_spdx_expressions(self):
        self.assertTrue(self.spdx_is_bad("GPL-2.0-only AND (MIT OR BSD-3-Clause)"))
        self.assertFalse(self.spdx_is_bad("GPL-2.0-only OR (MIT AND ISC)"))
        for expression in ("MIT and GPL-2.0-only", "MIT ISC", "(MIT", "MIT AND", "MIT (GPL-2.0-only)"):
            self.assertTrue(self.spdx_is_bad(expression), expression)
        self.assertTrue(self.bad("// SPDX-License-Identifier: MIT\n// SPDX-License-Identifier: GPL-2.0-only\n"))

    def test_an_spdx_line_does_not_hide_a_gpl_2_only_text(self):
        self.assertTrue(self.bad("// SPDX-License-Identifier: MIT\n" + PACKET_830))
        self.assertFalse(self.bad("// SPDX-License-Identifier: MIT\n" + GPL_2_OR_LATER))

    def test_no_text_is_no_licence(self):
        self.assertIsNone(licences.licence_of("int x;\n"))


class Declared(unittest.TestCase):
    def test_the_nearest_folder_wins(self):
        projects = {"src/a": 1, "src/a/b": 2, "src/a/b/c.c": 3}
        self.assertEqual(licences.declared("src/a/x.c", projects), 1)
        self.assertEqual(licences.declared("src/a/b/x.c", projects), 2)
        self.assertEqual(licences.declared("src/a/b/c.c", projects), 3)
        self.assertIsNone(licences.declared("src/ab/x.c", projects))


class WholeCheck(unittest.TestCase):
    """main() on a small build: one library `a`, and `b` compiled into it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name).resolve()
        self.write("manifest.json", json.dumps({"sources": [{"name": "a"}, {"name": "b"}]}))
        self.write("licences/projects.json", json.dumps(
            {"src/a": {"from": "src/a/COPYING", "licence": "MIT", "says": "MIT"}}))
        self.write("licences/exceptions.json", "{}")
        self.write("licences/listings.json", json.dumps({"a": {"atLeast": 3}, "b": {"in": "a"}}))
        self.write("src/a/COPYING", "MIT")
        self.write("src/a/a.c", "int a;")
        self.write("src/a/a.h", "extern int a;")
        self.write("src/b/b.c", LGPL_ASM)
        self.write("work/prefix/include/a.h", "extern int a;")
        self.listing = ["../../src/a/a.c", "../../src/b/b.c", "../prefix/include/a.h"]

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def check(self):
        self.write("work/deps/a.txt", "\n".join(self.listing))
        output = io.StringIO()
        with mock.patch.object(licences, "ROOT", self.root), contextlib.redirect_stdout(output):
            try:
                licences.main()
            except SystemExit as stop:
                self.assertEqual(stop.code, 1)
                return output.getvalue().split("problem(s):")[1]
        return ""

    def test_a_clean_build_passes(self):
        self.assertEqual(self.check(), "")

    def test_a_gpl_2_only_file_fails(self):
        self.write("src/a/packet-830.c", PACKET_830)
        self.listing.append("../../src/a/packet-830.c")
        self.assertIn("src/a/packet-830.c: GPL-2.0-only", self.check())

    def test_a_project_declared_under_another_licence_fails(self):
        self.write("licences/projects.json", json.dumps(
            {"src/a": {"from": "src/a/COPYING", "licence": "GPL-2.0-only", "says": "MIT"}}))
        self.assertIn("src/a/a.c: GPL-2.0-only", self.check())

    def test_an_empty_listing_fails(self):
        self.listing = []
        self.assertIn("a: 0 files listed", self.check())

    def test_a_listing_without_its_assembler_files_fails(self):
        self.write("licences/listings.json", json.dumps({"a": {"atLeast": 3, "asmAtLeast": 1}, "b": {"in": "a"}}))
        self.assertIn("a: 0 assembler files listed", self.check())
        self.write("src/a/a.asm", LGPL_ASM)
        self.listing.append("../../src/a/a.asm")
        self.assertEqual(self.check(), "")

    def test_a_missing_listing_fails(self):
        self.write("licences/listings.json", json.dumps({"a": {"atLeast": 3}, "b": {"atLeast": 1}}))
        self.assertIn("b: 0 files listed", self.check())

    def test_a_shrunk_listing_fails(self):
        self.listing.pop()
        self.assertIn("a: 2 files listed", self.check())

    def test_a_library_nobody_described_fails(self):
        self.write("manifest.json", json.dumps({"sources": [{"name": "a"}, {"name": "b"}, {"name": "c"}]}))
        self.assertIn("c: licences/listings.json", self.check())

    def test_a_library_missing_from_the_one_it_is_built_into_fails(self):
        self.listing[1] = "../../src/a/a.h"
        self.assertIn("b: none of its files", self.check())

    def test_a_library_of_installed_headers_only_is_found(self):
        self.write("src/b/include/b.h", LGPL_ASM + "b")
        self.write("work/prefix/include/b.h", LGPL_ASM + "b")
        self.listing[1] = "../prefix/include/b.h"
        self.assertEqual(self.check(), "")

    def test_a_gpl_2_only_header_in_the_prefix_fails(self):
        self.write("work/prefix/include/vulkan/x.h", PACKET_830)
        self.listing.append("../prefix/include/vulkan/x.h")
        self.assertIn("work/prefix/include/vulkan/x.h: GPL-2.0-only", self.check())

    def test_a_header_in_the_prefix_from_nowhere_fails(self):
        self.write("work/prefix/include/x.h", "int x;")
        self.listing.append("../prefix/include/x.h")
        self.assertIn("work/prefix/include/x.h: no licence found", self.check())


if __name__ == "__main__":
    unittest.main()
