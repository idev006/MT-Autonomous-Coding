"""`python -m mtac ...`: process entry. Wires the CLI shell through the composition root (bootstrap); the shell
itself only sees ApplicationPort and a Caller derived from this process's OS identity."""
import sys


def entry(argv=None):
    for stream in (sys.stdout, sys.stderr):              # one UTF-8 JSON object, Thai-safe in pipes
        stream.reconfigure(encoding='utf-8', errors='replace')
    from mtac import bootstrap
    from mtac.shells import cli
    return cli.main(sys.argv[1:] if argv is None else argv, bootstrap.open_cli_session, sys.stdout)


if __name__ == '__main__':
    sys.exit(entry())
