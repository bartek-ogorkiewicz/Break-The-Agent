# Make Kuba's zendo package (environment/zendo-server/zendo) importable in tests,
# including for the fake engine, which reuses its types and errors.
import sys

from eval.backend import ENGINE_DIR

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))
