import argparse

def main():
    parser = argparse.ArgumentParser(description="Polyclaw CLI")
    parser.add_argument("--ping", action="store_true", help="Health check")
    args = parser.parse_args()

    if args.ping:
        print("polyclaw: ok")

if __name__ == "__main__":
    main()
