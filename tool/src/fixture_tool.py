"""Small tool fixture."""
import argparse


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--value", type=int, required=True)
    args = parser.parse_args(argv)
    print(args.value * 2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
