import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kana_bot", description="Kana practice bot")
    parser.add_argument("--cli", action="store_true", help="use the terminal instead of the GUI")
    parser.add_argument("--port", type=int, default=8765, help="control panel port (default 8765)")
    parser.add_argument(
        "--no-open", action="store_true", help="don't open the control panel automatically"
    )
    args = parser.parse_args(argv)

    if args.cli:
        from kana_bot.cli import run_cli

        run_cli()
    else:
        from kana_bot.ui.server import run_gui

        run_gui(port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    main()
