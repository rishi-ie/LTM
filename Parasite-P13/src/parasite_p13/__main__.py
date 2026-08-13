import sys
from .runner import main
from .r2 import main as r2_main
from .r3 import main as r3_main

if "p13-r3" in " ".join(sys.argv):
    r3_main()
    raise SystemExit

if len(sys.argv) > 1 and (sys.argv[1] in {"field-audit", "question-build", "evidence-audit", "query-compile", "topology-discover", "policy-evaluate", "evaluate"} or "p13-r2" in " ".join(sys.argv)):
    r2_main()
    raise SystemExit

if __name__ == "__main__":
    main()
