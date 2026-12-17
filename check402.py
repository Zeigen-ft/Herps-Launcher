"""Surface native test diagnostics as GitHub check annotations."""
import unittest
suite=unittest.defaultTestLoader.loadTestsFromNames(['test_host401','test_world_picker','test_repair403'])
result=unittest.TextTestRunner(verbosity=2).run(suite)
for test, trace in result.failures + result.errors:
    print('::error::' + str(test) + ' ' + trace.replace('%','%25').replace('\n','%0A'))
raise SystemExit(not result.wasSuccessful())
