from automation_demos.common import llm

from .cli import main


def run() -> None:
    raise SystemExit(llm.run_cli(main))


if __name__ == "__main__":
    run()
