"""Load fixture locations before redirecting acceptance outputs."""
import unittest
from planning import coordinator,regression
from planning.audit213 import OUT
suite=unittest.defaultTestLoader.loadTestsFromNames(['planning.test_'+x for x in ['planning','guards','references','revision','field','213']])
coordinator.LOG=regression.LOG=OUT/'unit.traces'
with (OUT/'unit.log').open('w',encoding='utf8') as f:r=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
print(r)
assert regression.run()
assert r.wasSuccessful()
