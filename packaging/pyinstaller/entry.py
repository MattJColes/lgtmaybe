import sys

if sys.argv[1:2] == ["--internal-check-js"]:
    from lgtmaybe.engine._syntax import main as check_js

    sys.exit(check_js(sys.argv[2:]))

from lgtmaybe.cli import main

main()
