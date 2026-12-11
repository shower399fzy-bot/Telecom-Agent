import argparse
import json

from .client import open_operator_mcp


def main() -> None:

    with open_operator_mcp() as client:
        print(json.dumps(client.list_tools(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
